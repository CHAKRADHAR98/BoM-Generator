import asyncio
import json
import os
import sys

# Requirements for Real AI
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
from pydantic import BaseModel, Field

# MCP Client Requirements
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# CONFIGURATION
# Ensure you have set os.environ["OPENAI_API_KEY"]
TARGET_FILE = "site_plan.dxf"

# 1. Define the Expected Output Schema for the LLM
class DwgInterpretation(BaseModel):
    pipe_layer_name: str = Field(description="The exact layer name used for irrigation pipes")
    hatch_layer_name: str = Field(description="The exact layer name used for planting areas/hatching")
    sprinkler_block_keyword: str = Field(description="A unique keyword found in the sprinkler block name")
    valve_block_keyword: str = Field(description="A unique keyword found in the valve block name")

async def get_ai_interpretation(structure_data):
    """
    Sends the raw drawing structure to OpenAI to interpret layer meanings.
    """
    print("contacting OpenAI to interpret layer structure...")
    
    llm = ChatOpenAI(model="gpt-4o", temperature=0)
    
    parser = JsonOutputParser(pydantic_object=DwgInterpretation)

    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are an expert Irrigation Engineer. You are given a JSON summary of a CAD drawing. "
                   "Your job is to identify which Layers represent Pipes and Hatches, and which Blocks represent Sprinklers and Valves. "
                   "Look for standard abbreviations like 'IRR', 'LAT', 'MAIN', 'PLANT', 'NOZZLE', 'VALVE'.\n"
                   "{format_instructions}"),
        ("user", "Here is the DXF Structure:\n{structure}")
    ])

    chain = prompt | llm | parser

    try:
        result = await chain.ainvoke({
            "structure": json.dumps(structure_data, indent=2),
            "format_instructions": parser.get_format_instructions()
        })
        return result
    except Exception as e:
        print(f"AI Interpretation failed: {e}")
        # Fallback for demo purposes if AI fails
        return {
            "pipe_layer_name": "0", 
            "hatch_layer_name": "0",
            "sprinkler_block_keyword": "SPRINKLER",
            "valve_block_keyword": "VALVE"
        }

async def run_bom_generation():
    # 2. Connect to the MCP Server
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["server.py"],
        env=os.environ.copy()
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            
            print(f"--- Connected to MCP Server. Processing {TARGET_FILE} ---")

            # Step A: Scan the File (Using MCP Tool)
            scan_result = await session.call_tool("scan_drawing_structure", arguments={"file_path": TARGET_FILE})
            structure = json.loads(scan_result.content[0].text.replace("'", '"')) # Basic cleanup
            
            print(f"Found {len(structure['available_layers'])} layers and {len(structure['available_blocks'])} blocks.")

            # Step B: AI Interpretation
            # We pass the scan result to the LLM to decide what to measure
            config = await get_ai_interpretation(structure)
            print(f"\nAI Interpretation Results:\n"
                  f"Pipe Layer: {config['pipe_layer_name']}\n"
                  f"Hatch Layer: {config['hatch_layer_name']}\n"
                  f"Sprinkler Keyword: {config['sprinkler_block_keyword']}")

            # Step C: Execute Calculations (Using MCP Tools based on AI Config)
            print("\n--- Running Geometry Tools ---")
            
            # 1. Measure Pipes
            pipe_task = session.call_tool("calculate_layer_geometry", 
                arguments={"file_path": TARGET_FILE, "layer_name": config['pipe_layer_name']})
            
            # 2. Analyze Topology (Fittings)
            topo_task = session.call_tool("analyze_pipe_topology", 
                arguments={"file_path": TARGET_FILE, "pipe_layer": config['pipe_layer_name']})
            
            # 3. Count Sprinklers
            sprink_task = session.call_tool("count_blocks_fuzzy", 
                arguments={"file_path": TARGET_FILE, "name_keyword": config['sprinkler_block_keyword']})
            
            # 4. Measure Drip Areas
            drip_task = session.call_tool("calculate_layer_geometry", 
                arguments={"file_path": TARGET_FILE, "layer_name": config['hatch_layer_name']})
            
            # Wait for all tools to finish
            results = await asyncio.gather(pipe_task, topo_task, sprink_task, drip_task)
            
            # Parse Tool Outputs (Assuming standard TextContent from MCP)
            # Note: In production, do robust JSON parsing here
            pipe_data = eval(results[0].content[0].text) 
            topo_data = eval(results[1].content[0].text)
            sprinkler_count = int(results[2].content[0].text)
            drip_data = eval(results[3].content[0].text)

            # Step D: Assemble Final BoM
            bom = {
                "project_metadata": {
                    "source_file": TARGET_FILE,
                    "generated_by": "MCP-AI-Agent"
                },
                "irrigation_components": {
                    "sprinklers": {
                        "total_count": sprinkler_count,
                        "model_match": config['sprinkler_block_keyword']
                    },
                    "valves": {
                        "approx_count": 1 # Placeholder logic or extra tool call
                    }
                },
                "pipe_network": {
                    "layer_detected": config['pipe_layer_name'],
                    "total_length_m": pipe_data.get("total_length_meters", 0),
                    "fittings_estimate": {
                        "elbows": topo_data.get("elbows", 0),
                        "tees": topo_data.get("tees", 0),
                        "end_caps": topo_data.get("end_caps", 0)
                    }
                },
                "drip_irrigation": {
                    "planting_area_sqm": drip_data.get("total_area_sqm", 0),
                    "estimated_drip_line_m": drip_data.get("total_area_sqm", 0) * 2.5
                }
            }

            print("\n" + "="*30)
            print(" FINAL BILL OF MATERIALS ")
            print("="*30)
            print(json.dumps(bom, indent=4))

if __name__ == "__main__":
    if not os.environ.get("OPENAI_API_KEY"):
        print("Error: OPENAI_API_KEY environment variable is missing.")
    elif not os.path.exists(TARGET_FILE):
        print(f"Error: {TARGET_FILE} not found in directory.")
    else:
        asyncio.run(run_bom_generation())
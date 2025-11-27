import math
import ezdxf
import networkx as nx
from mcp.server.fastmcp import FastMCP
from collections import defaultdict

# Initialize the MCP Server
mcp = FastMCP("Irrigation-DWG-Engine")

def _load_modelspace(file_path: str):
    """Helper to load DXF modelspace safely."""
    try:
        doc = ezdxf.readfile(file_path)
        return doc.modelspace(), None
    except Exception as e:
        return None, str(e)

def _calculate_polygon_area(vertices):
    """
    Calculates area of a polygon using the Shoelace formula.
    Vertices should be a list of (x, y) tuples.
    """
    n = len(vertices)
    if n < 3: return 0.0
    
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += vertices[i][0] * vertices[j][1]
        area -= vertices[j][0] * vertices[i][1]
    
    return abs(area) / 2.0

@mcp.tool()
def scan_drawing_structure(file_path: str) -> dict:
    """
    Scans a DXF file to list all available Layers and Block names.
    Use this FIRST to understand what is inside the file.
    """
    msp, error = _load_modelspace(file_path)
    if error:
        return {"error": error}

    layers = set()
    blocks = set()
    entity_counts = defaultdict(int)

    for e in msp:
        layers.add(e.dxf.layer)
        entity_counts[e.dxf.layer] += 1
        if e.dxftype() == 'INSERT':
            blocks.add(e.dxf.name)

    return {
        "available_layers": list(layers),
        "available_blocks": list(blocks),
        "entity_counts_per_layer": dict(entity_counts)
    }

@mcp.tool()
def calculate_layer_geometry(file_path: str, layer_name: str) -> dict:
    """
    Calculates the total length (for pipes/cables) and total area (for hatches) 
    found on a specific layer.
    """
    msp, error = _load_modelspace(file_path)
    if error:
        return {"error": error}

    total_length = 0.0
    total_area = 0.0

    # Query for entities on this specific layer
    query = msp.query(f'*[layer=="{layer_name}"]')

    for e in query:
        dxftype = e.dxftype()
        
        if dxftype == 'LINE':
            total_length += e.dxf.start.distance(e.dxf.end)
            
        elif dxftype == 'LWPOLYLINE':
            with e.points() as points:
                for i in range(len(points) - 1):
                    p1 = points[i]
                    p2 = points[i+1]
                    dist = math.sqrt((p1[0]-p2[0])**2 + (p1[1]-p2[1])**2)
                    total_length += dist
        
        elif dxftype == 'HATCH':
            # Manually calculate area from boundary paths
            # This fixes the "0.0" issue by doing the math ourselves
            try:
                for path in e.paths:
                    # We check if the path has vertices (Polyline path type)
                    if hasattr(path, 'vertices'):
                        # Convert simplified vertices to (x,y) tuples
                        pts = [(v[0], v[1]) for v in path.vertices]
                        total_area += _calculate_polygon_area(pts)
            except Exception as ex:
                # Fallback or ignore complex edge paths for this prototype
                pass

    return {
        "layer": layer_name,
        "total_length_meters": round(total_length, 3),
        "total_area_sqm": round(total_area, 3)
    }

@mcp.tool()
def count_blocks_fuzzy(file_path: str, name_keyword: str) -> int:
    """
    Counts blocks (inserts) where the block name contains the given keyword 
    (case-insensitive). E.g., 'sprinkler' matches 'PRO-SPRAY-SPRINKLER'.
    """
    msp, error = _load_modelspace(file_path)
    if error:
        return -1

    count = 0
    query = msp.query('INSERT')
    
    for e in query:
        if name_keyword.lower() in e.dxf.name.lower():
            count += 1
            
    return count

@mcp.tool()
def analyze_pipe_topology(file_path: str, pipe_layer: str) -> dict:
    """
    Analyzes connections between lines on a specific pipe layer to estimate fittings.
    Uses graph theory: 
    - Node degree 1 = End Cap
    - Node degree 3 = Tee
    - Node degree 2 = Elbow (approximated)
    """
    msp, error = _load_modelspace(file_path)
    if error:
        return {"error": error}

    G = nx.Graph()
    # Only analyzing LINE entities for topology in this prototype
    lines = msp.query(f'LINE[layer=="{pipe_layer}"]')

    for line in lines:
        # Rounding coordinates to 2 decimal places to ensure "snapping"
        p1 = (round(line.dxf.start.x, 2), round(line.dxf.start.y, 2))
        p2 = (round(line.dxf.end.x, 2), round(line.dxf.end.y, 2))
        G.add_edge(p1, p2)

    topology = {
        "end_caps": 0,
        "elbows": 0,
        "tees": 0,
        "crosses": 0
    }

    for _, degree in G.degree():
        if degree == 1:
            topology["end_caps"] += 1
        elif degree == 2:
            topology["elbows"] += 1 
        elif degree == 3:
            topology["tees"] += 1
        elif degree == 4:
            topology["crosses"] += 1

    return topology

if __name__ == "__main__":
    mcp.run()
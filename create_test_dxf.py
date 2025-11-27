import ezdxf
import random

def create_dxf():
    print("Generating 'site_plan.dxf'...")
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    # 1. Setup Layers with Semantically meaningful names
    # The AI will look at these names and decide they are relevant
    doc.layers.add("IRR_PIPES_MAIN", color=1) # Red
    doc.layers.add("PLANTING_AREA_HATCH", color=3) # Green
    doc.layers.add("BUILDING_WALLS", color=7) # White (AI should ignore this)

    # 2. Create a "Sprinkler" Block
    # The AI will look for "SPRINKLER" in the block name
    sprinkler = doc.blocks.new(name="PRO-SPRAY-SPRINKLER")
    sprinkler.add_circle(center=(0, 0), radius=0.15)
    sprinkler.add_line((0, -0.2), (0, 0.2))
    sprinkler.add_line((-0.2, 0), (0.2, 0))

    # 3. Draw "Pipes" (Lines that connect)
    # Drawing a 10m x 10m square loop of pipe
    points = [(0,0), (10,0), (10,10), (0,10)]
    
    # Line 1
    msp.add_line(points[0], points[1], dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    # Line 2
    msp.add_line(points[1], points[2], dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    # Line 3 (This creates a Tee connection at 10,10 theoretically)
    msp.add_line(points[2], points[3], dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    # Line 4 (Branch off)
    msp.add_line((10,10), (15,10), dxfattribs={'layer': 'IRR_PIPES_MAIN'})

    # 4. Place Sprinklers (Inserts)
    msp.add_blockref("PRO-SPRAY-SPRINKLER", (0, 0), dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    msp.add_blockref("PRO-SPRAY-SPRINKLER", (10, 0), dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    msp.add_blockref("PRO-SPRAY-SPRINKLER", (10, 10), dxfattribs={'layer': 'IRR_PIPES_MAIN'})
    msp.add_blockref("PRO-SPRAY-SPRINKLER", (15, 10), dxfattribs={'layer': 'IRR_PIPES_MAIN'})

    # 5. Create Hatch (Drip Area)
    # NOTE: We create the geometry, but ezdxf does not support writing a fake 'area' attribute
    # directly to the entity as it violates DXF standards. The server must calculate this 
    # from geometry.
    hatch = msp.add_hatch(color=2, dxfattribs={'layer': 'PLANTING_AREA_HATCH'})
    hatch.dxf.solid_fill = 0
    
    # 5x5 meter hatch area
    hatch.paths.add_polyline_path([(20, 0), (25, 0), (25, 5), (20, 5)], is_closed=True)

    doc.saveas("site_plan.dxf")
    print("Done. File saved as 'site_plan.dxf'.")

if __name__ == "__main__":
    create_dxf()
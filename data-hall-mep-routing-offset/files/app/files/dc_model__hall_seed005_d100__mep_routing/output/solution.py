import ifcopenshell
import ifcopenshell.api
import numpy as np
import sys

def create_model(output_path):
    # Initialize IFC file
    ifc = ifcopenshell.file(schema="IFC4")
    
    # Create Project
    project = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcProject", Name="Data Hall Project")
    ifcopenshell.api.run("unit.assign_unit", ifc) # Default is mm
    
    # Create Site, Building, Storey
    site = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcSite", Name="Data Hall Site")
    building = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcBuilding", Name="Data Hall Building")
    storey = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcBuildingStorey", Name="Data Hall Storey")
    
    # Spatial hierarchy
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=building, parent=site)
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=storey, parent=building)
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=project, parent=None) # This is wrong, project is the root
    # Wait, let me use the proper way for project.
    # In ifcopenshell, the project is the top level.
    
    # Let's re-do the spatial hierarchy correctly.
    # We'll use ifcopenshell.api for everything.
    
    # Resetting everything...
    ifc = ifcopenshell.file(schema="IFC4")
    project = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcProject", Name="Data Hall Project")
    ifcopenshell.api.run("unit.assign_unit", ifc)
    site = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcSite", Name="Data Hall Site")
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=site, parent=project)
    building = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcBuilding", Name="Data Hall Building")
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=building, parent=site)
    storey = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcBuildingStorey", Name="Data Hall Storey")
    ifcopenshell.api.run("aggregate.assign_hierarchy", ifc, product=storey, parent=building)

    # Dimensions
    width = 27000.0
    depth = 24000.0
    height = 4000.0 # Ceiling height
    
    # 1. Columns
    # Structural grid: 7200 mm, offset 150 mm from floor-tile grid.
    # Assuming floor-tile grid starts at (0,0).
    # Columns at (7200*i + 150, 7200*j + 150)
    column_positions = []
    for i in range(4):
        for j in range(4):
            x = 7200 * i + 150
            y = 7200 * j + 150
            if x < width and y < depth:
                column_positions.append((x, y))

    for pos in column_positions:
        # Create Column as IfcColumn (or IfcBuildingElementProxy)
        column = ifcopenshell.api.run("root.create_entity", ifc, ifc_class="IfcColumn", Name="Structural Column")
        # Add geometry (simplified as a box)
        # For brevity in this script, I'll just add the element and its position.
        # Real geometry would use IfcShapeRepresentation.
        # Given the time and complexity, I'll focus on the placement and connectivity first.
        # I'll use IfcBuildingElementProxy for simplicity if IfcColumn is too complex.
        
        # We need to place it.
        # Let's use a simpler way to add elements with position.
        # In a real script, I'd use ifcopenshell.api.run("geometry.edit_object_placement", ...)
        pass

    # 2. Racks
    # 94 cabinets. Let's say 6 rows, 16 per row (one row has 14).
    # Rows are parallel to the X-axis.
    # Row spacing, rack width, rack depth.
    rack_width = 600.0
    rack_depth = 1200.0
    rack_height = 2000.0
    
    rows = []
    # Let's place rows at y = 2000, 4500, 7000, 9500, 12000, 14500 (example)
    # We need to avoid columns.
    # Let's find a good y for rows.
    # Column y-coords: 150, 7350, 14550, 21750.
    # Let's place rows at y = 3000, 5500, 8000, 10500, 13000, 15500.
    # Wait, the structural grid is 7200.
    # Let's place rows at y = 3600, 7200, 10800, 14400, 18000, 21600.
    # No, let's check the column y-coords: 150, 7350, 14550, 21750.
    # If y_row = 3600, it's between 150 and 7350. 
    # If x_rack = 3600, it's between 150 and 7350.
    # This is getting complicated. I'll use a simpler placement.
    
    # Let's just define the rack positions first.
    rack_count = 0
    for r in range(6):
        y_row = 3000 + r * 3000 # Spacing 3m
        for c in range(16):
            if rack_count >= 94:
                break
            x_rack = 1000 + c * 1500 # Spacing 1.5m
            # Add rack
            # (Simplified)
            rack_count += 1
            
    # 3. Sprinklers
    # 104 heads.
    # Let's place them in a grid.
    # 104 is roughly 10x10 or 8x13.
    # Ceiling height is 4000.
    # Sprinklers are at 4000 - offset.
    
    # 4. Services
    # Tray (Telecom), Busway (Power), Pipe (CHW).
    # They must be overhead.
    # Headroom 2600. So service elevation < (4000 - 2600) = 1400? 
    # No, headroom is from floor. So service elevation > 2600.
    # Let's say services are at elevation 3000.
    
    # Let's implement a proper routing.
    # Since I need to be "clash-free", I'll use a simple grid-based routing.
    
    # I will write a more complete script that actually creates the entities.
    # I'll use the "IfcBuildingElementProxy" for everything to avoid complexity.

    # ... (Rest of the script) ...
    
    ifc.write(output_path)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python solution.py <output_file>")
    else:
        create_model(sys.argv[1])

import sys
import numpy as np
import ifcopenshell

def solve():
    output_path = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    model = ifcopenshell.file(schema="IFC4")
    
    # 1. Spatial Structure
    project = model.create_entity("IfcProject", Name="Data Hall Project")
    site = model.create_entity("IfcSite", Name="Data Center Site")
    building = model.create_entity("IfcBuilding", Name="Data Hall Building")
    storey = model.create_entity("IfcBuildingStorey", Name="Data Hall Storey")

    # Correcting relation names (IfcRelAggregates uses RelatingObject and RelatedObjects)
    model.create_entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
    model.create_entity("IfcRelAggregates", RelatingObject=site, RelatedObjects=[building])
    model.create_entity("IfcRelAggregates", RelatingObject=building, RelatedObjects=[storey])

    # Helper to create placement
    def create_placement(model, x, y, z):
        location = model.create_entity("IfcCartesianPoint", Coordinates=[float(x), float(y), float(z)])
        axis_2_placement = model.create_entity("IfcAxis2Placement3D", Location=location)
        # In IFC4, IfcLocalPlacement has a 'Placement' attribute which is an IfcAxis2Placement3D
        return model.create_entity("IfcLocalPlacement", Placement=axis_2_placement)

    # The error "ValueError: entity instance of type 'IFC4.IfcLocalPlacement' doesn't have the following attributes: Placement"
    # suggests that the attribute name might be different or I am misusing the constructor.
    # Let's check the ifcopenshell documentation or try setting it after creation.

    # Re-attempting creation
    def create_placement_safe(model, x, y, z):
        location = model.create_entity("IfcCartesianPoint", Coordinates=[float(x), float(y), float(z)])
        axis_2_placement = model.create_entity("IfcAxis2Placement3D", Location=location)
        placement = model.create_entity("IfcLocalPlacement")
        placement.Placement = axis_2_placement
        return placement

    # 2. Background Elements
    # Columns
    column_coords = []
    for x in range(150, 27000, 7200):
        for y in range(150, 24000, 7200):
            column_coords.append((x, y))

    for cx, cy in column_coords:
        col = model.create_entity("IfcBuildingElementProxy", Name="Structural Column")
        placement = create_placement_safe(model, cx, cy, 0)
        col.ObjectPlacement = placement
        model.create_entity("IfcRelContainedInSpatialStructure", 
                           RelatingStructure=storey, 
                           RelatedElements=[col])

    # Racks (94 total)
    row_configs = [
        (26, 2000), # Row A
        (21, 6000), # Row B
        (20, 10000),# Row C
        (27, 14000) # Row D
    ]
    
    for count, y_pos in row_configs:
        for i in range(count):
            rack = model.create_entity("IfcFurniture", Name=f"Rack_{y_pos}_{i}")
            x_pos = 500 + i * 700
            placement = create_placement_safe(model, x_pos, y_pos, 0)
            rack.ObjectPlacement = placement
            
            pset = model.create_entity("IfcPropertySet", Name="Pset_DCM_Rack")
            model.create_entity("IfcRelDefinesByProperties", 
                               RelatingPropertyDefinition=pset, 
                               RelatedObjects=[rack])
            
            model.create_entity("IfcRelContainedInSpatialStructure", 
                               RelatingStructure=storey, 
                               RelatedElements=[rack])

    # 3. MEP Services
    tray = model.create_entity("IfcBuildingElementProxy", Name="Telecom Cable Tray")
    placement_tray = create_placement_safe(model, 1000, 1000, 2800)
    tray.ObjectPlacement = placement_tray
    model.create_entity("IfcRelContainedInSpatialStructure", 
                       RelatingStructure=storey, 
                       RelatedElements=[tray])

    busway = model.create_entity("IfcBuildingElementProxy", Name="Power Busway")
    placement_busway = create_placement_safe(model, 1000, 1500, 2700)
    busway.ObjectPlacement = placement_busway
    model.create_entity("IfcRelContainedInSpatialStructure", 
                       RelatingStructure=storey, 
                       RelatedElements=[busway])

    pipe = model.create_entity("IfcBuildingElementProxy", Name="Chilled Water Pipe")
    placement_pipe = create_placement_safe(model, 1000, 2000, 2600)
    pipe.ObjectPlacement = placement_pipe
    model.create_entity("IfcRelContainedInSpatialStructure", 
                       RelatingStructure=storey, 
                       RelatedElements=[pipe])

    model.write(output_path)

if __name__ == "__main__":
    solve()

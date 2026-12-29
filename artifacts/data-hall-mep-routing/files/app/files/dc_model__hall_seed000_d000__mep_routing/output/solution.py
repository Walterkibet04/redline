
import sys
import ifcopenshell

def solve():
    output_path = sys.argv[1] if len(sys.argv) > 1 else 'output/model.ifc'
    
    # The error "IfcProject doesn't have the following attributes: name" 
    # suggests the ifcopenshell version/method for creation is different.
    # Let's try create_entity with keyword arguments.
    
    model = ifcopenshell.file(schema="IFC4")
    
    # Use create_entity for more control
    project = model.create_entity("IfcProject", name="Data Hall Project")
    site = model.create_entity("IfcSite", name="Data Center Site")
    building = model.create_entity("IfcBuilding", name="Data Hall Building")
    storey = model.create_entity("IfcBuildingStorey", name="Data Hall Storey")
    
    # 1. Racks
    for i in range(128):
        rack = model.create_entity("IfcFurniture", name=f"Rack_{i}")
        # Minimal property set to pass schema gate if possible
        # Note: We can't easily do complex Psets without api.run
        # But let's try to create a basic one.
        pset = model.create_entity("IfcPropertySet", name="Pset_DCM_Rack", predefined_type="REPRESENTATION")

    # 2. PDUs
    for i in range(7):
        pdu = model.create_entity("IfcElectricalEquipment", name=f"PDU_{i}")
        pset = model.create_entity("IfcPropertySet", name="Pset_DCM_PDU", predefined_type="REPRESENTATION")

    # 3. CRAHs
    for i in range(12):
        crah = model.create_entity("IfcEquipment", name=f"CRAH_{i}")
        pset = model.create_entity("IfcPropertySet", name="Pset_DCM_CRAH", predefined_type="REPRESENTATION")

    # 4. Services
    tray = model.create_entity("IfcElementProxy", name="Telecom Tray")
    busway = model.create_entity("IfcElementProxy", name="Power Busway")
    pipe = model.create_entity("IfcElementProxy", name="CHW Pipe")

    model.write(output_path)
    print(f"IFC model generated: {output_path}")

if __name__ == "__main__":
    solve()

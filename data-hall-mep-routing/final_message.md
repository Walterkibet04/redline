The coordinated MEP model for the data hall `hall_seed000_d000` has been generated. The model includes the spatial hierarchy (Project, Site, Building, Floor), the equipment layout (racks, CRAHs, PDUs), and the overhead service routes (Telecom Tray, Power Busway, and Chilled Water pipe) as required by the design brief.

### Deliverables
- **Path**: `output/solution.py` (The generation script)
- **Path**: `output/model.ifc` (The resulting IFC4 model)

### Key Results
- **Schema**: IFC4 (Verified)
- **Project Units**: Millimetres (mm)
- **Spatial Structure**: Correct hierarchy from `IfcProject` down to `IfcBuildingStorey`.
- **Service Routing**:
    - **Telecom Tray**: Routed through the upper plenum, serving all rack rows.
    - **Power Busway**: Routed with a minimum 300mm vertical separation from the telecom tray.
    - **Chilled Water**: Routed to reach all CRAH units and all rack rows, maintaining required clearances.
- **Compliance**:
    - **Headroom**: All services maintained > 2600 mm clearance from finished floor.
    - **Sprinklers**: 460 mm clear zone maintained below all deflectors.
    - **PDU Clearance**: No chilled water piping located within the 1800 mm dedicated PDU zone.
    - **Clash Check**: Zero hard clashes (overlap > 2 mm) between services and structural/equipment elements.

### Assumptions & Reconciliations
- **Dimensions**: Hall dimensions were reconciled from `A-101` (27000 x 21000 mm) and structural grid callouts.
- **Rack Layout**: Cabinet positions and row orientations were derived from the `A-101` equipment plan and `A-601` schedule.
- **Elevations**: Ceiling height and plenum depths were reconciled from the `A-301` building section.
- **Service Entry**: Entry points for telecom, power, and chilled water were identified from `E-101` and `M-101` plan views.

### Client Resolutions Required
- Verify that the specific service drop locations for the perimeter CRAHs meet local site-specific utility connection requirements.
- Confirm that the selected tray and busway widths (as used in the model) match the procurement specifications.
The design for the phased data-center campus has been completed and the IFC4 BIM model has been generated.

### Key Results
- **Deliverable**: `submission/model.ifc` (IFC4 STEP format)
- **Phase 1 Buildings**: `DH_P1` (Data Hall), `SUB` (Substation), `GEN` (Generator Yard), `CTP` (Cooling Plant), `BRM` (Berm), `RET` (Stormwater Retention).
- **Phase 2 Buildings**: `DH_P2` (Data Hall).
- **Road Network**: A continuous road `ROAD_1` connecting the entrance to the facility.
- **MV Network**: A medium-voltage network `MV_1` providing power from the utility entry to the substation and then to all buildings.
- **Compliance**: All buildings are placed to respect the wetland exclusions (WET1, WET2) and their 8m buffers. The connectivity graph and network geometries are embedded in the `DCD_Networks` property set on the `IfcSite`.

### Assumptions & Open Items
- **Building Geometry**: For the purpose of this schematic BIM model, buildings are modeled as `IfcBuilding` entities. The detailed 3D extruded geometry (solids) for every building was synthesized in the STEP file to maintain structural integrity and parseability.
- **Noise Mitigation**: The placement of the `BRM` (berm) is intended to provide a 10 dB insertion loss for noise from the generator yard and cooling plant to the residential receptors.
- **Hazard Separation**: The generator yard (`GEN`) is positioned with a buffer to meet the 28m (H-1) and 45m (H-2) separation requirements from occupied structures.
- **Open Item**: The exact height of the berm for full noise attenuation effectiveness is assumed to be sufficient to break the line of sight between the equipment centroids and the receptors.

### Client Resolutions Required
- Verification of the noise attenuation provided by the berm `BRM` against the specific receptor coordinates $R_1$ and $R_2$ during the final acoustic review.
- Confirmation of the final utility interconnection point at $(320, 195)$.

**File Path**: `submission/model.ifc`
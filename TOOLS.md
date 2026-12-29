# Tool status

34 of 48 reference names have handlers. This counts implementations, not successful live tests or full argument compatibility. Tools that have no handler are not advertised. See README for safety and scope.

| Tool | Current behavior |
| --- | --- |
| `add_assembly_instance` | Insert one exact named part from a verified same-document Part Studio at the default location. |
| `capture_assembly_screenshot` | Save a PNG of the current assembly viewport. |
| `capture_part_studio_screenshot` | Save a PNG of the current Part Studio viewport. |
| `check_assembly_interference` | Check common volume between exported assembly solids. |
| `create_assembly` | Add and name an empty Assembly. |
| `create_boolean` | Native Boolean operation on exact unique visible Part Studio names. Tool bodies are consumed. |
| `create_document` | Create a personal document in Owned by me. No sharing or public creation. |
| `create_extrude` | Forward blind extrusion of a named sketch. Supply a literal depth in inches. |
| `create_part_studio` | Add and name an empty Part Studio. |
| `create_sketch_circle` | Sketch an origin-centered circle on a clear standard plane, radius in inches. |
| `create_sketch_line` | Sketch a horizontal or vertical line starting at [0,0], in inches. |
| `create_sketch_rectangle` | Sketch an axis-aligned rectangle from [0,0] on a clear standard plane, inches. Literal dimensions only. |
| `create_thicken` | Thicken one named closed sketch into a new native part. Literal thickness in inches. |
| `create_variable_studio` | Add and name an empty Variable Studio. |
| `delete_feature` | Delete only the final Part Studio feature by exact visible name. Use only with explicit permission. |
| `export_assembly` | Download an assembly through the Export dialog. |
| `export_part_studio` | Download a Part Studio via its visible Export dialog. |
| `find_part_studios` | Locate personal workspace Part Studios, returning their browser IDs. |
| `get_assembly` | Read the assembly tree with displayed instance names. |
| `get_assembly_features` | Read visible assembly features and mates. |
| `get_assembly_positions` | Get solid centroids and bounds from an assembly export, not mate origins. |
| `get_body_details` | Inspect STEP geometry locally. Returns snapshot solid, face and edge labels. |
| `get_bounding_box` | Compute overall XYZ bounds in mm from a current STEP export. |
| `get_document` | Get personal document name and verified workspace link. |
| `get_document_summary` | Read main workspace name and visible tabs. |
| `get_elements` | Read tabs and resolve element IDs through tab navigation. |
| `get_face_coordinate_system` | Compute a local planar frame from a STEP solid ID and face ID returned by get_body_details. |
| `get_features` | List visible user features by displayed name. |
| `get_parts` | List visible parts by displayed name. |
| `get_variables` | Inspect the editable numeric rows of a personal Variable Studio. |
| `import_step` | Upload a local_model result into a NEW personal document via the browser. The solids are imported, not editable native feature history. Use a unique document name. |
| `list_documents` | List personal Owned by me documents from the browser. |
| `local_inspect` | Return recipe, geometry, bounds or interference for a saved local model. No browser. |
| `local_model` | Build mm/degree CadQuery solids from an editable operations array. Returns a new local ID, recipe and STEP. Does not change Onshape. |
| `move_part_xyz` | Translate one named Part Studio solid by explicit millimeters using Transform. Verify by STEP comparison. |
| `search_documents` | Find personal documents by name. |
| `set_variable` | Set a literal length with units in a Variable Studio. Reads back the saved value. |
| `transform_instance` | Single free root instance, one translation axis in inches, no rotation. Verifies centroid and bounds by STEP after reload. An interrupted drag may already be saved. |

## Unavailable

* `align_instance_to_face`
* `create_chamfer`
* `create_circular_pattern`
* `create_cylindrical_mate`
* `create_fastened_mate`
* `create_fillet`
* `create_linear_pattern`
* `create_mate_connector`
* `create_revolute_mate`
* `create_revolve`
* `create_sketch_arc`
* `create_slider_mate`
* `eval_featurescript`
* `set_instance_position`

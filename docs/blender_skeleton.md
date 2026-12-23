# The skeleton in Blender

**Open:** File › Import › glTF 2.0, for example `packs/core/groups/female_medium_humanoid_m/bodies/young_human/mesh.glb`.

**See the skeleton:**
- Click the armature. In the Object Data tab (the little running figure), go to Viewport Display and turn on **In Front**, so the bones show through the mesh.
- In the viewport's Overlays menu, make sure Bones is on.
- `Ctrl+Tab` switches to Pose Mode. Select a bone and press `R` to turn it and see the mesh follow; `Alt+R` puts it back.

**Add a bone:**
- Select the armature and press `Tab` for Edit Mode.
- Select a bone's tip and press `E` to pull out a child bone from it. Or press `Shift+A` for a loose bone at the 3D cursor, and set its parent in the Bone tab › Relations.
- `F2` renames it.

**Weights:** a vertex group with the bone's exact name, then Assign (Edit Mode) or Weight Paint (`Ctrl+Tab` with the mesh selected).

**Export:** File › Export › glTF 2.0.

**Note:** the importer folds weights on any bone the group's skeleton doesn't have into its parent. A new bone works in Blender, but not yet in the game.

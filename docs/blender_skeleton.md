# The skeleton in Blender

**Open:** File › Import › glTF 2.0, for example `packs/core/groups/female_medium_humanoid_m/bodies/young_human/mesh.glb`.

**What isn't ours:** a new Blender scene starts with a 2 m cube, a camera and a light. They're Blender's, not in the file; select the cube and press `X` to delete it. To start without them every time, delete them in an empty scene and use File › Defaults › Save Startup File. The red-and-white ring at the feet is the 3D cursor, where new objects are placed.

**See the skeleton:**
- Click the armature. In the Object Data tab (the little running figure), go to Viewport Display and turn on **In Front**, so the bones show through the mesh.
- Set **Display As: Stick** there too. Each bone becomes a line from joint to joint. The default, Octahedral, draws a ball at each end of a thin diamond, and inside the mesh often only the balls show. The balls' size follows the bone's length, not its weight.
- In the viewport's Overlays menu, make sure Bones is on.
- `Ctrl+Tab` switches to Pose Mode. Select a bone and press `R` to turn it and see the mesh follow; `Alt+R` puts it back.

**See the weights:** weights belong to the mesh, not the bones. Select the mesh, switch to Weight Paint mode, and pick a bone's vertex group in the Object Data tab (the green triangle) › Vertex Groups, for example `Spine`. Blue means no influence, red means full. If the whole mesh is black or blue, the group picked carries no weight there (such as `Root`): pick another.

**What Blender doesn't show:** the shapes the cloth, hair and sleeves bump into (spheres and capsules on the head, trunk, hips and legs) aren't in the file. The engine adds them in code: engine/adapter/DrapeCloth.cs, HairSwing.cs and SleeveSwing.cs.

**Add a bone:**
- Select the armature and press `Tab` for Edit Mode.
- Select a bone's tip and press `E` to pull out a child bone from it. Or press `Shift+A` for a loose bone at the 3D cursor, and set its parent in the Bone tab › Relations.
- `F2` renames it.

**Weights:** a vertex group with the bone's exact name, then Assign (Edit Mode) or Weight Paint (`Ctrl+Tab` with the mesh selected).

**Export:** File › Export › glTF 2.0.

**Note:** the importer folds weights on any bone the group's skeleton doesn't have into its parent. A new bone works in Blender, but not yet in the game.

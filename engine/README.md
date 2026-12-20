# engine

The Godot .NET project: the viewer and the engine adapter.

- `adapter/`: loads cooked assets by ID and applies the folder conventions (texture.png by name, `-colonly` collision, glTF lights converted from candela, rigid bodies from `mass`). `Npc.cs` builds an NPC from its file: body, skin texture, eyeballs attached to the eye bones, and an AnimationPlayer with the group's clips (`<group>/animations/`), playing `idle_talkingphone_loop` or the clip named by `animation:`; slider values from `sliders:`; and a second AnimationPlayer looping the facial clip named by `face_animation:` (`core/animations/face/`), with its sound from the Head bone (docs/formats/face_clips.md). `AssetCache.cs` shares textures and clips between NPCs (docs/design.md, Shared assets).
- `viewer/`: shows one interior through a fourth wall, with an orbit camera and live reload.

## Run

From the repository root:

```bash
./run viewer                                     # opens testbed/interiors/test_room
./run viewer --interior=testbed/interiors/test_room
./run viewer --screenshot=build/shots/view.png --yaw=30 --pitch=22 --distance=7
./run viewer --screenshot=build/shots/face.png --target=-1.18,1.66,0.62 --distance=0.6 --pitch=0
./run viewer --screenshot=build/shots/npc2.png --focus=2 --yaw=80    # NPC 2's neck and face, from its left
```

Mouse: left- or right-drag turns the camera around what it looks at, middle-drag pans, wheel zooms (down to 10 cm). Arrow keys turn it too. C toggles clay view: NPCs in plain grey, so shape problems show apart from texture ones (`--clay` starts in it). J turns the swinging of the soft bones off and on (`--stiff` starts with it off), and L plays in slow motion. Keys 1 to 9 and 0 (for 10) look at that NPC's neck and face from the front, and with Shift at NPCs 11 to 20; the viewer prints the numbers when it loads. R resets the camera. Saving any file under `packs/` reloads the interior and keeps the camera where it is.

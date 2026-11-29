# engine

The Godot .NET project: the viewer and the engine adapter.

- `adapter/`: loads cooked assets by ID and applies the folder conventions (texture.png by name, `-colonly` collision, glTF lights converted from candela).
- `viewer/`: shows one interior through a fourth wall, with an orbit camera and live reload.

## Run

From the repository root:

```bash
./run viewer                                     # opens testbed/interiors/test_room
./run viewer --interior=testbed/interiors/test_room
./run viewer --screenshot=build/shots/view.png --yaw=30 --pitch=22 --distance=7
```

Mouse: left-drag orbits, right- or middle-drag pans, wheel zooms. R resets the camera. Saving any file under `packs/` reloads the interior and keeps the camera where it is.

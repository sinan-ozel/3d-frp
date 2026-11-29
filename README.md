# NPC World (3d-frp)

A pack-driven 3D platform for games set in lit interior rooms. NPCs are assembled from swappable parts: a body triplet, a head with its own animations, a hair set, and body and face textures. They act through story-like scripted behaviors that an LLM can choose from.

Status: design phase. No code yet.

## Documents

- [Design](docs/design.md): how the platform works.
- [Requirements](docs/requirements.md): what it must do, with IDs, milestones and checks.
- [Folder structure](docs/folder_structure.md): where everything lives.
- [File formats](docs/formats/): one page per YAML format, starting with [placements.yaml](docs/formats/placements.md).
- [Architecture decisions](docs/adr/).

## Host requirements

Everything else runs in Docker.

| Tool | Version | Used for |
| --- | --- | --- |
| Godot, .NET build | see [versions.yaml](versions.yaml) | the viewer window |
| .NET SDK | see [versions.yaml](versions.yaml) | building C# core and engine code |
| Docker with Compose | recent | every script and headless run |
| NVIDIA container runtime | optional | GPU screenshots in headless runs |
| Blender | see [versions.yaml](versions.yaml) | interactive asset authoring |
| git-lfs | any | large binary assets |

After cloning, run `git lfs install` once.

## Licence

The code and documents are under the [MIT License](LICENSE). Assets in packs keep their own licences, which are recorded in each asset's provenance entry.

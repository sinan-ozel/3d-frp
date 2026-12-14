# NPC World (3d-frp)

A pack-driven 3D platform for games set in lit interior rooms. NPCs come from character groups (one character or a family on one base mesh) and share one body and one facial animation library through standard bone and blend-shape names. They act through story-like scripted behaviors that an LLM can choose from.

Status: early. A Godot viewer shows the testbed room live, with real-time lighting and physics; asset importers are in `tools/importers/`.

## Documents

- [Design](docs/design.md): how the platform works.
- [Requirements](docs/requirements.md): what it must do, with IDs, milestones and checks.
- [Folder structure](docs/folder_structure.md): where everything lives.
- [File formats](docs/formats/): one page per YAML format, starting with [placements.yaml](docs/formats/placements.md).
- [Architecture decisions](docs/adr/).
- [Asset sources](docs/asset_sources.md): candidate characters, animations and textures with links, rejected uploads, and how to import each.
- [Make your own people with MPFB](docs/mpfb.md): for modders, from installing the Blender add-on to a group in the engine.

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

The code and documents are Copyright (c) 2026 Sinan Ozel and licensed under the [GNU General Public License, version 3](LICENSE). Assets in packs keep their own licences, which are recorded in each asset's provenance entry.

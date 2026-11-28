# ADR 0002: Every script runs in Docker

Date: 2026-11-28 · Status: accepted

## Context

Tools need specific Python libraries (glTF, image processing, colour science) and headless Blender and Godot. Installing these on the host drifts between machines and over time.

## Decision

- Every script runs in a Docker container defined in the repository, started with `./run <tool>`, which calls `docker compose run <tool>`.
- Only the Godot viewer window, interactive Blender and the `./run` wrapper run on the host.
- No host Python packages, and no uv.
- Base images and library versions are pinned. Engine versions come from `versions.toml`.
- Containers run as the host user, with the repository mounted, and write only to `build/` and to the pack being cooked.

## Consequences

- The host needs Docker, plus the NVIDIA container runtime for GPU screenshots in headless runs.
- The file watcher runs in a container and sees host edits through the bind mount.
- Requirements NF-10 to NF-12.

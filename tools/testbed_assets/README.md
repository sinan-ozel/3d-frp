# testbed_assets

Generates the testbed pack's procedural meshes and textures: a 5 x 4 m room with a 3 m ceiling, a 1.2 x 0.8 m table with its top at 0.75 m, and a ceiling lamp with a 64 cd point light. The geometry is exact, so tests can assert against it.

```bash
./run testbed_assets
```

Runs in Docker with no network access and writes into `packs/testbed/`. The output is deterministic.

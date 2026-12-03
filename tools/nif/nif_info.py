"""Print what a NIF file holds: version, node tree with transforms, and skinned meshes with their bones.

  ./run nif_info downloaded/<folder>/skeleton.nif

Uses PyFFI. It reads Skyrim (LE) NIFs; files from later games, such as Skyrim SE's BSTriShape
meshes, may not parse, and the tool says so.
"""

import sys

from pyffi.formats.nif import NifFormat


def describe(block, depth=0):
    name = block.name.decode(errors="replace") if hasattr(block, "name") else ""
    line = f"{'  ' * depth}{type(block).__name__} {name!r}"
    if isinstance(block, NifFormat.NiAVObject):
        t = block.translation
        line += f"  at ({t.x:.3f}, {t.y:.3f}, {t.z:.3f}) scale {block.scale:.3f}"
    print(line)
    if isinstance(block, NifFormat.NiGeometry) and block.is_skin():
        skin = block.skin_instance
        bones = [b.name.decode(errors="replace") for b in skin.bones if b]
        print(f"{'  ' * depth}  skinned to {len(bones)} bones: {', '.join(bones[:12])}{' ...' if len(bones) > 12 else ''}")
    for child in getattr(block, "children", []) or []:
        if child:
            describe(child, depth + 1)


def main(path):
    data = NifFormat.Data()
    with open(path, "rb") as f:
        data.inspect(f)
        print(f"{path}: NIF version 0x{data.version:08x}, user version {data.user_version}, "
              f"Bethesda version {data.user_version_2}")
        f.seek(0)
        try:
            data.read(f)
        except Exception as e:                      # noqa: BLE001: report any parse failure plainly
            raise SystemExit(f"could not read the blocks ({type(e).__name__}: {e}); PyFFI may not know this game's format")
    for root in data.roots:
        describe(root)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])

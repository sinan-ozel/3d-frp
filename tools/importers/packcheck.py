"""Group names across packs (docs/folder_structure.md, Mods). The viewer runs the same check at start
(engine/adapter/PackCheck.cs).

  ./run packcheck

A group folder is <pack>/groups/<name>/. One that holds reference/ or skeleton/ defines the group
<name>; one without either extends the group <name> that another pack defines. Errors:
- two packs define the same group;
- a pack extends a group that no pack defines;
- an extending pack has a part that the defining pack already has, such as bodies/ecorche, and
  its pack.yaml does not list that part's ID under replaces:.

A part is an entry two levels down (bodies/ecorche, skins/ecorche, animations/idle_loop), named
without extensions so that a texture's companion maps (ecorche.normal.png) count as the texture.
"""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFINES = ("reference", "skeleton")
NOT_PARTS = {"provenance.yaml"}


def pack_folders(root):
    """Every pack folder: packs/*, mods/*, games/*/packs/*."""
    roots = [root / "packs", root / "mods", *sorted(root.glob("games/*/packs"))]
    return [p for r in roots if r.is_dir() for p in sorted(r.iterdir()) if p.is_dir()]


def parts(group):
    """The part IDs in a group folder, relative to it: category/name."""
    out = set()
    for cat in group.iterdir():
        if cat.is_dir() and cat.name not in DEFINES:
            for e in cat.iterdir():
                if e.name not in NOT_PARTS and "LICENSE" not in e.name:
                    out.add(f"{cat.name}/{e.name.split('.')[0]}")
    return out


def replaced(pack):
    f = pack / "pack.yaml"
    data = (yaml.safe_load(f.read_text()) or {}) if f.exists() else {}
    return set((data.get("replaces") or {}).keys())


def check(root=ROOT):
    """A list of error messages; empty when the packs agree."""
    defines, extends = {}, {}
    for pack in pack_folders(root):
        groups = pack / "groups"
        for g in sorted(x for x in groups.iterdir() if x.is_dir()) if groups.is_dir() else []:
            kind = defines if any((g / d).is_dir() for d in DEFINES) else extends
            kind.setdefault(g.name, []).append(pack)
    errors = []
    for name, packs in sorted(defines.items()):
        if len(packs) > 1:
            where = ", ".join(str(p.relative_to(root) / "groups" / name) for p in packs)
            errors.append(f"group '{name}' is defined by more than one pack ({where}). Rename one, or "
                          f"remove its reference/ and skeleton/ so that it extends the other.")
    for name, packs in sorted(extends.items()):
        if name not in defines:
            for p in packs:
                errors.append(f"{p.relative_to(root)}/groups/{name} extends group '{name}', which no pack "
                              f"defines (no pack has groups/{name}/reference/ or skeleton/).")
            continue
        owner = defines[name][0]
        theirs = parts(owner / "groups" / name)
        for p in packs:
            allowed = replaced(p)
            for part in sorted(parts(p / "groups" / name) & theirs):
                old = f"{owner.name}/groups/{name}/{part}"
                if old not in allowed:
                    errors.append(f"{p.relative_to(root)}/groups/{name}/{part} has the same ID as {old}. "
                                  f"Give it another name, or list it under replaces: in {p.name}/pack.yaml.")
    return errors


def main():
    errors = check()
    for e in errors:
        print("ERROR " + e)
    print(f"{len(errors)} error(s)" if errors else "packs agree")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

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

Garments (docs/formats/garments.md), <group>/garments/<name>/, are checked too: the mesh, garment.yaml
with slots the group has, and every look's texture. A group's slots are SLOTS, or the list in the
slots.yaml of the pack that defines it. Overlays, <group>/overlays/<name>/, likewise, without a mesh;
an overlay with textures/neutral.png, worn in a colour, needs no look, and its opacity is above 0 and at most 1.
Hair (docs/formats/hair.md), <group>/hair/<name>/: the mesh, provenance, the neutral picture, hair.yaml
(label, length, hair_texture) and every look's texture. Hair colours, <pack>/hair_colours/<name>.yaml, and
cloth colours, <pack>/cloth_colours/<name>.yaml: a colour in hex, and no name in two packs.
Eyes (docs/formats/eyes.md), <pack>/eyes/<name>/: iris.png, provenance.yaml and eye.yaml (centre, iris,
pupil, closes, pupil_range), and no name in two packs.
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFINES = ("reference", "skeleton")
NOT_PARTS = {"provenance.yaml", "README.md"}
SLOTS = ("feet", "legs", "thighs", "waist", "torso", "left_arm", "right_arm", "left_forearm", "right_forearm", "coat")
GARMENT_FILES = ("garment", "provenance")          # the .yaml files of a garment that are not looks
OVERLAY_FILES = ("overlay", "provenance")          # and of an overlay
HAIR_FILES = ("hair", "provenance", "neutral")     # and of a hair
# A hair's length when let down, by number (docs/formats/hair.md), and how its strands lie.
LENGTHS = ("shaved", "military", "short", "shoulder", "mid_back", "waist")
HAIR_TEXTURES = ("straight", "wavy", "curly")
CLOSES = ("circular",)                       # how an eye's pupil narrows (docs/formats/eyes.md)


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


def group_slots(group):
    """The slots of the group defined by this folder."""
    f = group / "slots.yaml"
    return list(yaml.safe_load(f.read_text()) or []) if f.exists() else list(SLOTS)


def slot_errors(slots, known, group):
    if not slots or not isinstance(slots, list):
        return ["no slots"]
    return [f"the group '{group}' has no slot '{s}' (it has {', '.join(known)})" for s in slots if s not in known] + \
        [f"the slot '{s}' is listed twice" for s in sorted({s for s in slots if slots.count(s) > 1})]


def look_errors(folder, where, not_looks, needed=True):
    errors = []
    looks = [x for x in sorted(folder.glob("*.yaml")) if x.stem not in not_looks]
    if not looks and needed:
        errors.append(f"{where} has no look, such as {folder.name}.yaml with a label and a texture")
    for look in looks:
        texture = (yaml.safe_load(look.read_text()) or {}).get("texture")
        if not texture or not (folder / "textures" / texture).is_file():
            errors.append(f"{where}/{look.name}: " + (f"no file textures/{texture}" if texture else "no texture"))
    return errors


def hair_errors(f):
    """What is wrong with a hair.yaml: label, length {number, name} and hair_texture."""
    if not f.exists():
        return ["missing: it gives the label, length and hair_texture"]
    data = yaml.safe_load(f.read_text()) or {}
    errors = [] if data.get("label") else ["no label"]
    length = data.get("length")
    scale = ", ".join(f"{i} {n}" for i, n in enumerate(LENGTHS))
    if not isinstance(length, dict) or length.get("number") not in range(len(LENGTHS)) \
            or isinstance(length.get("number"), bool) or length.get("name") != LENGTHS[length["number"]]:
        errors.append(f"length is a number and its name, one of {scale}, such as {{number: 3, name: shoulder}}; not {length!r}")
    if data.get("hair_texture") not in HAIR_TEXTURES:
        errors.append(f"hair_texture is one of {', '.join(HAIR_TEXTURES)}, not {data.get('hair_texture')!r}")
    return errors


def garment_errors(group, known, root):
    """What is wrong with the garments, overlays and hair in one group folder."""
    errors = []
    for g in sorted(x for x in (group / "garments").glob("*") if x.is_dir()):
        where = g.relative_to(root)
        if not (g / "mesh.glb").exists():
            errors.append(f"{where} has no mesh.glb")
        f = g / "garment.yaml"
        data = (yaml.safe_load(f.read_text()) or {}) if f.exists() else {}
        errors += [f"{where}/garment.yaml: {e}" for e in slot_errors(data.get("slots"), known, group.name)]
        if not isinstance(data.get("swing", False), bool):
            errors.append(f"{where}/garment.yaml: swing is true or false, not {data['swing']!r}")
        if not isinstance(data.get("running", True), bool):
            errors.append(f"{where}/garment.yaml: running is true or false, not {data['running']!r}")
        errors += look_errors(g, where, GARMENT_FILES)
    for o in sorted(x for x in (group / "overlays").glob("*") if x.is_dir()):
        where = o.relative_to(root)
        f = o / "overlay.yaml"
        data = (yaml.safe_load(f.read_text()) or {}) if f.exists() else {}
        errors += [f"{where}/overlay.yaml: {e}" for e in slot_errors(data.get("slots"), known, group.name)]
        opacity = data.get("opacity", 1)
        if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or not 0 < opacity <= 1:
            errors.append(f"{where}/overlay.yaml: opacity is above 0 and at most 1, not {opacity!r}")
        errors += look_errors(o, where, OVERLAY_FILES, needed=not (o / "textures" / "neutral.png").is_file())
        if (group / "garments" / o.name).is_dir():
            errors.append(f"{where}: the group has a garment of the same name; an NPC file could not tell them apart")
    for h in sorted(x for x in (group / "hair").glob("*") if x.is_dir()):
        where = h.relative_to(root)
        errors += [f"{where} has no {f}" for f in ("mesh.glb", "provenance.yaml", "textures/neutral.png")
                   if not (h / f).exists()]
        errors += [f"{where}/hair.yaml: {e}" for e in hair_errors(h / "hair.yaml")]
        errors += look_errors(h, where, HAIR_FILES, needed=False)
    return errors


def colour_errors(root):
    """What is wrong with the palettes of every pack: <pack>/hair_colours/<name>.yaml and cloth_colours/."""
    errors = []
    for folder, what in (("hair_colours", "hair colour"), ("cloth_colours", "cloth colour")):
        seen = {}
        for pack in pack_folders(root):
            for f in sorted((pack / folder).glob("*.yaml")):
                where = f.relative_to(root)
                if f.stem in seen:
                    errors.append(f"{where}: the {what} '{f.stem}' is also in {seen[f.stem]}; rename one")
                seen.setdefault(f.stem, where)
                colour = str((yaml.safe_load(f.read_text()) or {}).get("colour", ""))
                if not re.fullmatch(r"[0-9a-fA-F]{6}", colour):
                    errors.append(f"{where}: colour is six hex digits in quotes, such as \"8c4228\", not {colour!r}")
    return errors


def eye_errors(root):
    """What is wrong with the eyes of every pack: <pack>/eyes/<name>/ (docs/formats/eyes.md)."""
    errors, seen = [], {}
    for pack in pack_folders(root):
        for d in sorted(x for x in (pack / "eyes").glob("*") if x.is_dir()):
            where = d.relative_to(root)
            if d.name in seen:
                errors.append(f"{where}: the eye '{d.name}' is also in {seen[d.name]}; rename one")
            seen.setdefault(d.name, where)
            for f in ("eye.yaml", "iris.png", "provenance.yaml"):
                if not (d / f).exists():
                    errors.append(f"{where}: no {f}")
            if not (d / "eye.yaml").exists():
                continue
            e = yaml.safe_load((d / "eye.yaml").read_text()) or {}
            try:
                centre, iris, pupil = [float(x) for x in e.get("centre", [])], float(e.get("iris", 0)), float(e.get("pupil", 0))
                low, high = [float(x) for x in e.get("pupil_range", [0.2, 0.7])]
            except (TypeError, ValueError):
                errors.append(f"{where}/eye.yaml: centre, iris, pupil and pupil_range are numbers")
                continue
            if len(centre) != 2 or not 0 < pupil < iris:
                errors.append(f"{where}/eye.yaml: centre is two numbers, and 0 < pupil < iris")
            if not 0 < low < high < 1:
                errors.append(f"{where}/eye.yaml: pupil_range is two numbers, 0 < brightest < darkest < 1")
            if e.get("closes", "circular") not in CLOSES:
                errors.append(f"{where}/eye.yaml: closes is one of {', '.join(CLOSES)}, not {e.get('closes')!r}")
    return errors


def check(root=ROOT):
    """A list of error messages; empty when the packs agree."""
    defines, extends = {}, {}
    for pack in pack_folders(root):
        groups = pack / "groups"
        for g in sorted(x for x in groups.iterdir() if x.is_dir()) if groups.is_dir() else []:
            kind = defines if any((g / d).is_dir() for d in DEFINES) else extends
            kind.setdefault(g.name, []).append(pack)
    errors = colour_errors(root) + eye_errors(root)
    for name, packs in sorted(defines.items()):
        if len(packs) > 1:
            where = ", ".join(str(p.relative_to(root) / "groups" / name) for p in packs)
            errors.append(f"group '{name}' is defined by more than one pack ({where}). Rename one, or "
                          f"remove its reference/ and skeleton/ so that it extends the other.")
    for name, packs in sorted(defines.items()):
        for p in [*packs, *extends.get(name, [])]:
            errors += garment_errors(p / "groups" / name, group_slots(packs[0] / "groups" / name), root)
            if p not in packs and (p / "groups" / name / "slots.yaml").exists():
                errors.append(f"{p.relative_to(root)}/groups/{name}/slots.yaml: only the pack that defines the group sets its slots")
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

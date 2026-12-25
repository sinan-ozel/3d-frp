"""Generate a tavern to demo and test in: the room and its furniture, from boxes and cylinders with
procedural textures (generate.py's), so nothing is downloaded and everything is ours (MIT).

Writes, under packs/:
  testbed/interiors/tavern/mesh.glb            10 x 8 m room, 3.2 m to the ceiling, beams, panelled walls
  core/static/counters/bar_counter/            3 x 0.65 m, 1.05 m high, a foot rail
  core/static/tables/tavern_table/             2 x 0.85 m, top at 0.76 m
  core/static/tables/round_table/              0.9 m across, top at 0.76 m, on one post
  core/static/seats/bench/                     1.8 x 0.35 m, seat at 0.46 m
  core/static/seats/stool/                     0.34 m across, seat at 0.46 m
  core/static/seats/bar_stool/                 0.36 m across, seat at 0.76 m, a foot ring
  core/static/containers/barrel/               0.9 m high, 0.62 m across at the middle, iron hoops
  core/static/shelves/wall_shelf/              2 x 0.32 m, 1.9 m high, bottles and jugs on it
  core/static/fireplaces/stone_fireplace/      2 m wide, 1.6 m high, embers that light the room
  core/static/lamps/chandelier/                a wheel of candles, hung 0.9 m below the ceiling
  core/static/tableware/mug/                   a tankard, 0.14 m high

Each origin is on the floor at the object's middle (the chandelier's at its ceiling mount), its front
towards +z. Run through Docker: docker compose run --rm -T --entrypoint python testbed_assets
/repo/tools/testbed_assets/tavern.py /repo
"""

import sys
from pathlib import Path

import numpy as np

from generate import PROVENANCE, floor_planks, painted_metal, plaster, rng, smooth_noise, to_image, wood, write
from glb import Glb
from shapes import box, cylinder, disc, frustum, merge, sphere

PACKS = Path(sys.argv[1] if len(sys.argv) > 1 else ".") / "packs"
ROOM = PACKS / "testbed" / "interiors" / "tavern"
STATIC = PACKS / "core" / "static"

ROOM_X, ROOM_Z, ROOM_H, WALL = 10.0, 8.0, 3.2, 0.15
PANEL_H = 1.0            # the wooden panelling up the walls

DARK_WOOD = dict(base=(0.30, 0.18, 0.09), dark=(0.16, 0.09, 0.04))
OAK = dict(base=(0.52, 0.34, 0.18), dark=(0.30, 0.18, 0.08))


def moved(part, x=0.0, y=0.0, z=0.0):
    p, n, u, i = part
    return p + np.array([x, y, z]), n, u, i


def along_x(part):
    """A part made along y (a cylinder), laid along x: y and x swapped, the winding turned back."""
    p, n, u, i = part
    return p[:, [1, 0, 2]], n[:, [1, 0, 2]], u, i.reshape(-1, 3)[:, ::-1].ravel()


def rod(a, b, radius, segments=6):
    """A thin cylinder from point a to point b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = float(np.linalg.norm(b - a))
    p, n, u, i = cylinder(radius, length, 0.0, segments=segments)
    y = (b - a) / length
    x = np.cross(y, [0, 0, 1.0]) if abs(y[2]) < 0.9 else np.cross(y, [1.0, 0, 0])
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    rot = np.stack([x, y, z], 1)
    return p @ rot.T + a, n @ rot.T, u, i


def stone(seed, size=1024, rows=8):
    """Rough blocks in courses, offset each course, with dark mortar between."""
    r = rng(seed)
    img = np.zeros((size, size, 3))
    h = size // rows
    for row in range(rows):
        w = int(h * (1.4 + 0.6 * r.random()))
        x = -int(r.random() * w)
        while x < size:
            bw = int(w * (0.7 + 0.6 * r.random()))
            shade = 0.75 + 0.35 * r.random()
            tint = np.array([0.52, 0.50, 0.47]) * shade + (r.random(3) - 0.5) * 0.04
            x0, x1 = max(x, 0), min(x + bw, size)
            if x1 > x0:
                img[row * h:(row + 1) * h, x0:x1] = tint
                img[row * h:row * h + 4, x0:x1] *= 0.35          # mortar under each course
                img[row * h:(row + 1) * h, x0:x0 + 4] *= 0.35    # and between blocks
            x += bw
    n = smooth_noise(r, size, size, 48)
    return to_image(img * (0.85 + 0.3 * n[..., None]))


def iron(seed):
    return painted_metal(seed, color=(0.11, 0.11, 0.12))


def static_folder(category, name):
    d = STATIC / category / name
    d.mkdir(parents=True, exist_ok=True)
    write(d / "provenance.yaml", PROVENANCE.replace("generate.py", "tavern.py"))
    return d


def collider(g, name, size, centre, mat):
    g.node(name + "-colonly", mesh=g.mesh(name + "_col", [(box(size, centre), mat)]))


# -- the room ---------------------------------------------------------------

def tavern_room(path):
    g = Glb()
    floor_m = g.material("floor", texture=g.image(floor_planks(110), "floor"), roughness=0.75)
    wall_m = g.material("wall", texture=g.image(plaster(120, color=(0.80, 0.72, 0.58)), "wall"), roughness=0.95)
    ceil_m = g.material("ceiling", texture=g.image(plaster(130, color=(0.62, 0.55, 0.45)), "ceiling"), roughness=0.95)
    panel_m = g.material("panel", texture=g.image(wood(140, **DARK_WOOD), "panel"), roughness=0.6)
    beam_m = g.material("beam", texture=g.image(wood(150, **DARK_WOOD), "beam"), roughness=0.7)

    hx, hz, t = ROOM_X / 2, ROOM_Z / 2, WALL
    full_x, full_z, full_h = ROOM_X + 2 * t, ROOM_Z + 2 * t, ROOM_H + 2 * t
    pieces = {
        "floor": ((full_x, t, full_z), (0, -t / 2, 0), floor_m, 2.0),
        "viewer_ceiling": ((full_x, t, full_z), (0, ROOM_H + t / 2, 0), ceil_m, 2.0),
        "viewer_wall_north": ((full_x, full_h, t), (0, ROOM_H / 2, -hz - t / 2), wall_m, 2.0),
        "viewer_wall_south": ((full_x, full_h, t), (0, ROOM_H / 2, hz + t / 2), wall_m, 2.0),
        "viewer_wall_east": ((t, full_h, ROOM_Z), (hx + t / 2, ROOM_H / 2, 0), wall_m, 2.0),
        "viewer_wall_west": ((t, full_h, ROOM_Z), (-hx - t / 2, ROOM_H / 2, 0), wall_m, 2.0),
    }
    for name, (size, centre, mat, uvs) in pieces.items():
        g.node(name, mesh=g.mesh(name, [(box(size, centre, uv_scale=uvs), mat)]))
        g.node(name + "-colonly", mesh=g.mesh(name + "_col", [(box(size, centre), mat)]))
    # panelling up the walls, with a rail on top; hidden with its wall from the viewer's camera
    d = 0.03
    panels = {
        "viewer_wall_north_panel": ((ROOM_X, PANEL_H, d), (0, PANEL_H / 2, -hz + d / 2)),
        "viewer_wall_south_panel": ((ROOM_X, PANEL_H, d), (0, PANEL_H / 2, hz - d / 2)),
        "viewer_wall_east_panel": ((d, PANEL_H, ROOM_Z), (hx - d / 2, PANEL_H / 2, 0)),
        "viewer_wall_west_panel": ((d, PANEL_H, ROOM_Z), (-hx + d / 2, PANEL_H / 2, 0)),
    }
    for name, (size, centre) in panels.items():
        rail = list(size); rail[1] = 0.06
        rail = [s + 0.03 if s == d else s for s in rail]
        top = (centre[0], PANEL_H, centre[2])
        g.node(name, mesh=g.mesh(name, [(merge(box(size, centre, uv_scale=1.0), box(rail, top, uv_scale=1.0)), panel_m)]))
    # beams across the ceiling, every 2 m, and one along the middle
    beams = [box((0.2, 0.22, ROOM_Z), (x, ROOM_H - 0.11, 0), uv_scale=1.5) for x in np.arange(-4, 4.1, 2.0)]
    beams.append(box((ROOM_X, 0.18, 0.18), (0, ROOM_H - 0.31, 0), uv_scale=1.5))
    g.node("viewer_ceiling_beams", mesh=g.mesh("beams", [(merge(*beams), beam_m)]))
    g.write(path)


# -- furniture --------------------------------------------------------------

def bar_counter(d):
    """3 m long, 0.65 m deep, top at 1.05 m; the customers' side is +z, with a foot rail."""
    g = Glb()
    top_m = g.material("top", texture=g.image(wood(201, **OAK), "top"), roughness=0.4)
    body_m = g.material("body", roughness=0.6)                       # texture.png: dark wood
    rail_m = g.material("rail", texture=g.image(iron(202), "rail"), roughness=0.4, metallic=0.7)
    L, D, H = 3.0, 0.65, 1.05
    top = box((L + 0.1, 0.06, D + 0.1), (0, H - 0.03, 0.03), uv_scale=1.0)
    body = merge(box((L, H - 0.06, D - 0.1), (0, (H - 0.06) / 2, -0.03), uv_scale=1.0),
                 *(box((0.08, H - 0.1, 0.04), (x, (H - 0.1) / 2, D / 2 - 0.06), uv_scale=1.0)   # posts on the front
                   for x in np.linspace(-L / 2 + 0.04, L / 2 - 0.04, 7)),
                 box((L, 0.1, 0.04), (0, 0.05, D / 2 - 0.06), uv_scale=1.0))                      # kick board
    rail = moved(along_x(cylinder(0.022, L / 2 - 0.1, -L / 2 + 0.1, segments=12)), 0, 0.22, D / 2 + 0.12)
    g.node("counter", mesh=g.mesh("counter", [(top, top_m), (body, body_m), (rail, rail_m)]))
    collider(g, "counter", (L + 0.1, H, D + 0.1), (0, H / 2, 0.03), body_m)
    g.write(d / "mesh.glb")
    wood(203, **DARK_WOOD).save(d / "texture.png", optimize=True)


def tavern_table(d):
    """2 x 0.85 m, top 6 cm thick at 0.76 m, four thick legs and a stretcher."""
    g = Glb()
    m = g.material("wood", roughness=0.55)
    top = box((2.0, 0.06, 0.85), (0, 0.73, 0), uv_scale=1.0)
    legs = merge(*(box((0.09, 0.70, 0.09), (x, 0.35, z), uv_scale=1.0) for x in (-0.85, 0.85) for z in (-0.3, 0.3)))
    stretch = merge(box((1.6, 0.06, 0.05), (0, 0.15, 0), uv_scale=1.0),
                    *(box((0.05, 0.06, 0.6), (x, 0.15, 0), uv_scale=1.0) for x in (-0.85, 0.85)))
    g.node("table", mesh=g.mesh("table", [(merge(top, legs, stretch), m)]))
    collider(g, "table", (2.0, 0.76, 0.85), (0, 0.38, 0), m)
    g.write(d / "mesh.glb")
    wood(211, **OAK).save(d / "texture.png", optimize=True)


def round_table(d):
    g = Glb()
    m = g.material("wood", roughness=0.55)
    top = cylinder(0.45, 0.76, 0.71, segments=40)
    post = cylinder(0.06, 0.71, 0.06, segments=16)
    feet = merge(box((0.7, 0.06, 0.08), (0, 0.03, 0), uv_scale=1.0), box((0.08, 0.06, 0.7), (0, 0.03, 0), uv_scale=1.0))
    g.node("table", mesh=g.mesh("table", [(merge(top, post, feet), m)]))
    collider(g, "table", (0.9, 0.76, 0.9), (0, 0.38, 0), m)
    g.write(d / "mesh.glb")
    wood(221, **OAK).save(d / "texture.png", optimize=True)


def bench(d):
    g = Glb()
    m = g.material("wood", roughness=0.6)
    seat = box((1.8, 0.05, 0.35), (0, 0.435, 0), uv_scale=1.0)
    legs = merge(*(box((0.05, 0.41, 0.3), (x, 0.205, 0), uv_scale=1.0) for x in (-0.75, 0.75)),
                 box((1.5, 0.05, 0.04), (0, 0.12, 0), uv_scale=1.0))
    g.node("bench", mesh=g.mesh("bench", [(merge(seat, legs), m)]))
    collider(g, "bench", (1.8, 0.46, 0.35), (0, 0.23, 0), m)
    g.write(d / "mesh.glb")
    wood(231, **OAK).save(d / "texture.png", optimize=True)


def stool(d, height=0.46, radius=0.17, seed=241, ring=False):
    g = Glb()
    m = g.material("wood", roughness=0.6)
    seat = cylinder(radius, height, height - 0.045, segments=24)
    legs = []
    for k in range(3):
        a = 2 * np.pi * k / 3
        x, z = 0.72 * radius * np.cos(a), 0.72 * radius * np.sin(a)
        legs.append(moved(cylinder(0.022, height - 0.045, 0.0, segments=8), x, 0, z))
    parts = [seat, *legs]
    if ring:                                                       # a foot ring, a third of the way up
        for k in range(3):
            a0, a1 = 2 * np.pi * k / 3, 2 * np.pi * (k + 1) / 3
            p0 = np.array([np.cos(a0), np.sin(a0)]) * 0.76 * radius
            p1 = np.array([np.cos(a1), np.sin(a1)]) * 0.76 * radius
            mid, length = (p0 + p1) / 2, np.linalg.norm(p1 - p0)
            ang = np.arctan2(p1[1] - p0[1], p1[0] - p0[0])
            b = box((length, 0.025, 0.025), (0, 0, 0), uv_scale=1.0)
            c, s = np.cos(-ang), np.sin(-ang)
            rot = np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])
            parts.append((b[0] @ rot.T + np.array([mid[0], height * 0.35, mid[1]]), b[1] @ rot.T, b[2], b[3]))
    g.node("stool", mesh=g.mesh("stool", [(merge(*parts), m)]))
    collider(g, "stool", (2 * radius, height, 2 * radius), (0, height / 2, 0), m)
    g.write(d / "mesh.glb")
    wood(seed, **OAK).save(d / "texture.png", optimize=True)


def barrel(d):
    """Staves bulging to 0.31 m at the middle, 0.26 m at the ends; three iron hoops a side."""
    g = Glb()
    m = g.material("wood", roughness=0.65)
    hoop_m = g.material("hoop", texture=g.image(iron(252), "hoop"), roughness=0.5, metallic=0.6)
    H, rm, re = 0.9, 0.31, 0.26
    ys = np.linspace(0, H, 9)
    rs = re + (rm - re) * np.sin(np.pi * ys / H)
    staves = merge(*(frustum(rs[k + 1], rs[k], ys[k + 1], ys[k], segments=24, uv_scale=0.5) for k in range(8)),
                   disc(re - 0.01, H - 0.02, up=True, segments=24), disc(re, 0.0, up=False, segments=24))
    hoops = []
    for y in (0.08, 0.22, H - 0.22, H - 0.08):
        r = re + (rm - re) * np.sin(np.pi * y / H) + 0.006
        hoops.append(frustum(r, r, y + 0.02, y - 0.02, segments=24))
    g.node("barrel", mesh=g.mesh("barrel", [(staves, m), (merge(*hoops), hoop_m)]))
    g.node("barrel-colonly", mesh=g.mesh("barrel_col", [(cylinder(rm, H, 0, segments=12), m)]), extras={"shape": "cylinder"})
    g.write(d / "mesh.glb")
    wood(251, base=(0.48, 0.32, 0.17), dark=(0.28, 0.17, 0.08)).save(d / "texture.png", optimize=True)


def wall_shelf(d):
    """Stands against a wall (its back at -z): sides, four boards, bottles and jugs."""
    g = Glb()
    m = g.material("wood", roughness=0.6)
    glass = g.material("glass", color=(0.10, 0.28, 0.14, 1.0), roughness=0.15, metallic=0.1)
    clay = g.material("clay", color=(0.55, 0.36, 0.24, 1.0), roughness=0.8)
    W, D, H = 2.0, 0.32, 1.9
    boards = [box((W, 0.035, D), (0, y, 0), uv_scale=1.0) for y in (0.1, 0.65, 1.2, 1.75)]
    sides = [box((0.04, H, D), (x, H / 2, 0), uv_scale=1.0) for x in (-W / 2 + 0.02, W / 2 - 0.02)]
    back = box((W, H, 0.02), (0, H / 2, -D / 2 + 0.01), uv_scale=1.0)
    r = rng(261)
    bottles, jugs = [], []
    for y in (0.65, 1.2, 1.75):
        x = -W / 2 + 0.12
        while x < W / 2 - 0.12:
            if r.random() < 0.6:
                bottles.append(merge(moved(cylinder(0.035, 0.2, 0.0, segments=10), x, y + 0.018, 0),
                                     moved(cylinder(0.012, 0.3, 0.2, segments=8), x, y + 0.018, 0)))
                x += 0.1 + 0.08 * r.random()
            else:
                jugs.append(merge(moved(frustum(0.05, 0.065, 0.16, 0.0, segments=12), x, y + 0.018, 0.02),
                                  moved(disc(0.05, 0.16, up=True, segments=12), x, y + 0.018, 0.02)))
                x += 0.16 + 0.08 * r.random()
    g.node("shelf", mesh=g.mesh("shelf", [(merge(*boards, *sides, back), m), (merge(*bottles), glass), (merge(*jugs), clay)]))
    collider(g, "shelf", (W, H, D), (0, H / 2, 0), m)
    g.write(d / "mesh.glb")
    wood(262, **DARK_WOOD).save(d / "texture.png", optimize=True)


def stone_fireplace(d):
    """Against a wall (its back at -z): a stone surround with an opening, a wooden mantel, glowing
    embers and a warm light in the hearth."""
    g = Glb()
    stone_m = g.material("stone", roughness=0.9)                        # texture.png: stone
    mantel_m = g.material("mantel", texture=g.image(wood(271, **DARK_WOOD), "mantel"), roughness=0.6)
    soot = g.material("soot", color=(0.05, 0.045, 0.04, 1.0), roughness=1.0)
    ember = g.material("ember", color=(0.9, 0.3, 0.06, 1.0), emissive=(1.0, 0.28, 0.04), emissive_strength=2.5)
    W, H, D, ow, oh = 2.0, 1.6, 0.6, 0.9, 0.8
    surround = merge(box(((W - ow) / 2, H, D), (-(W + ow) / 4, H / 2, 0), uv_scale=1.0),
                     box(((W - ow) / 2, H, D), ((W + ow) / 4, H / 2, 0), uv_scale=1.0),
                     box((ow, H - oh, D), (0, oh + (H - oh) / 2, 0), uv_scale=1.0),
                     box((W + 0.2, 0.12, D + 0.2), (0, 0.06, 0.05), uv_scale=1.0))           # hearth stone
    chimney = box((W - 0.4, ROOM_H - H, D - 0.15), (0, H + (ROOM_H - H) / 2, -0.07), uv_scale=1.0)
    mantel = box((W + 0.25, 0.1, D + 0.15), (0, H + 0.05, 0.05), uv_scale=1.0)
    inside = merge(box((ow, oh, 0.02), (0, oh / 2 + 0.12, -D / 2 + 0.05)),
                   box((ow, 0.02, D - 0.1), (0, oh + 0.11, 0)))
    r = rng(272)
    logs = []
    for k in range(4):
        x = (r.random() - 0.5) * 0.4
        lg = along_x(cylinder(0.05, 0.25, -0.25, segments=10))
        logs.append(moved(lg, x * 0.2, 0.17 + 0.05 * (k % 2), (r.random() - 0.5) * 0.2))
    embers = merge(*(sphere(0.06 + 0.03 * r.random(), ((r.random() - 0.5) * 0.5, 0.14, (r.random() - 0.5) * 0.25),
                            rings=6, segments=10) for _ in range(9)))
    g.node("fireplace", mesh=g.mesh("fireplace", [(merge(surround, chimney), stone_m), (mantel, mantel_m),
                                                   (inside, soot), (merge(*logs), mantel_m)]))
    g.node("embers", mesh=g.mesh("embers", [(embers, ember)]))
    light = g.point_light("hearth_light", (1.0, 0.55, 0.25), intensity_cd=90.0, range_m=9.0)
    g.node("light_hearth", translation=(0, 0.45, 0.25), light=light, extras={"shadows": True, "size": 0.3})
    collider(g, "fireplace", (W + 0.2, ROOM_H, D + 0.2), (0, ROOM_H / 2, 0.05), stone_m)
    g.write(d / "mesh.glb")
    stone(273).save(d / "texture.png", optimize=True)


def chandelier(d):
    """A wooden wheel 0.9 m across on three chains, hanging 0.9 m below its mount, with eight candles."""
    g = Glb()
    m = g.material("wood", roughness=0.6)
    chain_m = g.material("chain", texture=g.image(iron(281), "chain"), roughness=0.5, metallic=0.7)
    wax = g.material("wax", color=(0.93, 0.89, 0.78, 1.0), roughness=0.6)
    flame = g.material("flame", color=(1.0, 0.8, 0.4, 1.0), emissive=(1.0, 0.72, 0.35), emissive_strength=14.0)
    y = -0.9
    wheel = merge(frustum(0.45, 0.45, y + 0.04, y - 0.04, segments=40, uv_scale=0.5),
                  frustum(0.40, 0.40, y + 0.04, y - 0.04, segments=40, uv_scale=0.5),
                  box((0.84, 0.05, 0.05), (0, y, 0), uv_scale=1.0), box((0.05, 0.05, 0.84), (0, y, 0), uv_scale=1.0))
    chains = []
    chains.append(cylinder(0.05, 0.0, -0.04, segments=12))            # the mount on the ceiling
    for k in range(3):
        a = 2 * np.pi * k / 3
        top, bottom = np.array([0, 0, 0]), np.array([0.42 * np.cos(a), y, 0.42 * np.sin(a)])
        chains.append(rod(top + [0, -0.02, 0], bottom, 0.006))
    candles, flames = [], []
    for k in range(8):
        a = 2 * np.pi * (k + 0.5) / 8
        x, z = 0.425 * np.cos(a), 0.425 * np.sin(a)
        candles.append(moved(cylinder(0.018, 0.12, 0.0, segments=8), x, y + 0.04, z))
        flames.append(sphere(0.012, (x, y + 0.18, z), rings=4, segments=6))
    shadowless = {"cast_shadow": False}       # round its own light, its parts would streak the walls with shadows
    g.node("chandelier", mesh=g.mesh("chandelier", [(wheel, m), (merge(*chains), chain_m), (merge(*candles), wax)]), extras=shadowless)
    g.node("flames", mesh=g.mesh("flames", [(merge(*flames), flame)]), extras=shadowless)
    # eight candles, about 13 cd each; warmer and dimmer than a bulb, so a tavern needs several
    light = g.point_light("candle_light", (1.0, 0.70, 0.40), intensity_cd=100.0, range_m=9.0)
    g.node("light_candles", translation=(0, y + 0.25, 0), light=light, extras={"shadows": True, "size": 0.4})
    g.write(d / "mesh.glb")
    wood(282, **DARK_WOOD).save(d / "texture.png", optimize=True)


def mug(d):
    g = Glb()
    m = g.material("wood", roughness=0.6)
    band = g.material("band", texture=g.image(iron(291), "band"), roughness=0.5, metallic=0.6)
    body = merge(frustum(0.045, 0.05, 0.14, 0.0, segments=16, uv_scale=0.2), disc(0.05, 0.0, up=False, segments=16),
                 disc(0.043, 0.12, up=True, segments=16))
    handle = box((0.02, 0.09, 0.02), (0.07, 0.07, 0), uv_scale=0.2)
    bands = merge(frustum(0.047, 0.048, 0.11, 0.1, segments=16), frustum(0.05, 0.05, 0.035, 0.025, segments=16))
    g.node("mug", mesh=g.mesh("mug", [(merge(body, handle), m), (bands, band)]))
    g.write(d / "mesh.glb")
    wood(292, base=(0.58, 0.40, 0.22), dark=(0.36, 0.22, 0.10)).save(d / "texture.png", optimize=True)


def main():
    ROOM.mkdir(parents=True, exist_ok=True)
    write(ROOM / "provenance.yaml", PROVENANCE.replace("generate.py", "tavern.py"))
    tavern_room(ROOM / "mesh.glb")
    bar_counter(static_folder("counters", "bar_counter"))
    tavern_table(static_folder("tables", "tavern_table"))
    round_table(static_folder("tables", "round_table"))
    bench(static_folder("seats", "bench"))
    stool(static_folder("seats", "stool"))
    stool(static_folder("seats", "bar_stool"), height=0.76, radius=0.18, seed=242, ring=True)
    barrel(static_folder("containers", "barrel"))
    wall_shelf(static_folder("shelves", "wall_shelf"))
    stone_fireplace(static_folder("fireplaces", "stone_fireplace"))
    chandelier(static_folder("lamps", "chandelier"))
    mug(static_folder("tableware", "mug"))
    for f in sorted(ROOM.rglob("*")):
        print(f"{f.stat().st_size:>9}  {f.relative_to(PACKS.parent)}")


if __name__ == "__main__":
    main()

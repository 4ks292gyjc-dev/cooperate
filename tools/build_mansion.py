# Builds every room of the mansion in Blender from src/rooms.json and exports public/assets/rooms/<id>.gltf.
# Run inside Blender (Scripting tab or the Blender MCP) with GAME_ROOT set, or from tools/ next to src/.
# Each room gets its own scene "Room_<id>"; other scenes are untouched.
# Geometry is authored in GAME coords (Y-up) and rotated into Blender coords (Z-up) when an object is made.
import bpy, bmesh, json, os, math
from mathutils import Matrix, Vector

ROOT = os.environ.get("GAME_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = json.load(open(os.path.join(ROOT, "src", "rooms.json")))
TEX = os.path.join(ROOT, "public", "assets", "tex")
OUT = os.path.join(ROOT, "public", "assets", "rooms")
TO_BL = Matrix.Rotation(math.pi / 2, 4, "X")  # game (x, y, z) -> blender (x, -z, y)
H = 5.0

# ============================================================== materials
MATS = {}
def mat(name):
    """Named PBR materials. Textured ones read tex/<tex>_{c,n,r}.jpg."""
    if name in MATS: return MATS[name]
    spec = MAT_SPECS[name]
    m = bpy.data.materials.get("M_" + name) or bpy.data.materials.new("M_" + name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs[0], out.inputs[0])
    if "tex" in spec:
        def img(suffix, non_color):
            path = os.path.join(TEX, f"{spec['tex']}_{suffix}.jpg")
            if not os.path.exists(path): return None
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(path, check_existing=True)
            if non_color: node.image.colorspace_settings.name = "Non-Color"
            return node
        c = img("c", False)
        if c:
            if "tint" in spec:
                mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
                mix.inputs[0].default_value = 1.0
                nt.links.new(c.outputs[0], mix.inputs[6]); mix.inputs[7].default_value = (*spec["tint"], 1)
                nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
            else:
                nt.links.new(c.outputs[0], bsdf.inputs["Base Color"])
        n = img("n", True)
        if n:
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs[0].default_value = spec.get("bump", 1.0)
            nt.links.new(n.outputs[0], nm.inputs[1]); nt.links.new(nm.outputs[0], bsdf.inputs["Normal"])
        r = img("r", True)
        if r: nt.links.new(r.outputs[0], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Base Color"].default_value = (*spec.get("c", (0, 0, 0)), 1)
        bsdf.inputs["Roughness"].default_value = spec.get("r", 0.8)
    bsdf.inputs["Metallic"].default_value = spec.get("metal", 0.0)
    if "emit" in spec:
        col, strength = spec["emit"]
        bsdf.inputs["Emission Color"].default_value = (*col, 1)
        bsdf.inputs["Emission Strength"].default_value = strength
    if "alpha" in spec:
        bsdf.inputs["Alpha"].default_value = spec["alpha"]
        m.surface_render_method = "BLENDED"
    if spec.get("sky"):
        # backdrop is pure emission so it reads like a painted sky regardless of room lighting
        c = nt.nodes.new("ShaderNodeTexImage"); c.image = bpy.data.images.load(os.path.join(TEX, "sky_c.jpg"), check_existing=True)
        nt.links.new(c.outputs[0], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.0
        bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    MATS[name] = m
    return m

MAT_SPECS = {
    "floor_wood": {"tex": "wood_floor", "uv": 3.0},
    "paper_violet": {"tex": "paper_violet", "uv": 2.2},
    "paper_green": {"tex": "paper_green", "uv": 2.2},
    "paper_red": {"tex": "paper_red", "uv": 2.2},
    "brick": {"tex": "stone_brick", "uv": 2.5},
    "flagstone": {"tex": "flagstone", "uv": 3.0},
    "lab_tile": {"tex": "lab_tile", "uv": 6.0},
    "lab_wall": {"tex": "lab_wall", "uv": 3.0},
    "rug": {"tex": "rug", "uv": 0},          # 0 = stretch once over the object
    "wood_dark": {"tex": "dark_wood", "uv": 1.5},
    "wood_mid": {"tex": "dark_wood", "uv": 1.5, "tint": (1.6, 1.45, 1.3)},
    "wood_red": {"tex": "dark_wood", "uv": 1.5, "tint": (1.7, 1.0, 0.9)},
    "cap": {"c": (0.05, 0.035, 0.03), "r": 0.9},
    "trim": {"c": (0.14, 0.075, 0.05), "r": 0.55},
    "brass": {"c": (0.72, 0.52, 0.22), "r": 0.3, "metal": 1.0},
    "iron": {"c": (0.10, 0.10, 0.11), "r": 0.5, "metal": 0.9},
    "steel": {"c": (0.42, 0.45, 0.47), "r": 0.35, "metal": 0.9},
    "hazard": {"c": (0.85, 0.62, 0.08), "r": 0.6},
    "black": {"c": (0.02, 0.02, 0.025), "r": 0.7},
    "sheet": {"c": (0.70, 0.70, 0.72), "r": 0.95},
    "velvet": {"c": (0.30, 0.04, 0.06), "r": 0.9},
    "velvet_green": {"c": (0.06, 0.18, 0.12), "r": 0.9},
    "marble": {"c": (0.78, 0.76, 0.72), "r": 0.2},
    "marble_dark": {"c": (0.12, 0.12, 0.13), "r": 0.15},
    "stone": {"c": (0.40, 0.38, 0.37), "r": 0.85},
    "wax": {"c": (0.93, 0.88, 0.76), "r": 0.6},
    "paper": {"c": (0.85, 0.80, 0.68), "r": 0.9},
    "canvas": {"c": (0.10, 0.11, 0.10), "r": 0.8},
    "skin": {"c": (0.62, 0.55, 0.50), "r": 0.8},
    "book_a": {"c": (0.40, 0.08, 0.08), "r": 0.75}, "book_b": {"c": (0.10, 0.22, 0.16), "r": 0.75},
    "book_c": {"c": (0.12, 0.14, 0.30), "r": 0.75}, "book_d": {"c": (0.50, 0.40, 0.25), "r": 0.75},
    "glass": {"c": (0.55, 0.65, 0.75), "r": 0.05, "alpha": 0.25},
    "bottle": {"c": (0.05, 0.16, 0.08), "r": 0.1, "alpha": 0.85},
    "sky": {"sky": True},
    "flame": {"c": (1, 0.6, 0.2), "emit": ((1.0, 0.62, 0.25), 4.0)},
    "ember": {"c": (1, 0.3, 0.05), "emit": ((1.0, 0.35, 0.08), 5.0)},
    "bulb": {"c": (1, 0.8, 0.5), "emit": ((1.0, 0.78, 0.45), 6.0)},
    "goo": {"c": (0.2, 0.9, 0.4), "emit": ((0.25, 1.0, 0.45), 2.5), "alpha": 0.75},
    "screen": {"c": (0.1, 0.5, 0.3), "emit": ((0.25, 0.95, 0.55), 2.0)},
    "spark": {"c": (0.6, 0.8, 1.0), "emit": ((0.55, 0.75, 1.0), 6.0)},
    "rune": {"c": (0.6, 0.2, 0.1), "emit": ((1.0, 0.45, 0.15), 1.2)},
    "plate_glow": {"c": (0.3, 0.9, 0.6), "emit": ((0.3, 1.0, 0.6), 1.5)},
}

def uv_scale(name):
    return MAT_SPECS[name].get("uv", 1.5)

# ============================================================== geometry batching (one object per material)
class Batch:
    """Accumulates geometry (in game coords) per material, then emits one object per material."""
    def __init__(self): self.bms = {}
    def bm(self, m):
        if m not in self.bms: self.bms[m] = bmesh.new()
        return self.bms[m]
    def add(self, m, tmp_bm, smooth=False):
        me = bpy.data.meshes.new("_tmp"); tmp_bm.to_mesh(me); tmp_bm.free()
        for p in me.polygons: p.use_smooth = smooth
        self.bm(m).from_mesh(me); bpy.data.meshes.remove(me)
    def emit(self, scene, prefix, origin=(0, 0, 0), parent=None):
        obs = []
        for m, bm in self.bms.items():
            box_uv(bm, m, origin)
            bmesh.ops.translate(bm, vec=Vector((-origin[0], -origin[1], -origin[2])), verts=bm.verts)
            bmesh.ops.transform(bm, matrix=TO_BL, verts=bm.verts)
            me = bpy.data.meshes.new(f"{prefix}_{m}"); bm.to_mesh(me); bm.free()
            me.materials.append(mat(m))
            ob = bpy.data.objects.new(f"{prefix}_{m}", me)
            scene.collection.objects.link(ob)
            if parent: ob.parent = parent
            obs.append(ob)
        self.bms = {}
        return obs

def box_uv(bm, m, origin):
    """World-scale box projection so textures keep the same size on every object (no stretching)."""
    uv = bm.loops.layers.uv.verify()
    s = uv_scale(m)
    if s == 0:  # stretch once over the bounds (rugs)
        xs = [v.co.x for v in bm.verts]; zs = [v.co.z for v in bm.verts]
        x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
        for f in bm.faces:
            for l in f.loops: l[uv].uv = ((l.vert.co.x - x0) / max(x1 - x0, 1e-6), (l.vert.co.z - z0) / max(z1 - z0, 1e-6))
        return
    for f in bm.faces:
        n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for l in f.loops:
            p = l.vert.co
            if ax == 1: u, v = p.x, -p.z      # floor / top
            elif ax == 2: u, v = p.x, p.y     # faces looking along z (back wall)
            else: u, v = -p.z, p.y            # faces looking along x (side walls)
            l[uv].uv = (u / s, v / s)

def cube_bm(c, s, bevel=0.0, seg=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(s), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=bm.edges[:] + bm.verts[:], offset=min(bevel, min(s) * 0.45), segments=seg, affect="EDGES", profile=0.5)
    bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts)
    bm.normal_update()
    return bm

def B(batch, m, mn=None, mx=None, c=None, s=None, bevel=0.0, seg=2):
    """Add a box (by min/max or center/size, game coords)."""
    if c is None:
        c = [(mn[i] + mx[i]) / 2 for i in range(3)]; s = [mx[i] - mn[i] for i in range(3)]
    batch.add(m, cube_bm(c, s, bevel, seg))

def lathe(batch, m, center, profile, seg=16, smooth=True, scale=(1, 1)):
    """Turned object (candlestick, leg, barrel...): profile = [(radius, height)] from bottom to top."""
    bm = bmesh.new()
    rings = []
    for r, y in profile:
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(bm.verts.new((center[0] + math.cos(a) * r * scale[0], center[1] + y, center[2] + math.sin(a) * r * scale[1])))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            k2 = (k + 1) % seg
            bm.faces.new((rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]))
    for ring in (rings[0], rings[-1]):
        if len({tuple(v.co) for v in ring}) > 2:
            try: bm.faces.new(ring)
            except ValueError: pass
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    batch.add(m, bm, smooth)

def cyl(batch, m, center, r, h, seg=12, axis="y", smooth=True):
    if axis == "y":
        lathe(batch, m, center, [(r, 0), (r, h)], seg, smooth)
        return
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h)
    rot = {"x": Matrix.Rotation(math.pi / 2, 4, "Y"), "z": Matrix()}[axis]
    bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    batch.add(m, bm, smooth)

def sphere(batch, m, center, r, scale=(1, 1, 1), seg=12, rings=8, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=r)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    batch.add(m, bm, smooth)

def sheet_blob(batch, mn, mx, seed=0):
    """Dust sheet thrown over furniture: a soft lumpy box with a draped hem."""
    c = [(mn[i] + mx[i]) / 2 for i in range(3)]; s = [mx[i] - mn[i] for i in range(3)]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=4, use_grid_fill=True)
    for v in bm.verts:
        p = v.co
        p.x *= s[0] * (1.0 + 0.06 * math.sin(p.y * 9 + seed)); p.z *= s[2] * (1.0 + 0.06 * math.cos(p.y * 7 + seed))
        p.y = (p.y + 0.5) * s[1]
        top = p.y / s[1]
        if top > 0.6:  # rounded top
            k = (top - 0.6) / 0.4
            p.x *= 1 - 0.25 * k * k; p.z *= 1 - 0.25 * k * k
        if top < 0.15:  # hem flares out with folds
            p.x *= 1.06 + 0.04 * math.sin(p.z * 20 + seed); p.z *= 1.06 + 0.04 * math.sin(p.x * 20 + seed)
        p.x += c[0]; p.z += c[2]; p.y += mn[1]
    bm.normal_update()
    batch.add("sheet", bm, True)

# ============================================================== objects / empties
def new_scene(name):
    sc = bpy.data.scenes.get(name)
    if sc:
        for o in list(sc.objects): bpy.data.objects.remove(o, do_unlink=True)
    else:
        sc = bpy.data.scenes.new(name)
    return sc

def empty(scene, name, at, parent=None, **props):
    ob = bpy.data.objects.new(name, None)
    scene.collection.objects.link(ob)
    ob.location = (at[0], -at[2], at[1])
    for k, v in props.items(): ob[k] = v
    if parent: ob.parent = parent; ob.location = Vector(ob.location) - Vector(parent.location)
    return ob

def light(scene, kind, at, power, dist, color=None):
    """Light marker read by the game (THREE.PointLight); Blender lights aren't exported."""
    n = len([o for o in scene.objects if o.name.startswith("L_")])
    props = {"kind": kind, "power": power, "dist": dist}
    if color: props["color"] = list(color)
    return empty(scene, f"L_{kind}_{n}", at, **props)

def part(scene, name, pivot, build, parent=None):
    """Dynamic piece (door leaf, lever, lift): geometry relative to a pivot empty the game moves."""
    root = empty(scene, name, pivot)
    b = Batch(); build(b)
    b.emit(scene, name, origin=pivot, parent=root)
    return root

# ============================================================== reusable props (all in game coords)
def candle(b, x, y, z, h=0.22):
    lathe(b, "wax", (x, y, z), [(0.04, 0), (0.042, h * 0.9), (0.03, h)], 10)
    lathe(b, "flame", (x, y + h, z), [(0.0, 0), (0.025, 0.03), (0.018, 0.07), (0.0, 0.11)], 8)

def candlestick(b, x, y, z):
    lathe(b, "brass", (x, y, z), [(0.09, 0), (0.09, 0.02), (0.04, 0.05), (0.025, 0.12), (0.04, 0.16), (0.025, 0.3), (0.05, 0.32), (0.05, 0.34)], 14)
    candle(b, x, y + 0.34, z)

def chandelier(b, scene, at, arms=8, r=0.75):
    x, y, z = at
    cyl(b, "iron", (x, y + 0.3, z), 0.015, H - y - 0.3, 6)
    lathe(b, "brass", (x, y - 0.25, z), [(0.0, 0), (0.08, 0.05), (0.12, 0.2), (0.06, 0.35), (0.09, 0.45), (0.03, 0.6)], 16)
    lathe(b, "brass", (x, y, z), [(r - 0.04, 0), (r, 0.03), (r - 0.04, 0.06)], 32)
    for k in range(arms):
        a = 2 * math.pi * k / arms
        cx, cz = x + math.cos(a) * r, z + math.sin(a) * r
        B(b, "brass", c=((x + cx) / 2, y + 0.03, (z + cz) / 2), s=(abs(cx - x) + 0.03, 0.025, abs(cz - z) + 0.03))
        lathe(b, "brass", (cx, y + 0.03, cz), [(0.06, 0), (0.03, 0.04), (0.04, 0.06)], 10)
        candle(b, cx, y + 0.09, cz, 0.16)
        # hanging crystal drops
        sphere(b, "glass", (x + math.cos(a + 0.4) * r * 0.8, y - 0.12, z + math.sin(a + 0.4) * r * 0.8), 0.035, (1, 1.8, 1), 6, 4)
    light(scene, "warm", (x, y + 0.2, z), 9, 11)

def sconce(b, scene, x, y, z, nx, nz):
    """Wall candle sconce. (nx, nz) = direction the wall faces (into the room)."""
    B(b, "brass", c=(x, y, z), s=(0.04 if nx else 0.18, 0.32, 0.18 if nx else 0.04), bevel=0.01)
    ax, az = x + nx * 0.18, z + nz * 0.18
    B(b, "brass", c=((x + ax) / 2, y - 0.05, (z + az) / 2), s=(abs(ax - x) + 0.03, 0.03, abs(az - z) + 0.03))
    lathe(b, "brass", (ax, y - 0.07, az), [(0.07, 0), (0.03, 0.05), (0.045, 0.07)], 12)
    candle(b, ax, y, az, 0.2)
    light(scene, "warm", (ax + nx * 0.15, y + 0.3, az + nz * 0.15), 4, 6)

def portrait(b, x, y, z, w, h, nx=0, nz=1, style=0):
    """Gilded frame with a dark, faceless portrait (unsettling on purpose)."""
    t = 0.06
    if nz:
        B(b, "brass", c=(x, y, z + nz * t / 2), s=(w + 0.16, h + 0.16, t), bevel=0.03)
        B(b, "canvas", c=(x, y, z + nz * (t + 0.005)), s=(w, h, 0.01))
        sphere(b, "skin", (x, y + h * 0.12, z + nz * (t + 0.01)), w * 0.17, (0.85, 1.15, 0.15), 10, 6)
        B(b, "black", c=(x, y - h * 0.25, z + nz * (t + 0.012)), s=(w * 0.6, h * 0.35, 0.01))
    else:
        B(b, "brass", c=(x + nx * t / 2, y, z), s=(t, h + 0.16, w + 0.16), bevel=0.03)
        B(b, "canvas", c=(x + nx * (t + 0.005), y, z), s=(0.01, h, w))
        sphere(b, "skin", (x + nx * (t + 0.01), y + h * 0.12, z), w * 0.17, (0.15, 1.15, 0.85), 10, 6)
        B(b, "black", c=(x + nx * (t + 0.012), y - h * 0.25, z), s=(0.01, h * 0.35, w * 0.6))

def clock(b, mn, mx):
    x = (mn[0] + mx[0]) / 2; z = (mn[2] + mx[2]) / 2; w = mx[0] - mn[0]; d = mx[2] - mn[2]
    fz = mx[2]
    B(b, "wood_dark", c=(x, 0.12, z), s=(w, 0.24, d), bevel=0.03)
    B(b, "wood_dark", c=(x, 0.95, z), s=(w * 0.78, 1.5, d * 0.8), bevel=0.02)
    B(b, "wood_dark", c=(x, 1.95, z), s=(w, 0.7, d), bevel=0.04)
    B(b, "trim", c=(x, 2.36, z), s=(w * 1.05, 0.1, d * 1.05), bevel=0.02)
    lathe(b, "brass", (x, 2.41, z), [(0.06, 0), (0.03, 0.08), (0.0, 0.14)], 10)
    B(b, "glass", c=(x, 0.95, fz - d * 0.1 + 0.005), s=(w * 0.5, 1.1, 0.01))
    lathe(b, "brass", (x, 0.6, fz - d * 0.2), [(0.0, -0.01), (0.12, 0), (0.12, 0.02), (0.0, 0.03)], 16)  # pendulum disc (flat)
    B(b, "brass", c=(x, 1.0, fz - d * 0.2), s=(0.02, 0.8, 0.02))
    cyl(b, "paper", (x, 1.95, fz + 0.005), 0.24, 0.02, 24, axis="z")
    cyl(b, "brass", (x, 1.95, fz + 0.0), 0.27, 0.015, 24, axis="z")
    B(b, "black", c=(x, 2.02, fz + 0.02), s=(0.02, 0.15, 0.01)); B(b, "black", c=(x + 0.07, 1.95, fz + 0.02), s=(0.16, 0.015, 0.01))

def turned_leg(b, x, z, h, m="wood_dark", r=0.05):
    lathe(b, m, (x, 0, z), [(r * 0.7, 0), (r, 0.04), (r * 0.6, h * 0.25), (r * 1.1, h * 0.5), (r * 0.6, h * 0.75), (r * 0.9, h * 0.95), (r * 0.9, h)], 10)

def table(b, mn, mx, m="wood_dark", top_m=None):
    h = mx[1]
    B(b, top_m or m, c=((mn[0] + mx[0]) / 2, h - 0.04, (mn[2] + mx[2]) / 2), s=(mx[0] - mn[0], 0.08, mx[2] - mn[2]), bevel=0.02)
    B(b, m, c=((mn[0] + mx[0]) / 2, h - 0.14, (mn[2] + mx[2]) / 2), s=(mx[0] - mn[0] - 0.12, 0.12, mx[2] - mn[2] - 0.12), bevel=0.01)
    for x in (mn[0] + 0.08, mx[0] - 0.08):
        for z in (mn[2] + 0.08, mx[2] - 0.08):
            turned_leg(b, x, z, h - 0.08, m)

def book_row(b, x0, x1, y, z, depth, along="x", seed=0):
    """A row of books standing on a shelf between x0..x1 (or z0..z1 when along='z')."""
    import random
    rnd = random.Random(seed)
    p = x0
    mats = ["book_a", "book_b", "book_c", "book_d", "wood_red"]
    while p < x1 - 0.06:
        w = rnd.uniform(0.04, 0.09); h = rnd.uniform(0.22, 0.36)
        if rnd.random() < 0.07: p += rnd.uniform(0.1, 0.25); continue
        lean = rnd.random() < 0.06
        m = rnd.choice(mats)
        if along == "x": B(b, m, c=(p + w / 2, y + h / 2, z), s=(w, h, depth), bevel=0.006, seg=1)
        else: B(b, m, c=(x0 * 0 + z, y + h / 2, p + w / 2), s=(depth, h, w), bevel=0.006, seg=1)
        p += w + 0.004 + (0.03 if lean else 0)

def bookcase(b, mn, mx, facing="z", seed=0):
    """Tall open bookcase. facing='z' opens toward +z; 'x' opens toward +x."""
    x0, y0, z0 = mn; x1, y1, z1 = mx
    B(b, "wood_dark", mn, mx if facing != "z" else (x1, y1, z0 + 0.05))
    if facing == "z":
        B(b, "wood_dark", (x0, y0, z0), (x0 + 0.06, y1, z1)); B(b, "wood_dark", (x1 - 0.06, y0, z0), (x1, y1, z1))
        B(b, "trim", (x0 - 0.03, y1 - 0.08, z0), (x1 + 0.03, y1, z1 + 0.04), bevel=0.02)
        n = max(2, int((y1 - y0) / 0.45))
        for i in range(n):
            yy = y0 + 0.06 + i * (y1 - y0 - 0.1) / n
            B(b, "wood_dark", (x0, yy - 0.03, z0), (x1, yy, z1))
            book_row(b, x0 + 0.08, x1 - 0.08, yy, (z0 + z1) / 2 + 0.03, (z1 - z0) * 0.7, "x", seed + i)

def armor(b, mn, mx):
    """Suit of armour on a plinth, stylised."""
    x = (mn[0] + mx[0]) / 2; z = (mn[2] + mx[2]) / 2
    B(b, "stone", c=(x, 0.1, z), s=(mx[0] - mn[0], 0.2, mx[2] - mn[2]), bevel=0.03)
    for s in (-1, 1):
        lathe(b, "steel", (x + s * 0.12, 0.2, z), [(0.08, 0), (0.07, 0.35), (0.09, 0.42), (0.07, 0.8)], 10)
    lathe(b, "steel", (x, 0.95, z), [(0.2, 0), (0.24, 0.2), (0.26, 0.45), (0.18, 0.62), (0.1, 0.66)], 14)
    for s in (-1, 1):
        sphere(b, "steel", (x + s * 0.3, 1.55, z), 0.11, (1, 0.8, 1), 10, 6)
        lathe(b, "steel", (x + s * 0.32, 0.95, z), [(0.05, 0), (0.06, 0.25), (0.05, 0.55)], 8)
    lathe(b, "steel", (x, 1.62, z), [(0.13, 0), (0.15, 0.12), (0.14, 0.26), (0.0, 0.36)], 14)
    B(b, "black", c=(x, 1.78, z + 0.14), s=(0.16, 0.025, 0.02))
    B(b, "steel", c=(x + 0.36, 1.2, z + 0.05), s=(0.03, 2.0, 0.03))  # halberd
    B(b, "steel", c=(x + 0.36, 2.2, z + 0.1), s=(0.02, 0.25, 0.14), bevel=0.01)

def window(b, scene, wall, cx, y0, y1, w, rx0=None):
    """Tall window: frame, mullions, sill, heavy curtains, and a lit sky backdrop outside.
    wall='back' (z plane at rx0) or 'left' (x plane at rx0)."""
    zw = rx0; t = 0.3
    if wall == "back":
        z = zw  # interior face
        B(b, "trim", c=(cx, y1 + 0.08, z + 0.05), s=(w + 0.3, 0.16, 0.18), bevel=0.02)
        B(b, "trim", c=(cx, y0 - 0.06, z + 0.1), s=(w + 0.4, 0.1, 0.28), bevel=0.02)
        for sx in (-1, 1): B(b, "trim", c=(cx + sx * (w / 2 + 0.05), (y0 + y1) / 2, z + 0.04), s=(0.12, y1 - y0, 0.16), bevel=0.02)
        B(b, "trim", c=(cx, (y0 + y1) / 2, z - t / 2), s=(0.06, y1 - y0, 0.06))
        for k in (0.35, 0.68): B(b, "trim", c=(cx, y0 + (y1 - y0) * k, z - t / 2), s=(w, 0.05, 0.06))
        B(b, "glass", c=(cx, (y0 + y1) / 2, z - t / 2), s=(w, y1 - y0, 0.01))
        for sx in (-1, 1):  # curtains: gathered velvet with folds
            for k in range(4):
                cxx = cx + sx * (w / 2 + 0.12 + k * 0.07)
                B(b, "velvet", c=(cxx, (y0 + y1) / 2 + 0.3, z + 0.14 + (k % 2) * 0.04), s=(0.09, y1 - y0 + 1.0, 0.07), bevel=0.03)
        cyl(b, "brass", (cx, y1 + 0.75, z + 0.2), 0.025, w + 1.4, 8, axis="x")
        B(b, "sky", c=(cx, (y0 + y1) / 2, z - t - 0.35), s=(w + 1.2, (y1 - y0) + 0.7, 0.02))  # kept low so it never shows above the wall
        light(scene, "moon", (cx, (y0 + y1) / 2, z + 0.6), 0, 0)
    else:
        x = zw
        B(b, "trim", c=(x + 0.05, y1 + 0.08, cx), s=(0.18, 0.16, w + 0.3), bevel=0.02)
        B(b, "trim", c=(x + 0.1, y0 - 0.06, cx), s=(0.28, 0.1, w + 0.4), bevel=0.02)
        for sz in (-1, 1): B(b, "trim", c=(x + 0.04, (y0 + y1) / 2, cx + sz * (w / 2 + 0.05)), s=(0.16, y1 - y0, 0.12), bevel=0.02)
        B(b, "trim", c=(x - t / 2, (y0 + y1) / 2, cx), s=(0.06, y1 - y0, 0.06))
        for k in (0.35, 0.68): B(b, "trim", c=(x - t / 2, y0 + (y1 - y0) * k, cx), s=(0.06, 0.05, w))
        B(b, "glass", c=(x - t / 2, (y0 + y1) / 2, cx), s=(0.01, y1 - y0, w))
        for sz in (-1, 1):
            for k in range(4):
                B(b, "velvet", c=(x + 0.14 + (k % 2) * 0.04, (y0 + y1) / 2 + 0.3, cx + sz * (w / 2 + 0.12 + k * 0.07)), s=(0.07, y1 - y0 + 1.0, 0.09), bevel=0.03)
        B(b, "sky", c=(x - t - 0.35, (y0 + y1) / 2, cx), s=(0.02, (y1 - y0) + 0.7, w + 1.2))

def wall_visual(b, box, paper, holes=(), wains=True, cap=True, inner=None, base_m="wood_dark"):
    """Visual wall from a collider box, with rectangular window holes cut out.
    inner: which side faces the room: 'z+' (back wall), 'x+' (left wall), 'x-' (right wall)."""
    c, s = box["c"], box["s"]
    mn = [c[i] - s[i] / 2 for i in range(3)]; mx = [c[i] + s[i] / 2 for i in range(3)]
    along = 0 if inner and inner[0] == "z" else 2
    a0, a1 = mn[along], mx[along]
    # split into vertical strips around holes, each strip with optional hole gap
    cuts = sorted({a0, a1, *[h[0] for h in holes], *[h[1] for h in holes]})
    for i in range(len(cuts) - 1):
        lo, hi = cuts[i], cuts[i + 1]
        if hi - lo < 1e-4: continue
        hole = next((h for h in holes if h[0] <= lo + 1e-4 and h[1] >= hi - 1e-4), None)
        spans = [(mn[1], mx[1])] if not hole else [(mn[1], hole[2]), (hole[3], mx[1])]
        for y0, y1 in spans:
            if y1 - y0 < 1e-4: continue
            a, bb = list(mn), list(mx)
            a[along], bb[along] = lo, hi; a[1], bb[1] = y0, y1
            B(b, paper, a, bb)
    if not inner: return
    # interior dressing: wainscot panelling, chair rail, baseboard, crown, dark cap on top (cutaway look)
    sign = 1 if inner[1] == "+" else -1
    face = (mx if sign > 0 else mn)[2 if inner[0] == "z" else 0]
    def strip(y0, y1, depth, m, bev=0.01, seg_holes=True):
        lo_, hi_ = a0, a1
        parts = [(lo_, hi_)]
        if seg_holes:
            for h in holes:
                if h[2] < y1 and h[3] > y0:
                    parts = [p for q in parts for p in ((q[0], min(q[1], h[0])), (max(q[0], h[1]), q[1])) if p[1] - p[0] > 0.01]
        for p0, p1 in parts:
            if inner[0] == "z":
                B(b, m, (p0, y0, face), (p1, y1, face + sign * depth), bevel=bev)
            else:
                B(b, m, (face, y0, p0) if sign > 0 else (face - depth, y0, p0), (face + depth, y1, p1) if sign > 0 else (face, y1, p1), bevel=bev)
    if wains:
        strip(0, 1.25, 0.04, base_m, 0.0)
        # raised panels
        n = max(1, int((a1 - a0) / 1.1))
        for k in range(n):
            p0 = a0 + (a1 - a0) * k / n + 0.12; p1 = a0 + (a1 - a0) * (k + 1) / n - 0.12
            if any(h[0] - 0.1 < p1 and h[1] + 0.1 > p0 and h[2] < 1.2 for h in holes): continue
            if inner[0] == "z": B(b, base_m, (p0, 0.3, face), (p1, 1.05, face + sign * 0.07), bevel=0.02)
            else: B(b, base_m, (face, 0.3, p0) if sign > 0 else (face - 0.07, 0.3, p0), (face + 0.07, 1.05, p1) if sign > 0 else (face, 1.05, p1), bevel=0.02)
        strip(1.22, 1.32, 0.08, "trim", 0.015)
    strip(0, 0.16, 0.07, "trim", 0.01)
    strip(H - 0.22, H - 0.02, 0.12, "trim", 0.03)
    strip(H - 0.32, H - 0.24, 0.06, "trim", 0.01)
    if cap:
        B(b, "cap", (mn[0], H - 0.01, mn[2]), (mx[0], H + 0.04, mx[2]))

def door_frame(b, gap_a, gap_b, y0, y1, plane, axis, inner_sign):
    """Moulded casing around a doorway on the room side."""
    w = 0.16; d = 0.08
    if axis == "z":  # back wall
        z = plane
        for x in (gap_a - w / 2, gap_b + w / 2): B(b, "trim", c=(x, (y0 + y1) / 2 + 0.05, z + inner_sign * d / 2), s=(w, y1 - y0 + 0.1, d), bevel=0.02)
        B(b, "trim", c=((gap_a + gap_b) / 2, y1 + 0.12, z + inner_sign * d / 2), s=(gap_b - gap_a + 2 * w + 0.1, 0.24, d + 0.04), bevel=0.03)
        lathe(b, "trim", ((gap_a + gap_b) / 2, y1 + 0.24, z + inner_sign * 0.05), [(0.18, 0), (0.1, 0.12), (0.0, 0.3)], 4)
    else:
        x = plane
        for z in (gap_a - w / 2, gap_b + w / 2): B(b, "trim", c=(x + inner_sign * d / 2, (y0 + y1) / 2 + 0.05, z), s=(d, y1 - y0 + 0.1, w), bevel=0.02)
        B(b, "trim", c=(x + inner_sign * d / 2, y1 + 0.12, (gap_a + gap_b) / 2), s=(d + 0.04, 0.24, gap_b - gap_a + 2 * w + 0.1), bevel=0.03)

def passage_visual(b, room, floor_m, paper):
    """The short corridor behind the exit doorway: dark, with a warm light pulling you onward."""
    for s in room["solids"]:
        if not s["id"].startswith("Passage"): continue
        c, sz = s["c"], s["s"]
        mn = [c[i] - sz[i] / 2 for i in range(3)]; mx = [c[i] + sz[i] / 2 for i in range(3)]
        B(b, floor_m if s["id"] == "Passage_Floor" else paper, mn, mx)
        if s["id"] != "Passage_Floor": B(b, "cap", (mn[0], H - 0.01, mn[2]), (mx[0], H + 0.04, mx[2]))

def bx(room, sid):
    s = next(x for x in room["solids"] + room["plates"] + room["levers"] + room["doors"] + room["lifts"] if x["id"] == sid)
    c, sz = s["c"], s["s"]
    return [c[i] - sz[i] / 2 for i in range(3)], [c[i] + sz[i] / 2 for i in range(3)]

# ============================================================== doors / mechanisms
def build_door(scene, room, d):
    mn, mx = bx(room, d["id"])
    style = d["style"]; did = d["id"]
    along_x = (mx[0] - mn[0]) > (mx[2] - mn[2])
    if style == "double":
        if not d["by"]:
            return  # always-open doorway: just the frame (built with walls)
        w = (mx[0] - mn[0]) if along_x else (mx[2] - mn[2])
        y0, y1 = mn[1], mx[1]
        for side in (-1, 1):
            if along_x:
                hx = mn[0] if side < 0 else mx[0]; hz = (mn[2] + mx[2]) / 2
                pivot = (hx, y0, hz)
                def leaf(b, hx=hx, side=side):
                    x0 = hx if side < 0 else hx - w / 2; x1 = x0 + w / 2
                    B(b, "wood_red", (x0 + 0.01, y0, mn[2] + 0.05), (x1 - 0.01, y1 - 0.02, mx[2] - 0.05), bevel=0.02)
                    for k, (py0, py1) in enumerate(((0.25, 1.35), (1.55, y1 - 0.3))):
                        B(b, "wood_red", (x0 + 0.12, py0, mx[2] - 0.06), (x1 - 0.12, py1, mx[2] - 0.0), bevel=0.03)
                    hxk = x1 - 0.12 if side < 0 else x0 + 0.12
                    sphere(b, "brass", (hxk, 1.1, mx[2] + 0.04), 0.05, (1, 1, 1), 10, 6)
                    B(b, "brass", c=(hxk, 1.1, mx[2] + 0.01), s=(0.08, 0.22, 0.02), bevel=0.01)
            else:
                hz = mn[2] if side < 0 else mx[2]; hx = (mn[0] + mx[0]) / 2
                pivot = (hx, y0, hz)
                def leaf(b, hz=hz, side=side):
                    z0 = hz if side < 0 else hz - w / 2; z1 = z0 + w / 2
                    B(b, "wood_red", (mn[0] + 0.05, y0, z0 + 0.01), (mx[0] - 0.05, y1 - 0.02, z1 - 0.01), bevel=0.02)
                    for py0, py1 in ((0.25, 1.35), (1.55, y1 - 0.3)):
                        B(b, "wood_red", (mn[0], py0, z0 + 0.12), (mn[0] + 0.06, py1, z1 - 0.12), bevel=0.03)
                    hzk = z1 - 0.12 if side < 0 else z0 + 0.12
                    sphere(b, "brass", (mn[0] - 0.04, 1.1, hzk), 0.05, (1, 1, 1), 10, 6)
            part(scene, f"{did}__hinge{'L' if side < 0 else 'R'}", pivot, leaf)
    elif style in ("portcullis", "bars"):
        def grid(b):
            span = (mn[2], mx[2]) if not along_x else (mn[0], mx[0])
            n = int((span[1] - span[0]) / (0.28 if style == "portcullis" else 0.16))
            for k in range(n + 1):
                p = span[0] + (span[1] - span[0]) * k / n
                c = ((mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, p) if not along_x else (p, (mn[1] + mx[1]) / 2, (mn[2] + mx[2]) / 2)
                cyl(b, "iron", (c[0], mn[1] + 0.12, c[2]), 0.03 if style == "bars" else 0.04, mx[1] - mn[1] - 0.12, 6)
                lathe(b, "iron", (c[0], mn[1], c[2]), [(0.0, 0), (0.045, 0.12)], 6)  # spikes
            for yy in ((0.5, 1.6, 2.7) if style == "portcullis" else (0.4, 2.6)):
                c = ((mn[0] + mx[0]) / 2, mn[1] + yy, (mn[2] + mx[2]) / 2)
                s = (0.07, 0.08, mx[2] - mn[2]) if not along_x else (mx[0] - mn[0], 0.08, 0.07)
                B(b, "iron", c=c, s=s, bevel=0.01)
        part(scene, f"{did}__lift", (mn[0], mn[1], mn[2]), grid)
        # stone/iron housing above for portcullis
        if style == "portcullis":
            sb = Batch()
            B(sb, "stone", (mn[0] - 0.15, mx[1], mn[2]), (mx[0] + 0.15, mx[1] + 0.35, mx[2]), bevel=0.03)
            B(sb, "stone", (mn[0] - 0.2, 0, mn[2]), (mx[0] + 0.2, mx[1], mn[2] + 0.18), bevel=0.03)  # back post only: a front post would hide the room
            sb.emit(scene, f"{did}_Housing")
    elif style == "shelf":
        hx, hz = d["hinge"]
        def shelf(b):
            B(b, "wood_dark", mn, mx, bevel=0.03)
            B(b, "trim", (mn[0] - 0.04, mx[1] - 0.12, mn[2]), (mx[0] + 0.04, mx[1], mx[2]), bevel=0.02)
            for i in range(4):
                yy = mn[1] + 0.25 + i * 0.58
                B(b, "wood_dark", (mx[0], yy - 0.03, mn[2] + 0.05), (mx[0] + 0.28, yy, mx[2] - 0.05))
                book_row(b, mn[2] + 0.1, mx[2] - 0.1, yy, mx[0] + 0.14, 0.22, along="z", seed=40 + i)
            for zz in (mn[2] + 0.02, mx[2] - 0.02): B(b, "wood_dark", (mx[0], mn[1], zz - 0.03), (mx[0] + 0.3, mx[1], zz + 0.03))
        part(scene, f"{did}__swing", (hx, mn[1], hz), shelf)
    elif style == "steel":
        def slab(b):
            B(b, "steel", (mn[0] + 0.02, mn[1], mn[2] + 0.05), (mx[0] - 0.02, mx[1], mx[2] - 0.02), bevel=0.05)
            ez = mx[2] + 0.02
            for k in range(7):  # hazard stripes along the bottom
                x0 = mn[0] + k * (mx[0] - mn[0]) / 7
                B(b, "hazard" if k % 2 == 0 else "black", (x0, mn[1] + 0.1, ez - 0.02), (x0 + (mx[0] - mn[0]) / 7, mn[1] + 0.45, ez), bevel=0.0)
            cyl(b, "steel", ((mn[0] + mx[0]) / 2, 1.7, ez + 0.06), 0.32, 0.06, 24, axis="z")
            lathe(b, "iron", ((mn[0] + mx[0]) / 2, 1.7, ez + 0.1), [(0.06, 0), (0.06, 0.02)], 12)
            for k in range(6):
                a = k * math.pi / 3
                B(b, "iron", c=((mn[0] + mx[0]) / 2 + math.cos(a) * 0.16, 1.7 + math.sin(a) * 0.16, ez + 0.1), s=(0.04, 0.04, 0.04))
            for x in (mn[0] + 0.12, mx[0] - 0.12):
                for y in (0.6, 1.4, 2.2, 3.0):
                    sphere(b, "iron", (x, y, ez + 0.01), 0.03, (1, 1, 0.6), 6, 4)
            B(b, "rune", c=((mn[0] + mx[0]) / 2, 2.7, ez + 0.01), s=(0.5, 0.08, 0.01))
        part(scene, f"{did}__slide", (mn[0], mn[1], mn[2]), slab)

def build_plate(scene, room, p, style):
    mn, mx = bx(room, p["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    w = mx[0] - mn[0]; y = mn[1]
    def plate(b):
        if style == "marble":
            B(b, "brass", (mn[0], y, mn[2]), (mx[0], y + 0.035, mx[2]), bevel=0.012)
            B(b, "marble", (mn[0] + 0.06, y + 0.01, mn[2] + 0.06), (mx[0] - 0.06, y + 0.045, mx[2] - 0.06), bevel=0.01)
            B(b, "rune", c=(cx, y + 0.047, cz), s=(w * 0.35, 0.004, w * 0.35))
        elif style == "iron":
            B(b, "iron", (mn[0], y, mn[2]), (mx[0], y + 0.04, mx[2]), bevel=0.01)
            for k in range(6): B(b, "black", c=(mn[0] + 0.15 + k * (w - 0.3) / 5, y + 0.041, cz), s=(0.05, 0.004, w - 0.3))
        elif style == "board":
            for k in range(3):
                z0 = mn[2] + k * (mx[2] - mn[2]) / 3
                B(b, "wood_mid", (mn[0], y, z0 + 0.01), (mx[0], y + 0.035, z0 + (mx[2] - mn[2]) / 3 - 0.01), bevel=0.008)
            for xx in (mn[0] + 0.08, mx[0] - 0.08):
                for zz in (mn[2] + 0.08, mx[2] - 0.08): cyl(b, "brass", (xx, y + 0.035, zz), 0.02, 0.006, 6)
        elif style == "slab":
            B(b, "stone", (mn[0], y, mn[2]), (mx[0], y + 0.05, mx[2]), bevel=0.02)
            B(b, "rune", c=(cx, y + 0.052, cz), s=(w * 0.6, 0.003, 0.05)); B(b, "rune", c=(cx, y + 0.052, cz), s=(0.05, 0.003, w * 0.6))
        elif style == "lab":
            cyl(b, "steel", (cx, y, cz), w * 0.5, 0.04, 28)
            lathe(b, "plate_glow", (cx, y + 0.04, cz), [(w * 0.42, 0), (w * 0.46, 0), (w * 0.46, 0.006), (w * 0.42, 0.006)], 28)
    part(scene, p["id"], (cx, y, cz), plate)

def build_lever(scene, room, l):
    mn, mx = bx(room, l["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    wx = mx[0]  # mounted on the right wall
    sb = Batch()
    B(sb, "iron", (wx - 0.06, 0.9, cz - 0.25), (wx, 1.7, cz + 0.25), bevel=0.02)
    B(sb, "hazard", (wx - 0.065, 1.6, cz - 0.2), (wx - 0.06, 1.66, cz + 0.2))
    cyl(sb, "iron", (wx - 0.12, 1.3, cz), 0.06, 0.3, 10, axis="z")
    sb.emit(scene, f"{l['id']}_Base")
    def handle(b):
        B(b, "iron", c=(wx - 0.12, 1.3 + 0.28, cz), s=(0.05, 0.56, 0.05))
        sphere(b, "velvet", (wx - 0.12, 1.3 + 0.6, cz), 0.08, (1, 1, 1), 10, 6)
    part(scene, f"{l['id']}__pivot", (wx - 0.12, 1.3, cz), handle)
    light(scene, "warm", (wx - 0.4, 2.1, cz), 1.5, 3, (1.0, 0.5, 0.2))

def build_lift(scene, room, lf):
    mn, mx = bx(room, lf["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    def platform(b):
        for k in range(5):
            x0 = mn[0] + k * (mx[0] - mn[0]) / 5
            B(b, "wood_mid", (x0 + 0.01, mn[1] + 0.12, mn[2]), (x0 + (mx[0] - mn[0]) / 5 - 0.01, mx[1], mx[2]), bevel=0.01)
        B(b, "iron", (mn[0], mn[1], mn[2]), (mx[0], mn[1] + 0.14, mx[2]), bevel=0.01)
        for xx in (mn[0] + 0.05, mx[0] - 0.05):
            for zz in (mn[2] + 0.05, mx[2] - 0.05):
                cyl(b, "iron", (xx, mx[1], zz), 0.02, 2.2, 6)  # chains up to the crossbar
        B(b, "iron", (mn[0], mx[1] + 2.15, cz - 0.04), (mx[0], mx[1] + 2.25, cz + 0.04))
    part(scene, f"{lf['id']}__lift", (cx, mx[1], cz), platform)
    # fixed rails up the shaft
    sb = Batch()
    for xx in (mn[0] - 0.08, mx[0] + 0.08):
        B(sb, "iron", (xx - 0.05, 0, mn[2] - 0.05), (xx + 0.05, H, mn[2] + 0.1))
        B(sb, "iron", (xx - 0.05, 0, mx[2] - 0.1), (xx + 0.05, H, mx[2] + 0.05))
    cyl(sb, "iron", (cx, H - 0.2, cz), 0.18, 0.2, 16, axis="x")
    sb.emit(scene, f"{lf['id']}_Rails")

# ============================================================== rooms
PLATE_STYLE = {"foyer": "marble", "corridor": "iron", "library": "board", "basement": "slab", "lab": "lab"}
ROOM_MATS = {  # floor, wall, wainscot
    "foyer": ("floor_wood", "paper_violet", "wood_dark"),
    "corridor": ("floor_wood", "paper_red", "wood_dark"),
    "library": ("floor_wood", "paper_green", "wood_dark"),
    "basement": ("flagstone", "brick", None),
    "lab": ("lab_tile", "lab_wall", None),
}

def build_shell(b, scene, room):
    floor_m, paper, wains = ROOM_MATS[room["id"]]
    win_holes = {"Wall_back": [], "Wall_Left": []}
    for wspec in ROOM_WINDOWS.get(room["id"], []):
        wall, cx, w, y0, y1 = wspec
        key = "Wall_back" if wall == "back" else "Wall_Left"
        win_holes[key].append((cx - w / 2, cx + w / 2, y0, y1))
    for s in room["solids"]:
        sid = s["id"]
        if s.get("invisible"): continue
        if sid == "Floor":
            c, sz = s["c"], s["s"]
            B(b, floor_m, [c[i] - sz[i] / 2 for i in range(3)], [c[i] + sz[i] / 2 for i in range(3)])
            continue
        if sid.startswith("Wall_"):
            inner = "z+" if sid.startswith("Wall_back") else "x+" if sid.startswith("Wall_Left") else "x-"
            holes = win_holes.get(sid, []) if sid in ("Wall_back", "Wall_Left", "Wall_back_A", "Wall_back_B") else []
            if sid.startswith("Wall_back_"):  # walls split by the exit gap still get windows that fall inside them
                c, sz = s["c"], s["s"]
                holes = [h for h in win_holes["Wall_back"] if h[0] >= c[0] - sz[0] / 2 and h[1] <= c[0] + sz[0] / 2]
            dress = not (sid.endswith("_Top") or sid.endswith("_Below"))
            wall_visual(b, s, paper, holes, wains=bool(wains) and dress, cap=True, inner=inner if dress else None, base_m=wains or "trim")
    passage_visual(b, room, floor_m, paper)
    for wspec in ROOM_WINDOWS.get(room["id"], []):
        wall, cx, w, y0, y1 = wspec
        if wall == "back":
            z = -room["size"][1] / 2
            window(b, scene, "back", cx, y0, y1, w, z)
        else:
            x = -room["size"][0] / 2
            window(b, scene, "left", cx, y0, y1, w, x)
    # exit doorway casing
    ex = next(d for d in room["doors"] if d["id"] == "Door_Exit")
    mn, mx = bx(room, "Door_Exit")
    if (mx[0] - mn[0]) > (mx[2] - mn[2]): door_frame(b, mn[0], mx[0], mn[1], mx[1], mx[2], "z", 1)
    else: door_frame(b, mn[2], mx[2], mn[1], mx[1], mn[0], "x", -1)
    # warm light at the end of the passage, pulling players onward
    e = room["exit"]["c"]
    light(scene, "warm", (e[0], e[1] + 1.4, e[2]), 6, 5, (1.0, 0.75, 0.45))

ROOM_WINDOWS = {
    "foyer": [("back", -4.2, 1.4, 1.4, 3.9), ("back", 4.2, 1.4, 1.4, 3.9)],
    "corridor": [("back", -7.0, 1.2, 1.5, 3.8), ("back", -2.6, 1.2, 1.5, 3.8), ("back", 2.4, 1.2, 1.5, 3.8), ("back", 6.2, 1.2, 1.5, 3.8)],
    "library": [("back", -3.5, 1.3, 1.6, 4.0), ("back", -0.4, 1.0, 2.0, 3.8)],
    "basement": [("back", -5.0, 0.9, 3.6, 4.4), ("back", 2.0, 0.9, 3.6, 4.4)],
    "lab": [],
}

def deco_foyer(b, scene, room):
    clock(b, *bx(room, "Clock"))
    mn, mx = bx(room, "Console")
    table(b, mn, mx, "wood_dark", "marble_dark")
    lathe(b, "marble", (3.7, 0.9, -4.7), [(0.08, 0), (0.15, 0.1), (0.17, 0.25), (0.08, 0.42), (0.11, 0.5)], 18)
    for k in range(5): B(b, "black", c=(3.7 + (k - 2) * 0.04, 1.55, -4.7 + (k % 2) * 0.03), s=(0.012, 0.6 + k * 0.05, 0.012))  # dead stems
    candlestick(b, 4.8, 0.9, -4.65)
    # mirror above the console (dark glass in a gilded frame)
    B(b, "brass", c=(4.2, 2.3, -4.96), s=(1.4, 1.6, 0.06), bevel=0.04); B(b, "marble_dark", c=(4.2, 2.3, -4.92), s=(1.15, 1.35, 0.02))
    sheet_blob(b, *bx(room, "Covered_Sofa"), seed=1)
    sheet_blob(b, (5.6, 0, 3.2), (6.6, 1.4, 4.4), seed=3)
    chandelier(b, scene, (0, 4.2, 0.5))
    B(b, "rug", c=(0, 0.012, 0.6), s=(6, 0.02, 4))
    portrait(b, -1.9 - 0.9, 3.1, -5.0 + 0.0, 0.8, 1.0) if False else None
    portrait(b, -6.85, 2.9, -1.8, 0.9, 1.2, nx=1, nz=0)
    portrait(b, -6.85, 2.9, 3.2, 0.7, 0.9, nx=1, nz=0)
    portrait(b, 6.85, 2.9, 0.0, 1.1, 1.4, nx=-1, nz=0)
    sconce(b, scene, -6.98, 2.4, 0.6, 1, 0); sconce(b, scene, 6.98, 2.4, -2.8, -1, 0); sconce(b, scene, 6.98, 2.4, 2.8, -1, 0)
    # umbrella stand + coat rack near the entrance side
    lathe(b, "brass", (6.3, 0, -1.4), [(0.14, 0), (0.15, 0.5), (0.13, 0.55)], 14)
    for k in range(3): cyl(b, "black", (6.28 + k * 0.03, 0.3, -1.42 + k * 0.02), 0.015, 0.75, 6)
    lathe(b, "wood_dark", (6.3, 0, 1.4), [(0.22, 0), (0.05, 0.06), (0.03, 0.1), (0.03, 1.8), (0.06, 1.85)], 10)
    for k in range(4):
        a = k * math.pi / 2
        B(b, "wood_dark", c=(6.3 + math.cos(a) * 0.12, 1.75, 1.4 + math.sin(a) * 0.12), s=(0.04 + abs(math.cos(a)) * 0.2, 0.03, 0.04 + abs(math.sin(a)) * 0.2))
    B(b, "velvet_green", c=(6.42, 1.35, 1.4), s=(0.08, 0.7, 0.4), bevel=0.04)  # a coat left behind
    light(scene, "fill", (0, 3.5, 3), 3, 14, (0.5, 0.55, 0.9))

def deco_corridor(b, scene, room):
    mn, mx = bx(room, "Bench")
    B(b, "velvet", (mn[0], 0.38, mn[2]), (mx[0], 0.52, mx[2]), bevel=0.05)
    B(b, "wood_dark", (mn[0], 0.3, mn[2]), (mx[0], 0.4, mx[2]), bevel=0.02)
    for x in (mn[0] + 0.1, mx[0] - 0.1):
        for z in (mn[2] + 0.08, mx[2] - 0.08): turned_leg(b, x, z, 0.32)
    armor(b, *bx(room, "Armor_A")); armor(b, *bx(room, "Armor_B"))
    mn, mx = bx(room, "Side_Table")
    table(b, mn, mx); candlestick(b, (mn[0] + mx[0]) / 2, 0.9, (mn[2] + mx[2]) / 2)
    B(b, "rug", c=(0, 0.012, 0.0), s=(19, 0.02, 1.6))
    for x in (-9.0, -4.8, -0.0, 4.2, 8.8):
        if abs(x) > 0.5: sconce(b, scene, x, 2.5, -2.48, 0, 1)
    portrait(b, -4.8, 3.0, -2.5, 0.8, 1.0); portrait(b, 4.2, 3.0, -2.5, 0.8, 1.0); portrait(b, 8.8 - 0.01, 3.0, -2.5, 0.6, 0.8)
    portrait(b, -9.85, 2.8, 0, 1.0, 1.3, nx=1, nz=0)
    sheet_blob(b, (8.0, 0, 1.4), (9.3, 1.1, 2.4), seed=5)
    light(scene, "fill", (0, 3.5, 2), 3, 22, (0.5, 0.55, 0.9))

def deco_library(b, scene, room):
    mn, mx = bx(room, "Balcony")
    B(b, "wood_dark", mn, mx, bevel=0.03)
    B(b, "trim", (mn[0], mn[1] - 0.12, mx[2] - 0.1), (mx[0], mn[1] + 0.05, mx[2] + 0.04), bevel=0.02)
    for x in range(int((mx[0] - mn[0]) / 0.8)): B(b, "trim", c=(mn[0] + 0.4 + x * 0.8, mn[1] - 0.06, (mn[2] + mx[2]) / 2), s=(0.12, 0.12, mx[2] - mn[2]))
    mn, mx = bx(room, "Balcony_Rail")
    B(b, "trim", (mn[0], mx[1] - 0.06, mn[2] - 0.03), (mx[0], mx[1] + 0.02, mx[2] + 0.03), bevel=0.02)
    for k in range(10):
        x = mn[0] + 0.1 + k * (mx[0] - mn[0] - 0.2) / 9
        lathe(b, "trim", (x, mn[1], (mn[2] + mx[2]) / 2), [(0.04, 0), (0.025, 0.08), (0.05, 0.25), (0.025, 0.42), (0.035, 0.46)], 8)
    for pid in ("Pillar_L", "Pillar_R"):
        mn, mx = bx(room, pid); c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2)
        lathe(b, "wood_dark", c, [(0.2, 0), (0.2, 0.15), (0.14, 0.22), (0.12, 1.6), (0.17, 1.75), (0.2, 1.9)], 14)
    bookcase(b, *bx(room, "Shelves_Under"), seed=3)
    bookcase(b, (-6.9, 0, -4.95), (-3.95 - 0.8, 4.4, -4.55), seed=7)
    bookcase(b, (2.2, 2.2, -4.95), (4.2, 4.6, -4.55), seed=9)
    clock(b, *bx(room, "Clock"))
    mn, mx = bx(room, "Fireplace")
    B(b, "marble_dark", mn, (mx[0], 1.3, mx[2]), bevel=0.04)
    B(b, "marble_dark", (mn[0], 1.3, mn[2] - 0.1), (mx[0] + 0.1, 1.42, mx[2] + 0.1), bevel=0.03)
    B(b, "black", (mx[0] - 0.02, 0.1, mn[2] + 0.5), (mx[0] + 0.005, 1.0, mx[2] - 0.5))
    for k in range(3): cyl(b, "wood_mid", (mx[0] - 0.25, 0.18 + k * 0.06, (mn[2] + mx[2]) / 2 + (k - 1) * 0.15), 0.07, 0.8, 8, axis="z")
    B(b, "ember", (mx[0] - 0.45, 0.1, mn[2] + 0.65), (mx[0] - 0.08, 0.16, mx[2] - 0.65), bevel=0.02)
    B(b, "stone", (mn[0], 1.42, mn[2] + 0.3), (mx[0] - 0.2, H, mx[2] - 0.3))
    candlestick(b, mx[0] - 0.05, 1.42, mn[2] + 0.2); candlestick(b, mx[0] - 0.05, 1.42, mx[2] - 0.2)
    portrait(b, mn[0] + 0.25, 2.7, (mn[2] + mx[2]) / 2, 0.9, 1.1, nx=1, nz=0)
    light(scene, "fire", (mx[0] + 0.3, 0.5, (mn[2] + mx[2]) / 2), 10, 8)
    mn, mx = bx(room, "Reading_Table")
    table(b, mn, mx, "wood_dark")
    for k in range(4): B(b, ["book_a", "book_c", "book_b", "book_d"][k], c=(-1.6 + k * 0.05, 0.84 + k * 0.05, 3.1), s=(0.3, 0.05, 0.4), bevel=0.01)
    B(b, "paper", c=(-2.1, 0.81, 3.0), s=(0.3, 0.01, 0.42)); candlestick(b, -0.8, 0.8, 3.4)
    mn, mx = bx(room, "Armchair")
    B(b, "velvet_green", (mn[0], 0.2, mn[2]), (mx[0], 0.55, mx[2]), bevel=0.08)
    B(b, "velvet_green", (mn[0], 0.2, mn[2]), (mn[0] + 0.25, 1.0, mx[2]), bevel=0.1)
    for z in (mn[2], mx[2] - 0.2): B(b, "velvet_green", (mn[0], 0.2, z), (mx[0], 0.75, z + 0.2), bevel=0.08)
    mn, mx = bx(room, "Globe")
    c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2)
    lathe(b, "wood_dark", c, [(0.3, 0), (0.05, 0.08), (0.04, 0.6), (0.1, 0.65)], 12)
    sphere(b, "book_b", (c[0], 0.95, c[2]), 0.28, (1, 1, 1), 18, 12)
    lathe(b, "brass", (c[0], 0.95, c[2]), [(0.31, -0.02), (0.31, 0.02)], 24)
    B(b, "rug", c=(-1.8, 0.012, 1.4), s=(5, 0.02, 3.2))
    chandelier(b, scene, (-1.5, 4.3, 0.6), 6, 0.6)
    candlestick(b, 6.4, 2.2, -2.3); light(scene, "warm", (6.0, 3.0, -3.6), 3, 4)
    light(scene, "fill", (0, 3.5, 3), 2.5, 14, (0.5, 0.55, 0.9))

def deco_basement(b, scene, room):
    w, d = room["size"]
    for k in range(7):  # beam stubs along the back wall only: full-depth beams hid the room from the camera
        x = -w / 2 + 1 + k * (w - 2) / 6
        B(b, "wood_mid", (x - 0.15, H - 0.45, -d / 2), (x + 0.15, H - 0.05, -d / 2 + 0.9), bevel=0.03)
    mn, mx = bx(room, "Alcove_Side"); B(b, "brick", mn, mx)
    for sid in ("Alcove_FrontA", "Alcove_FrontB", "Alcove_Top"): B(b, "brick", *bx(room, sid))
    B(b, "rune", (-5.4, 3.02, -1.47), (-4.1, 3.08, -1.43))
    mn, mx = bx(room, "Barrels")
    for k, (x, z) in enumerate(((-6.5, 2.6), (-5.85, 2.7), (-6.45, 3.4), (-5.8, 3.5), (-6.5, 4.1))):
        lathe(b, "wood_mid", (x, 0, z), [(0.28, 0), (0.33, 0.3), (0.35, 0.55), (0.33, 0.8), (0.28, 1.1)], 16)
        for yy in (0.15, 0.95): lathe(b, "iron", (x, yy, z), [(0.31, 0), (0.31, 0.05)], 16)
    lathe(b, "wood_mid", (-6.15, 1.1, 3.0), [(0.0, 0), (0.28, 0.0), (0.33, 0.3), (0.35, 0.55), (0.33, 0.8), (0.28, 1.1), (0.0, 1.1)], 16) if False else None
    mn, mx = bx(room, "Wine_Rack")
    B(b, "wood_mid", mn, (mx[0], mx[1], mn[2] + 0.05))
    for k in range(7): B(b, "wood_mid", (mn[0] + k * (mx[0] - mn[0]) / 6 - 0.03, 0, mn[2]), (mn[0] + k * (mx[0] - mn[0]) / 6 + 0.03, mx[1], mx[2]))
    for r in range(6):
        for k in range(12):
            if (r * 7 + k * 3) % 5 == 0: continue
            cyl(b, "bottle", (mn[0] + 0.15 + k * 0.28, 0.25 + r * 0.36, (mn[2] + mx[2]) / 2), 0.045, 0.5, 8, axis="z")
    mn, mx = bx(room, "Crates")
    B(b, "wood_mid", mn, (mn[0] + 0.7, 0.7, mn[2] + 0.7), bevel=0.03); B(b, "wood_mid", (mn[0] + 0.7, 0, mn[2] + 0.2), (mx[0], 0.65, mx[2]), bevel=0.03)
    B(b, "wood_mid", (mn[0] + 0.1, 0.7, mn[2] + 0.1), (mn[0] + 0.7, 1.35, mn[2] + 0.7), bevel=0.03)
    sheet_blob(b, (mn[0] + 0.7, 0.65, mn[2] + 0.3), (mx[0], 1.4, mx[2] - 0.2), seed=8)
    # bare bulb on a wire + puddles + cobwebs
    for x, z in ((-1.5, 0.5), (3.5, -1.5)):
        cyl(b, "black", (x, 3.9, z), 0.01, 1.1, 4)
        sphere(b, "bulb", (x, 3.8, z), 0.07, (1, 1.3, 1), 10, 6)
        light(scene, "bulb", (x, 3.7, z), 6, 7)
    for x, z, r in ((1.0, 1.0, 0.8), (-3.5, 2.6, 0.5)):
        lathe(b, "glass", (x, 0.005, z), [(0, 0), (r, 0), (r, 0.004), (0, 0.004)], 20, scale=(1.4, 0.8))
    for (x, z) in ((-6.9, -4.4), (6.9, -4.4)):
        B(b, "sheet", c=(x + (0.3 if x < 0 else -0.3), H - 0.6, z + 0.3), s=(0.6, 0.6, 0.005))
    light(scene, "fill", (0, 3.5, 2), 1.2, 14, (0.4, 0.45, 0.8))

def deco_lab(b, scene, room):
    mn, mx = bx(room, "Platform")
    B(b, "steel", mn, mx, bevel=0.03)
    for k in range(int((mx[0] - mn[0]) / 0.5)): B(b, "black", c=(mn[0] + 0.25 + k * 0.5, mx[1] - 0.2, mx[2] + 0.005), s=(0.25, 0.08, 0.01))
    B(b, "hazard", (mn[0], mx[1] - 0.06, mx[2] - 0.08), (mx[0], mx[1], mx[2] + 0.01))
    for x in (mn[0] + 0.05, mx[0] - 0.05): cyl(b, "steel", (x, mx[1], mn[2] + 0.1), 0.025, 0.9, 8)
    B(b, "steel", (mn[0], mx[1] + 0.88, mn[2] + 0.05), (mx[0], mx[1] + 0.94, mn[2] + 0.15))
    # broken ladder (teasing: it ends too high to use)
    for x in (mn[0] + 0.3, mn[0] + 0.8): B(b, "steel", (x - 0.03, 1.25, mx[2] + 0.02), (x + 0.03, mx[1], mx[2] + 0.06))
    for y in (1.35, 1.65, 1.95): B(b, "steel", (mn[0] + 0.3, y, mx[2] + 0.03), (mn[0] + 0.8, y + 0.03, mx[2] + 0.05))
    for vid in ("Vat_A", "Vat_B"):
        mn, mx = bx(room, vid); c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2); r = (mx[0] - mn[0]) / 2
        lathe(b, "steel", c, [(r, 0), (r, 0.35), (r * 0.9, 0.4)], 20)
        lathe(b, "goo", (c[0], 0.4, c[2]), [(r * 0.82, 0), (r * 0.82, 1.6)], 20)
        lathe(b, "glass", (c[0], 0.4, c[2]), [(r * 0.86, 0), (r * 0.86, 1.95)], 20)
        lathe(b, "steel", (c[0], 2.35, c[2]), [(r * 0.9, 0), (r, 0.05), (r, 0.25), (r * 0.4, 0.3)], 20)
        sphere(b, "skin", (c[0], 1.3, c[2]), 0.16, (1, 1.3, 0.9), 10, 6)  # something floating inside...
        cyl(b, "iron", (c[0], 2.6, c[2]), 0.05, H - 2.6, 8)
        light(scene, "green", (c[0] + 0.9, 1.3, c[2]), 5, 5)
    mn, mx = bx(room, "Coil"); c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2)
    lathe(b, "iron", c, [(0.6, 0), (0.6, 0.2), (0.25, 0.3)], 20)
    lathe(b, "brass", (c[0], 0.3, c[2]), [(0.16, 0), (0.16, 1.9)], 16)
    for k in range(14): lathe(b, "brass", (c[0], 0.4 + k * 0.12, c[2]), [(0.19, 0), (0.19, 0.05)], 16)
    sphere(b, "steel", (c[0], 2.45, c[2]), 0.42, (1, 0.35, 1), 24, 10)
    empty(scene, "FX_coil", (c[0], 2.5, c[2]))
    light(scene, "spark", (c[0], 2.7, c[2]), 0, 6)
    mn, mx = bx(room, "Desk")
    table(b, mn, mx, "steel", "steel")
    for k in range(3): B(b, "paper", c=(6.0 + k * 0.4, 0.91 + k * 0.004, 4.2), s=(0.3, 0.004, 0.4))
    B(b, "black", c=(7.2, 1.2, 4.6), s=(0.6, 0.5, 0.45), bevel=0.04); B(b, "screen", c=(7.2, 1.22, 4.36), s=(0.45, 0.36, 0.01))
    mn, mx = bx(room, "Console_Lab")
    B(b, "steel", mn, mx, bevel=0.03)
    for k in range(10): B(b, ["screen", "rune", "plate_glow", "black"][k % 4], c=(mn[0] + 0.25 + k * 0.33, mx[1] - 0.2, mx[2] + 0.005), s=(0.12, 0.12, 0.01))
    B(b, "screen", c=((mn[0] + mx[0]) / 2, mx[1] + 0.5, mn[2] + 0.1), s=(1.6, 0.7, 0.02))
    B(b, "black", c=((mn[0] + mx[0]) / 2, mx[1] + 0.5, mn[2] + 0.08), s=(1.7, 0.8, 0.03))
    for k in range(5):  # pipes along the walls + cables
        cyl(b, "iron" if k % 2 else "brass", (0, 3.9 + k * 0.17, -4.85), 0.06, room["size"][0] - 0.4, 10, axis="x")
    for k in range(3): cyl(b, "black", (-3.5 + k * 2.5, 0.03, -0.5 + k * 0.6), 0.04, 3.0, 6, axis="x")
    for x in (-5.5, 0.0, 5.5):
        B(b, "iron", c=(x, H - 0.15, 0), s=(0.2, 0.15, room["size"][1]))
        B(b, "bulb", c=(x, H - 0.25, 0), s=(0.08, 0.03, room["size"][1] - 1))
        light(scene, "cold", (x, H - 0.6, 0), 4, 10, (0.6, 1.0, 0.8))

DECO = {"foyer": deco_foyer, "corridor": deco_corridor, "library": deco_library, "basement": deco_basement, "lab": deco_lab}

def build_room(room):
    sc = new_scene("Room_" + room["id"])
    bpy.context.window.scene = sc
    b = Batch()
    build_shell(b, sc, room)
    DECO[room["id"]](b, sc, room)
    b.emit(sc, "Static")
    for d in room["doors"]: build_door(sc, room, d)
    for p in room["plates"]: build_plate(sc, room, p, PLATE_STYLE[room["id"]])
    for l in room["levers"]: build_lever(sc, room, l)
    for lf in room["lifts"]: build_lift(sc, room, lf)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, room["id"] + ".gltf")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLTF_SEPARATE", use_active_scene=True,
                              export_keep_originals=True, export_extras=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    return {"room": room["id"], "objects": len(sc.objects)}

def build_all(only=None):
    MATS.clear()
    return [build_room(r) for r in DATA["rooms"] if not only or r["id"] in only]

# Builds every room of the mansion in Blender from src/rooms.json and exports public/assets/rooms/<id>.gltf.
# Run inside Blender (Scripting tab or the Blender MCP) with GAME_ROOT set, or from tools/ next to src/.
# Each room gets its own scene "Room_<id>"; other scenes are untouched.
# Geometry is authored in GAME coords (Y-up) and rotated into Blender coords (Z-up) when an object is made.
import bpy, bmesh, json, os, math, random
from mathutils import Matrix, Vector, Euler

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
    "leaf": {"c": (0.045, 0.12, 0.05), "r": 0.55}, "leaf_light": {"c": (0.1, 0.22, 0.07), "r": 0.55},
    "flower": {"c": (0.45, 0.05, 0.09), "r": 0.6}, "soil": {"c": (0.06, 0.04, 0.03), "r": 1.0},
    "terracotta": {"c": (0.42, 0.18, 0.1), "r": 0.85}, "water": {"c": (0.08, 0.16, 0.2), "r": 0.02, "alpha": 0.55},
    "bronze": {"c": (0.42, 0.27, 0.13), "r": 0.35, "metal": 1.0}, "cloth_white": {"c": (0.78, 0.76, 0.7), "r": 0.9},
    "ivory": {"c": (0.88, 0.85, 0.78), "r": 0.3}, "piano_black": {"c": (0.012, 0.012, 0.014), "r": 0.12},
    "dial": {"c": (0.8, 0.76, 0.62), "emit": ((0.95, 0.85, 0.6), 0.8)},
    # outdoors, seen through the windows; a faint cold glow stands in for moonlight on the side facing the house
    "grass": {"tex": "ground", "uv": 3.0},
    "gravel": {"c": (0.13, 0.125, 0.12), "r": 0.95, "emit": ((0.085, 0.09, 0.11), 0.35)},
    "bark": {"c": (0.045, 0.037, 0.032), "r": 0.9, "emit": ((0.04, 0.045, 0.065), 0.35)},
    "hedge": {"c": (0.02, 0.05, 0.028), "r": 0.8, "emit": ((0.03, 0.065, 0.07), 0.35)},
    "slate": {"c": (0.06, 0.065, 0.08), "r": 0.55, "emit": ((0.05, 0.055, 0.08), 0.35)},
    "lake": {"c": (0.008, 0.012, 0.018), "r": 0.04, "emit": ((0.02, 0.03, 0.05), 0.35)},
    "stone_out": {"c": (0.13, 0.13, 0.135), "r": 0.9},
    "bulb_win": {"c": (1, 0.7, 0.35), "emit": ((1.0, 0.68, 0.32), 3.0)},
    "attic_wall": {"tex": "wood_floor", "uv": 2.0, "tint": (0.75, 0.68, 0.6)},
    "leather": {"c": (0.20, 0.10, 0.055), "r": 0.6}, "strap": {"c": (0.07, 0.04, 0.025), "r": 0.55},
    "rope": {"c": (0.42, 0.33, 0.2), "r": 0.95}, "copper": {"c": (0.65, 0.3, 0.16), "r": 0.3, "metal": 1.0},
}
ARCH = {"floor_wood", "paper_violet", "paper_green", "paper_red", "brick", "flagstone", "lab_tile", "lab_wall", "rug", "cap", "sky",
        "glass", "attic_wall", "soil", "canvas", "water", "grass", "gravel", "lake"}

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
    def merge(self, m, tmp_bm):
        """Like add, but keeps each face's own smooth/flat flag."""
        me = bpy.data.meshes.new("_tmp"); tmp_bm.to_mesh(me); tmp_bm.free()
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
            # big flat faces stay flat, bevels and curves read smooth ("harden normals")
            wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True; wn.weight = 100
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

def cube_bm(c, s, bevel=0.0, seg=2, rot=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(s), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=bm.edges[:] + bm.verts[:], offset=min(bevel, min(s) * 0.45), segments=seg, affect="EDGES", profile=0.5)
    if rot: bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Euler(rot).to_matrix())
    bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts)
    bm.normal_update()
    return bm

def B(batch, m, mn=None, mx=None, c=None, s=None, bevel=None, seg=None, rot=None):
    """Add a box (by min/max or center/size, game coords). Furniture boxes get a small rounded edge unless bevel=0."""
    if c is None:
        c = [(mn[i] + mx[i]) / 2 for i in range(3)]; s = [mx[i] - mn[i] for i in range(3)]
    if bevel is None: bevel = 0.0 if m in ARCH or min(s) < 0.015 else min(0.02, min(s) * 0.22)
    batch.add(m, cube_bm(c, s, bevel, seg or 3, rot), smooth=bevel > 0)

def lathe(batch, m, center, profile, seg=16, smooth=True, scale=(1, 1)):
    """Turned object (candlestick, leg, barrel...): profile = [(radius, height)] from bottom to top."""
    seg = min(64, int(round(seg * DETAIL)))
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
    bmesh.ops.create_cone(bm, cap_ends=True, segments=min(64, int(seg * DETAIL)), radius1=r, radius2=r, depth=h)
    rot = {"x": Matrix.Rotation(math.pi / 2, 4, "Y"), "z": Matrix()}[axis]
    bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    batch.add(m, bm, smooth)

def sphere(batch, m, center, r, scale=(1, 1, 1), seg=12, rings=8, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=min(48, int(seg * DETAIL)), v_segments=min(32, int(rings * DETAIL)), radius=r)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    batch.add(m, bm, smooth)

def sheet_blob(batch, mn, mx, seed=0):
    """Dust sheet thrown over furniture: soft lumpy shape with a draped, folded hem."""
    c = [(mn[i] + mx[i]) / 2 for i in range(3)]; s = [mx[i] - mn[i] for i in range(3)]
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=int(5 * DETAIL), use_grid_fill=True)
    for v in bm.verts:
        p = v.co
        p.x *= s[0] * (1.0 + 0.05 * math.sin(p.y * 9 + seed) + 0.02 * math.sin(p.z * 23 + seed)); p.z *= s[2] * (1.0 + 0.05 * math.cos(p.y * 7 + seed) + 0.02 * math.sin(p.x * 19))
        p.y = (p.y + 0.5) * s[1]
        top = p.y / s[1]
        if top > 0.6:
            k = (top - 0.6) / 0.4
            p.x *= 1 - 0.22 * k * k; p.z *= 1 - 0.22 * k * k
            p.y += 0.03 * math.sin(p.x * 11 + seed) * math.sin(p.z * 9)
        if top < 0.25:
            k = (0.25 - top) / 0.25
            p.x *= 1 + k * (0.08 + 0.05 * math.sin(p.z * 26 + seed)); p.z *= 1 + k * (0.08 + 0.05 * math.sin(p.x * 26 + seed))
        p.x += c[0]; p.z += c[2]; p.y += mn[1]
    bm.normal_update()
    batch.add("sheet", bm, True)

# ============================================================== high-detail modelling
# Everything below builds curved, many-faced geometry: swept mouldings, turned and bent tubes, cloth, foliage.
DETAIL = 2.0  # segment multiplier for every turned / round part

def pw(f, pts):
    """Piecewise-linear lookup: pts = [(f, value)] sorted by f."""
    for (f0, v0), (f1, v1) in zip(pts, pts[1:]):
        if f <= f1: return v0 + (v1 - v0) * (f - f0) / max(f1 - f0, 1e-9)
    return pts[-1][1]

def bez(p0, p1, p2, p3, n=16):
    out = []
    for i in range(n + 1):
        t = i / n; u = 1 - t
        out.append(tuple(u * u * u * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t * t * t * p3[k] for k in range(3)))
    return out

def _orient(bm, ref):
    """Flip every face of an open surface if most of its area faces away from `ref`."""
    s = sum(f.normal.dot(ref) * f.calc_area() for f in bm.faces)
    if s < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.normal_update()

def sweep(batch, m, path, profile, scale=None, smooth=True, cap=True, closed=False, up=None):
    """Sweep a 2D profile [(u, v)] along a 3D path. scale(f in 0..1) varies the thickness along the way."""
    bm = bmesh.new()
    P = [Vector(p) for p in path]; n = len(P)
    if closed: T = [(P[(i + 1) % n] - P[(i - 1) % n]).normalized() for i in range(n)]
    else: T = [(P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized() for i in range(n)]
    ref = Vector(up) if up else (Vector((0, 1, 0)) if abs(T[0].y) < 0.9 else Vector((1, 0, 0)))
    N = ref - T[0] * ref.dot(T[0])
    rings = []
    for i in range(n):
        N = N - T[i] * N.dot(T[i])  # parallel transport keeps the profile from twisting
        if N.length < 1e-6: N = ref.cross(T[i])
        N.normalize()
        Bv = T[i].cross(N)
        s = scale(i / max(n - 1, 1)) if scale else 1.0
        rings.append([bm.verts.new(P[i] + (N * u + Bv * v) * s) for u, v in profile])
    k = len(profile)
    for i in range(n if closed else n - 1):
        r0, r1 = rings[i], rings[(i + 1) % n]
        for j in range(k if k > 2 else 1):
            j2 = (j + 1) % k
            try: bm.faces.new((r0[j], r0[j2], r1[j2], r1[j]))
            except ValueError: pass
    if cap and k > 2 and not closed:
        for r in (rings[0], rings[-1]):
            try: bm.faces.new(r)
            except ValueError: pass
    if k > 2: bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    batch.add(m, bm, smooth)

def circle(r, seg=8):
    seg = max(4, int(seg * DETAIL))
    return [(math.cos(2 * math.pi * k / seg) * r, math.sin(2 * math.pi * k / seg) * r) for k in range(seg)]

def tube(batch, m, path, r, seg=8, scale=None, smooth=True, closed=False):
    sweep(batch, m, path, circle(r, seg), scale, smooth, closed=closed)

def torus(batch, m, center, R, r, axis="y", seg=16, rseg=6):
    n = int(seg * DETAIL); c = Vector(center)
    def pt(a):
        if axis == "y": return c + Vector((math.cos(a) * R, 0, math.sin(a) * R))
        if axis == "z": return c + Vector((math.cos(a) * R, math.sin(a) * R, 0))
        return c + Vector((0, math.cos(a) * R, math.sin(a) * R))
    tube(batch, m, [pt(2 * math.pi * k / n) for k in range(n)], r, rseg, closed=True)

def ribbon(batch, m, path, width, shape=lambda f: math.sin(math.pi * min(1, f * 1.15)), up=None, curl=0.0):
    """Flat strip (leaf, frond, strap) along a path; `shape` gives the width along it, `curl` cups it."""
    prof = [(-curl, -width), (0, 0), (-curl, width)] if curl else [(0, -width), (0, width)]
    sweep(batch, m, path, prof, lambda f: max(0.02, shape(f)), True, cap=False, up=up)

def molding_rect(batch, m, center, w, h, U, V, Nn, profile, smooth=True):
    """Mitred rectangular moulding (picture frame, door panel). profile = [(inset, height)] from the outer edge in."""
    bm = bmesh.new()
    C, U, V, Nn = Vector(center), Vector(U), Vector(V), Vector(Nn)
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    def ring(sx, sy): return [bm.verts.new(C + U * (sx * (w / 2 - d)) + V * (sy * (h / 2 - d)) + Nn * z) for d, z in profile]
    for i in range(4):  # each side owns its verts so the corners stay crisp
        r0, r1 = ring(*corners[i]), ring(*corners[(i + 1) % 4])
        for j in range(len(profile) - 1):
            bm.faces.new((r0[j], r0[j + 1], r1[j + 1], r1[j]))
    _orient(bm, Nn)
    batch.add(m, bm, smooth)

def molding_line(batch, m, p0, p1, Nn, profile, smooth=True):
    """Straight moulding run along a wall facing Nn. profile = [(out, up)] in metres, starting and ending on the wall."""
    bm = bmesh.new()
    Nn = Vector(Nn); Y = Vector((0, 1, 0))
    rings = [[bm.verts.new(Vector(p) + Nn * o + Y * u) for o, u in profile] for p in (p0, p1)]
    for j in range(len(profile) - 1):
        bm.faces.new((rings[0][j], rings[0][j + 1], rings[1][j + 1], rings[1][j]))
    _orient(bm, Nn + Y * 0.3)
    for r in rings:  # flat end caps with their own verts
        try: bm.faces.new([bm.verts.new(v.co) for v in r])
        except ValueError: pass
    bm.normal_update()
    batch.add(m, bm, smooth)

def prof(points, out, up):
    return [(o * out, u * up) for o, u in points]

# unit profiles (out from the wall, up)
P_BASE = [(0, 0), (1, 0), (1, 0.62), (0.88, 0.7), (0.7, 0.76), (0.58, 0.84), (0.52, 0.93), (0.3, 1), (0, 1)]
P_RAIL = [(0, 0), (0.45, 0.04), (0.8, 0.16), (0.97, 0.34), (1, 0.5), (0.97, 0.66), (0.8, 0.84), (0.45, 0.96), (0, 1)]
P_CROWN = [(0, 0), (0.12, 0), (0.16, 0.08), (0.26, 0.2), (0.42, 0.3), (0.6, 0.4), (0.74, 0.55), (0.82, 0.7), (0.86, 0.82), (1, 0.88), (1, 1), (0, 1)]
# (inset, height) for frames and panels
P_FRAME = [(0, 0), (0, 0.45), (0.06, 0.78), (0.16, 0.98), (0.28, 1), (0.38, 0.86), (0.46, 0.72), (0.56, 0.74), (0.66, 0.84), (0.78, 0.7), (0.9, 0.42), (0.97, 0.2), (1, 0.1)]
P_PANEL = [(0, 0), (0.12, 0.35), (0.3, 0.8), (0.48, 1), (0.66, 0.9), (0.82, 0.55), (1, 0.45)]

def cabriole(batch, m, x, z, h, ox, oz, r=0.045, y=0.0):
    """Queen Anne leg: the knee bows outward (ox, oz), the ankle tucks in, ends in a pad foot."""
    path = bez((x, y + h, z), (x + ox * 0.11 * h, y + h * 0.7, z + oz * 0.11 * h), (x - ox * 0.07 * h, y + h * 0.28, z - oz * 0.07 * h), (x + ox * 0.05 * h, y + 0.03, z + oz * 0.05 * h), 18)
    tube(batch, m, path, r, 7, scale=lambda f: pw(f, [(0, 1.0), (0.22, 1.25), (0.5, 0.85), (0.82, 0.48), (0.93, 0.55), (1, 0.7)]))
    sphere(batch, m, (x + ox * 0.05 * h, y + 0.025, z + oz * 0.05 * h), r * 1.15, (1, 0.45, 1), 10, 6)

def rbox(batch, m, mn, mx, r=0.05, cuts=6, puff=0.0, smooth=True, noise=0.0, seed=0):
    """Soft rounded box (cushion, upholstery). puff bulges the top."""
    hs = [(mx[i] - mn[i]) / 2 for i in range(3)]; c = [(mn[i] + mx[i]) / 2 for i in range(3)]
    r = min(r, *[h_ * 0.98 for h_ in hs])
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    for v in bm.verts:
        # bunch the grid toward the edges so the rounding gets most of the vertices
        q = [math.copysign(abs(v.co[i]) ** 0.55, v.co[i]) for i in range(3)]
        p = Vector((q[0] * hs[0], q[1] * hs[1], q[2] * hs[2]))
        inner = Vector([max(-(hs[i] - r), min(hs[i] - r, p[i])) for i in range(3)])
        d = p - inner
        if d.length > 1e-9: p = inner + d.normalized() * r
        if puff and p.y > 0: p.y += puff * max(0, 1 - (p.x / hs[0]) ** 2) * max(0, 1 - (p.z / hs[2]) ** 2)
        if noise: p = p + p.normalized() * noise * (math.sin(p.x * 93 + seed) * math.sin(p.y * 71 + seed * 2) + 0.5 * math.sin(p.z * 157 + p.x * 41))
        v.co = p + Vector(c)
    bm.normal_update()
    batch.add(m, bm, smooth)

def prism(batch, m, pts, t0, t1, plane="xz", bevel=0.01):
    """Extrude a 2D outline. plane 'xz': pts are (x, z), extruded along y from t0 to t1; 'xy': (x, y) along z."""
    bm = bmesh.new()
    def v3(a, b_, t): return (a, t, b_) if plane == "xz" else (t, b_, a) if plane == "zy" else (a, b_, t)
    bot = [bm.verts.new(v3(a, b_, t0)) for a, b_ in pts]
    top = [bm.verts.new(v3(a, b_, t1)) for a, b_ in pts]
    n = len(pts)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    bm.faces.new(bot); bm.faces.new(top)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel:
        sharp = [e for e in bm.edges if e.calc_face_angle(0) > 0.6]
        bmesh.ops.bevel(bm, geom=sharp, offset=bevel, segments=2, affect="EDGES", profile=0.5)
    bm.normal_update()
    batch.add(m, bm, True)

def gear_pts(r, teeth, depth=0.1):
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth; da = 2 * math.pi / teeth
        for f, rr in ((0.0, r), (0.18, r + depth * r), (0.5, r + depth * r), (0.68, r)):
            pts.append((math.cos(a + f * da) * rr, math.sin(a + f * da) * rr))
    return pts

def gear(batch, m, center, r, teeth, thick=0.06, spokes=5):
    """Clockwork gear facing +z: toothed rim, spokes, hub."""
    x, y, z = center
    prism(batch, m, [(x + a, y + b_) for a, b_ in gear_pts(r, teeth)], z - thick / 2, z + thick / 2, "xy", 0.004)
    for k in range(spokes):
        a = 2 * math.pi * k / spokes
        B(batch, m, c=(x + math.cos(a) * r * 0.45, y + math.sin(a) * r * 0.45, z), s=(r * 0.85, r * 0.12, thick * 0.8), rot=(0, 0, a))
    cyl(batch, "iron", (x, y, z), r * 0.18, thick * 1.6, 12, axis="z")

# ---- hand-made wood and metal: warped chamfered boards, nail heads, straps hugging a rounded box, castors
def plank(b, m, mn, mx, seed=0, warp=0.006, chamfer=0.01, rot=None):
    """Wooden board: chamfered edges and a slight bow along its length so no two boards line up perfectly.
    rot: Euler angles to turn the board about its own centre (diagonal braces)."""
    s = [mx[i] - mn[i] for i in range(3)]; c = [(mn[i] + mx[i]) / 2 for i in range(3)]
    L = max(range(3), key=lambda i: s[i]); A, Bx = [i for i in range(3) if i != L]
    bm = cube_bm((0, 0, 0), s, min(chamfer, min(s) * 0.35), 2)
    long_edges = [e for e in bm.edges if abs(e.verts[0].co[L] - e.verts[1].co[L]) > s[L] * 0.5]
    bmesh.ops.subdivide_edges(bm, edges=long_edges, cuts=int(3 * DETAIL), use_grid_fill=True)
    rnd = random.Random(seed)
    bowA, bowB = rnd.uniform(-1, 1) * warp, rnd.uniform(-1, 1) * warp
    for v in bm.verts:
        bow = math.cos(math.pi * v.co[L] / s[L])
        v.co[A] += bowA * bow; v.co[Bx] += bowB * bow
    if rot: bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Euler(rot).to_matrix())
    bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts)
    bm.normal_update()
    b.add(m, bm, True)

def stud(b, m, c, n, r=0.012):
    """Nail or rivet head: a low dome on a surface whose normal is n (an axis direction)."""
    sc = [1.0, 1.0, 1.0]; sc[max(range(3), key=lambda i: abs(n[i]))] = 0.45
    sphere(b, m, c, r, tuple(sc), 5, 3)

def rrect_pts(c, ha, hb, r, plane="xz", n=5, grow=0.0):
    """Closed rounded-rectangle loop (half sizes ha, hb, corner radius r) in a plane through c."""
    ax = {"yz": 0, "xz": 1, "xy": 2}[plane]; ia, ib = [i for i in range(3) if i != ax]
    pts = []
    for qa, qb, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for k in range(n + 1):
            t = math.radians(a0 + 90 * k / n)
            p = list(c)
            p[ia] += qa * (ha - r) + math.cos(t) * (r + grow); p[ib] += qb * (hb - r) + math.sin(t) * (r + grow)
            pts.append(tuple(p))
    return pts

def band(b, m, c, ha, hb, r, plane, w, t, n=5):
    """Flat strap wrapped tight round a rounded box section (trunk straps, iron bands, plate rims).
    ha, hb: half sizes of the section it hugs; w: strap width (across the plane); t: thickness (outward)."""
    ax = {"yz": 0, "xz": 1, "xy": 2}[plane]
    bm = bmesh.new(); rings = []
    inner, outer = rrect_pts(c, ha, hb, r, plane, n), rrect_pts(c, ha, hb, r, plane, n, t)
    for p, q in zip(inner, outer):
        ring = []
        for base in (p, q):
            for s_ in (-w / 2, w / 2):
                v = list(base); v[ax] += s_; ring.append(bm.verts.new(v))
        rings.append(ring)  # inner-, inner+, outer-, outer+
    for i in range(len(rings)):
        a_, b_ = rings[i], rings[(i + 1) % len(rings)]
        for j0, j1 in ((0, 2), (2, 3), (3, 1), (1, 0)):
            bm.faces.new((a_[j0], a_[j1], b_[j1], b_[j0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    b.add(m, bm, True)

def castor(b, m, x, y, z, r=0.055, axle="x"):
    """Swivel castor standing on y: mounting plate, swivel, fork and a tyred wheel."""
    top = y + 2 * r + 0.02
    cyl(b, m, (x, top, z), 0.042, 0.012, 10)
    lathe(b, m, (x, y + 2 * r - 0.004, z), [(0.014, 0), (0.02, 0.008), (0.02, 0.024)], 8)
    for s in (-1, 1):
        if axle == "x": B(b, m, c=(x + s * 0.026, y + r * 1.35, z), s=(0.008, r * 1.4, 0.04), bevel=0.003)
        else: B(b, m, c=(x, y + r * 1.35, z + s * 0.026), s=(0.04, r * 1.4, 0.008), bevel=0.003)
    torus(b, "black", (x, y + r, z), r * 0.76, r * 0.24, "x" if axle == "x" else "z", 12, 4)
    cyl(b, m, (x, y + r, z), r * 0.56, 0.032, 10, axis=axle)
    cyl(b, m, (x, y + r, z), 0.008, 0.06, 4, axis=axle)

def helix(b, m, c, R, r, h, turns, seg=10):
    """Coil of wire standing on c."""
    n = int(turns * seg)
    tube(b, m, [(c[0] + math.cos(2 * math.pi * k / seg) * R, c[1] + h * k / n, c[2] + math.sin(2 * math.pi * k / seg) * R) for k in range(n + 1)], r, 3)

def lathe_axis(b, m, center, profile, seg=12, axis="z"):
    """Turned shape whose axis runs along x or z instead of up (profile starts at center and runs along +axis)."""
    tmp = Batch(); lathe(tmp, m, (0, 0, 0), profile, seg)
    R = Matrix.Rotation(math.pi / 2, 3, "X") if axis == "z" else Matrix.Rotation(-math.pi / 2, 3, "Z")
    for mm, bm in tmp.bms.items():
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=R)
        bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
        b.merge(mm, bm)
    tmp.bms = {}

def log(b, p0, p1, r, seed=0):
    """Split firewood / beam end: a knobbly bark tube with pale cut ends."""
    rnd = random.Random(seed)
    path = [tuple(p0[i] + (p1[i] - p0[i]) * t for i in range(3)) for t in [k / 8 for k in range(9)]]
    tube(b, "bark", path, r, 7, scale=lambda f: 1 + 0.08 * math.sin(f * 17 + seed) + 0.05 * math.sin(f * 41 + seed * 3))
    for p, q in ((p0, p1), (p1, p0)):
        d = Vector(q) - Vector(p); d.normalize()
        c = Vector(p) - d * 0.002
        sphere(b, "wood_mid", tuple(c), r * 0.92, tuple(0.25 if abs(d[i]) > 0.7 else 1.0 for i in range(3)), 8, 4)

def local(b, at, yaw, build):
    """Build a prop in its own frame (facing +z), then turn it by yaw and drop it at `at`."""
    tmp = Batch(); build(tmp)
    R = Matrix.Rotation(yaw, 3, "Y")
    for m, bm in tmp.bms.items():
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=R)
        bmesh.ops.translate(bm, vec=Vector(at), verts=bm.verts)
        b.merge(m, bm)
    tmp.bms = {}

def drape(b, m, a0, a1, y0, y1, plane, axis, n, folds=5, depth=0.09, tie=None):
    """Curtain of real cloth from y1 down to y0 between a0..a1 along `axis`, hanging in front of `plane` (n = into the room).
    tie = (height, side 0|1): gathered toward that side at that height."""
    nu, nv = int(folds * 6 * DETAIL / 2) * 2, int(14 * DETAIL)
    bm = bmesh.new(); grid = []
    for j in range(nv + 1):
        v = j / nv; y = y1 - (y1 - y0) * v
        row = []
        for i in range(nu + 1):
            u = i / nu
            g = 1 - 0.62 * math.exp(-((y - tie[0]) / 0.55) ** 2) if tie else 1
            uu = tie[1] + (u - tie[1]) * g if tie else u
            a = a0 + (a1 - a0) * uu
            fold = depth * (0.55 + 0.45 * math.sin(u * folds * 2 * math.pi + v * 0.6)) * (0.7 + 0.5 * (1 - g))
            off = (0.02 + fold + 0.03 * v * v) * n
            row.append(bm.verts.new((a, y, plane + off) if axis == "x" else (plane + off, y, a)))
        grid.append(row)
    for j in range(nv):
        for i in range(nu):
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    _orient(bm, Vector((0, 0, n)) if axis == "x" else Vector((n, 0, 0)))
    b.add(m, bm, True)

# ---- plants
def frond(b, m, base, ang, length, lift=0.5, droop=0.6, width=0.07, curl=0.02):
    x, y, z = base; dx, dz = math.cos(ang), math.sin(ang)
    path = bez((x, y, z), (x + dx * length * 0.3, y + length * lift, z + dz * length * 0.3),
               (x + dx * length * 0.75, y + length * (lift - droop * 0.4), z + dz * length * 0.75),
               (x + dx * length, y + length * (lift - droop), z + dz * length), 12)
    ribbon(b, m, path, width, up=(0, 1, 0), curl=curl)

def fern(b, x, y, z, size=0.5, n=9, seed=0):
    import random
    rnd = random.Random(seed)
    for k in range(n):
        a = 2 * math.pi * k / n + rnd.uniform(-0.3, 0.3)
        frond(b, "leaf" if k % 3 else "leaf_light", (x, y, z), a, size * rnd.uniform(0.8, 1.15), 0.55, 0.75, size * 0.11, size * 0.03)

def palm(b, x, z, h=2.4, y=0.0, seed=0):
    import random
    rnd = random.Random(seed)
    lean = rnd.uniform(-0.25, 0.25)
    trunk = bez((x, y, z), (x + lean * 0.3, y + h * 0.4, z), (x + lean, y + h * 0.75, z + 0.1), (x + lean * 1.2, y + h, z + 0.15), 20)
    tube(b, "wood_mid", trunk, 0.07, 7, scale=lambda f: (1.25 - 0.45 * f) * (1 + 0.08 * math.sin(f * 60)))
    top = trunk[-1]
    for k in range(9):
        a = 2 * math.pi * k / 9 + rnd.uniform(-0.2, 0.2)
        frond(b, "leaf" if k % 2 else "leaf_light", top, a, rnd.uniform(1.0, 1.4), 0.35, 0.9, 0.11, 0.035)

def pot(b, x, y, z, r=0.25, h=0.4):
    lathe(b, "terracotta", (x, y, z), [(r * 0.7, 0), (r * 0.75, 0.03), (r * 0.95, h * 0.85), (r * 1.08, h * 0.88), (r * 1.1, h), (r * 0.95, h), (r * 0.92, h * 0.95)], 16)
    cyl(b, "black", (x, y + h * 0.9, z), r * 0.9, 0.01, 16)

def ivy(b, x0, x1, y, z, n=6, seed=0, axis="x"):
    """Ivy hanging down a wall from height y."""
    import random
    rnd = random.Random(seed)
    for k in range(n):
        a = x0 + (x1 - x0) * (k + rnd.uniform(0.1, 0.9)) / n; L = rnd.uniform(0.8, 2.0)
        pts = [(a + math.sin(t * 5 + k) * 0.08, y - t * L, z + 0.03) if axis == "x" else (z + 0.03, y - t * L, a + math.sin(t * 5 + k) * 0.08) for t in [i / 10 for i in range(11)]]
        tube(b, "leaf", pts, 0.008, 3)
        for i in range(1, 11):
            p = pts[i]; ang = rnd.uniform(0, 6.28)
            leaf_end = (p[0] + math.cos(ang) * 0.09, p[1] - 0.03, p[2] + 0.04) if axis == "x" else (p[0] + 0.04, p[1] - 0.03, p[2] + math.cos(ang) * 0.09)
            ribbon(b, "leaf_light" if i % 3 == 0 else "leaf", [p, ((p[0] + leaf_end[0]) / 2, p[1] - 0.01, (p[2] + leaf_end[2]) / 2), leaf_end], 0.035)

# ---- furniture (local frame: facing +z, centred on x = 0, z = 0)
def armchair_l(b, w=0.9, d=0.9, m="velvet_green", wood="wood_dark", wing=True):
    hw, hd = w / 2, d / 2
    rbox(b, m, (-hw, 0.16, -hd), (hw, 0.42, hd), 0.06)                       # base
    rbox(b, m, (-hw + 0.13, 0.38, -hd + 0.12), (hw - 0.13, 0.55, hd - 0.02), 0.07, puff=0.03)  # seat cushion
    rbox(b, m, (-hw + 0.06, 0.4, -hd), (hw - 0.06, 1.15, -hd + 0.2), 0.1)    # back
    rbox(b, m, (-hw + 0.14, 0.52, -hd + 0.14), (hw - 0.14, 1.0, -hd + 0.28), 0.08)  # back cushion
    for s in (-1, 1):
        x0, x1 = (hw - 0.14, hw) if s > 0 else (-hw, -hw + 0.14)
        tube(b, m, [(s * (hw - 0.07), 0.62, -hd + 0.1), (s * (hw - 0.07), 0.62, hd - 0.02)], 0.075, 9)   # rolled arm
        rbox(b, m, (x0, 0.3, -hd + 0.1), (x1, 0.6, hd), 0.05)
        sphere(b, m, (s * (hw - 0.07), 0.62, hd - 0.02), 0.078, (1, 1, 0.35), 12, 8)
        if wing: rbox(b, m, (x0 + (0.02 if s > 0 else 0), 0.6, -hd), (x1 - (0 if s > 0 else 0.02), 1.1, -hd + 0.35), 0.06)
        for zz in (-hd + 0.08, hd - 0.08):
            cabriole(b, wood, s * (hw - 0.08), zz, 0.17, s * 0.7, 0.7 if zz > 0 else -0.7, 0.03)

def chair_l(b, seat="velvet", wood="wood_dark"):
    rbox(b, seat, (-0.23, 0.44, -0.2), (0.23, 0.52, 0.24), 0.035, puff=0.025)
    B(b, wood, (-0.25, 0.38, -0.22), (0.25, 0.45, 0.26), bevel=0.015, seg=3)
    for s in (-1, 1):
        cabriole(b, wood, s * 0.2, 0.2, 0.39, s * 0.6, 0.8, 0.022)
        tube(b, wood, bez((s * 0.2, 0.0, -0.18), (s * 0.2, 0.4, -0.18), (s * 0.21, 0.8, -0.24), (s * 0.19, 1.08, -0.28), 14), 0.02, 6,
             scale=lambda f: pw(f, [(0, 0.8), (0.4, 1.0), (1, 0.85)]))
    tube(b, wood, bez((-0.22, 1.06, -0.28), (-0.1, 1.14, -0.29), (0.1, 1.14, -0.29), (0.22, 1.06, -0.28), 16), 0.024, 6)  # crest rail
    vase = lambda f: 0.6 + 0.5 * math.sin(f * math.pi * 1.6 + 0.3)
    ribbon(b, wood, bez((0, 0.5, -0.2), (0, 0.7, -0.22), (0, 0.9, -0.27), (0, 1.08, -0.28), 14), 0.08, shape=vase, up=(0, 0, 1))  # splat

def bench_l(b, w=2.0, d=0.6, m="velvet", wood="wood_dark"):
    hw, hd = w / 2, d / 2
    rbox(b, m, (-hw, 0.42, -hd), (hw, 0.56, hd), 0.05, cuts=10, puff=0.03)
    for i in range(1, 6):
        for s in (-1, 1): sphere(b, "brass", (-hw + i * w / 6, 0.585, s * hd * 0.4), 0.015, (1, 0.6, 1), 6, 4)  # tufting buttons
    B(b, wood, (-hw, 0.33, -hd), (hw, 0.43, hd), bevel=0.02, seg=3)
    for x in (-hw + 0.08, hw - 0.08):
        for z in (-hd + 0.07, hd - 0.07): cabriole(b, wood, x, z, 0.33, 0.6 if x > 0 else -0.6, 0.6 if z > 0 else -0.6, 0.028)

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
def candle(b, x, y, z, h=0.22, r=0.04):
    lathe(b, "wax", (x, y, z), [(r * 0.97, 0), (r, h * 0.5), (r * 1.02, h * 0.86), (r * 0.92, h * 0.97), (r * 0.55, h), (0.0, h - 0.008)], 12)
    import random
    rnd = random.Random(int(x * 131 + z * 37 + y * 7))
    for k in range(2):  # wax drips running down the side
        a = rnd.uniform(0, 6.28); L = rnd.uniform(0.25, 0.6) * h
        px, pz = x + math.cos(a) * r * 1.01, z + math.sin(a) * r * 1.01
        tube(b, "wax", [(px, y + h * 0.98 - L * t, pz) for t in (0, 0.35, 0.7, 1)], r * 0.2, 4, scale=lambda f: 1.15 - 0.45 * f)
        sphere(b, "wax", (px, y + h * 0.98 - L, pz), r * 0.24, (1, 1.3, 1), 4, 3)
    cyl(b, "black", (x, y + h - 0.012, z), 0.004, 0.028, 4)
    lathe(b, "flame", (x, y + h + 0.014, z), [(0.0, 0), (0.014, 0.01), (0.021, 0.032), (0.016, 0.06), (0.006, 0.09), (0.0, 0.105)], 8)

def candlestick(b, x, y, z):
    lathe(b, "brass", (x, y, z), [(0.0, 0), (0.095, 0), (0.1, 0.012), (0.085, 0.024), (0.06, 0.034), (0.045, 0.05), (0.03, 0.075), (0.036, 0.1),
                                  (0.05, 0.115), (0.036, 0.13), (0.024, 0.16), (0.022, 0.22), (0.03, 0.25), (0.04, 0.265), (0.03, 0.28),
                                  (0.028, 0.3), (0.065, 0.315), (0.07, 0.325), (0.045, 0.335), (0.045, 0.345), (0.0, 0.345)], 16)
    candle(b, x, y + 0.34, z)

def chandelier(b, scene, at, arms=8, r=0.75):
    x, y, z = at
    top = y + 0.62
    k = 0
    while top + k * 0.085 < H - 0.05:  # chain of alternating links
        torus(b, "iron", (x, top + k * 0.085 + 0.04, z), 0.03, 0.007, "z" if k % 2 else "x", 8, 4); k += 1
    lathe(b, "brass", (x, y - 0.42, z), [(0.0, 0), (0.025, 0.02), (0.05, 0.08), (0.03, 0.14), (0.06, 0.2), (0.11, 0.3), (0.13, 0.38), (0.08, 0.44),
                                         (0.05, 0.5), (0.09, 0.56), (0.12, 0.62), (0.07, 0.68), (0.04, 0.8), (0.06, 0.9), (0.03, 1.0), (0.045, 1.04), (0.0, 1.06)], 20)
    lathe(b, "brass", (x, y - 0.02, z), [(0.12, 0), (0.16, 0.02), (0.17, 0.05), (0.14, 0.07), (0.1, 0.075)], 24)  # hub
    for i in range(arms):
        a = 2 * math.pi * i / arms; ca, sa = math.cos(a), math.sin(a)
        p = lambda rr, yy: (x + ca * rr, y + yy, z + sa * rr)
        tube(b, "brass", bez(p(0.15, 0.03), p(r * 0.45, -0.32), p(r * 0.92, -0.2), p(r, 0.06), 18), 0.016, 6, scale=lambda f: 1.2 - 0.35 * f)
        tube(b, "brass", bez(p(r * 0.42, -0.26), p(r * 0.3, -0.05), p(r * 0.42, 0.06), p(r * 0.5, 0.0), 10), 0.008, 5)  # scroll
        lathe(b, "brass", p(r, 0.04), [(0.0, 0), (0.03, 0.005), (0.07, 0.03), (0.075, 0.04), (0.035, 0.045), (0.03, 0.07), (0.0, 0.07)], 14)  # drip pan
        candle(b, x + ca * r, y + 0.11, z + sa * r, 0.16, 0.026)
        for j, (dr, dy) in enumerate(((0.62, -0.28), (0.85, -0.15))):  # crystal drops
            c = p(r * dr, dy - 0.06)
            cyl(b, "brass", (c[0], c[1] + 0.03, c[2]), 0.003, 0.05, 3)
            lathe(b, "glass", c, [(0.0, -0.05), (0.022, -0.012), (0.014, 0.02), (0.0, 0.03)], 6, smooth=False)
    for i in range(arms * 2):  # festoon of beads between the arms
        a0 = 2 * math.pi * i / (arms * 2)
        pts = [(x + math.cos(a0 + t * 0.4) * r * 0.7, y - 0.12 - 0.08 * math.sin(t * math.pi), z + math.sin(a0 + t * 0.4) * r * 0.7) for t in [j / 6 for j in range(7)]]
        for q in pts[2:-1:2]: sphere(b, "glass", q, 0.014, (1, 1, 1), 4, 3)
    light(scene, "warm", (x, y + 0.2, z), 9, 11)

def sconce(b, scene, x, y, z, nx, nz):
    """Wall candle sconce. (nx, nz) = direction the wall faces (into the room)."""
    U = (0, 0, 1) if nx else (1, 0, 0); N = (nx, 0, nz)
    molding_rect(b, "brass", (x, y, z), 0.16, 0.36, U, (0, 1, 0), N, prof(P_FRAME, 0.05, 0.03))
    lathe(b, "brass", (x + nx * 0.03, y - 0.2, z + nz * 0.03), [(0.0, 0), (0.025, 0.02), (0.012, 0.06), (0.0, 0.07)], 10)
    tip = (x + nx * 0.22, y - 0.02, z + nz * 0.22)
    tube(b, "brass", bez((x + nx * 0.02, y - 0.05, z + nz * 0.02), (x + nx * 0.14, y - 0.2, z + nz * 0.14), (x + nx * 0.24, y - 0.15, z + nz * 0.24), tip, 14), 0.013, 6)
    lathe(b, "brass", (tip[0], tip[1] - 0.01, tip[2]), [(0.0, 0), (0.025, 0.004), (0.065, 0.03), (0.07, 0.038), (0.03, 0.045), (0.0, 0.05)], 14)
    candle(b, tip[0], tip[1] + 0.03, tip[2], 0.2)
    light(scene, "warm", (tip[0] + nx * 0.15, y + 0.3, tip[2] + nz * 0.15), 4, 6)

def portrait(b, x, y, z, w, h, nx=0, nz=1, style=0):
    """Carved gilt frame with a dark, faceless portrait (unsettling on purpose)."""
    U, N = ((1, 0, 0), (0, 0, nz)) if nz else ((0, 0, 1), (nx, 0, 0))
    Nv, Uv, V = Vector(N), Vector(U), Vector((0, 1, 0)); C = Vector((x, y, z))
    fw = 0.12
    molding_rect(b, "brass", C, w + 2 * fw, h + 2 * fw, U, V, N, prof(P_FRAME, fw + 0.01, 0.08))
    sz = lambda a, bb, t: (Uv * a + V * bb + Nv * t)
    s = sz(w + 0.02, h + 0.02, 0.02); B(b, "canvas", c=C + Nv * 0.01, s=(abs(s.x), abs(s.y), abs(s.z)), bevel=0)
    sc = (1, 1.2, 0.25) if nz else (0.25, 1.2, 1)
    sphere(b, "skin", C + Nv * 0.025 + V * h * 0.14, w * 0.15, sc, 16, 12)
    sphere(b, "black", C + Nv * 0.022 - V * h * 0.38, w * 0.38, (1, 0.62, 0.18) if nz else (0.18, 0.62, 1), 16, 10)
    sphere(b, "black", C + Nv * 0.026 + V * h * 0.21, w * 0.155, (1.05, 0.9, 0.25) if nz else (0.25, 0.9, 1.05), 14, 8)  # hair

def clock(b, mn, mx):
    x = (mn[0] + mx[0]) / 2; z = (mn[2] + mx[2]) / 2; w = mx[0] - mn[0]; d = mx[2] - mn[2]; fz = mx[2]
    B(b, "wood_dark", c=(x, 0.14, z), s=(w, 0.28, d), bevel=0.03, seg=3)
    B(b, "trim", c=(x, 0.3, z), s=(w * 0.92, 0.05, d * 0.92), bevel=0.02, seg=3)
    B(b, "wood_dark", c=(x, 0.97, z), s=(w * 0.78, 1.36, d * 0.82), bevel=0.025, seg=3)
    molding_rect(b, "trim", (x, 0.97, z + d * 0.41), w * 0.6, 1.12, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.06, 0.03))
    B(b, "glass", c=(x, 0.97, z + d * 0.42), s=(w * 0.46, 0.98, 0.01), bevel=0)
    for xx in (x - w * 0.36, x + w * 0.36):
        lathe(b, "wood_dark", (xx, 0.33, z + d * 0.38), [(0.035, 0), (0.04, 0.03), (0.026, 0.07), (0.024, 1.18), (0.036, 1.22), (0.04, 1.26), (0.03, 1.32)], 10)
    B(b, "trim", c=(x, 1.68, z), s=(w * 0.96, 0.08, d * 0.96), bevel=0.03, seg=3)
    B(b, "wood_dark", c=(x, 2.0, z), s=(w, 0.58, d), bevel=0.03, seg=3)
    # broken-arch bonnet
    arc = [(x + math.cos(a) * w * 0.42, 2.29 + math.sin(a) * 0.2, fz - 0.03) for a in [math.pi * i / 20 for i in range(21)]]
    sweep(b, "trim", arc, [(0.0, -0.05), (0.06, -0.05), (0.07, -0.02), (0.06, 0.02), (0.0, 0.03)], up=(0, 0, 1))
    prism(b, "wood_dark", [(x + math.cos(a) * w * 0.42, 2.29 + math.sin(a) * 0.2) for a in [math.pi * i / 20 for i in range(21)]], z - d * 0.45, fz - 0.04, "xy", 0.005)
    for xx in (x - w * 0.44, x, x + w * 0.44):
        yy = 2.29 if xx != x else 2.5
        lathe(b, "brass", (xx, yy, fz - 0.06), [(0.0, 0), (0.03, 0.0), (0.04, 0.03), (0.025, 0.06), (0.04, 0.09), (0.025, 0.12), (0.008, 0.17), (0.0, 0.2)], 12)
    # dial
    cyl(b, "paper", (x, 2.0, fz + 0.002), 0.23, 0.02, 32, axis="z")
    torus(b, "brass", (x, 2.0, fz + 0.012), 0.235, 0.014, "z", 32, 6)
    for k in range(12):
        a = k * math.pi / 6
        B(b, "black", c=(x + math.sin(a) * 0.19, 2.0 + math.cos(a) * 0.19, fz + 0.014), s=(0.012, 0.035 if k % 3 else 0.05, 0.004), rot=(0, 0, -a), bevel=0)
    B(b, "black", c=(x + 0.04, 2.06, fz + 0.018), s=(0.012, 0.15, 0.004), rot=(0, 0, -0.6), bevel=0)
    B(b, "black", c=(x - 0.05, 2.02, fz + 0.02), s=(0.014, 0.1, 0.004), rot=(0, 0, 1.2), bevel=0)
    sphere(b, "brass", (x, 2.0, fz + 0.022), 0.012, (1, 1, 0.5), 8, 4)
    # pendulum
    cyl(b, "brass", (x, 1.0, fz - d * 0.22), 0.007, 0.65, 6)
    cyl(b, "brass", (x, 0.82, fz - d * 0.22), 0.11, 0.018, 28, axis="z")
    torus(b, "brass", (x, 0.82, fz - d * 0.22 + 0.01), 0.11, 0.008, "z", 28, 5)

def turned_leg(b, x, z, h, m="wood_dark", r=0.05):
    lathe(b, m, (x, 0, z), [(r * 0.7, 0), (r, 0.04), (r * 0.6, h * 0.25), (r * 1.1, h * 0.5), (r * 0.6, h * 0.75), (r * 0.9, h * 0.95), (r * 0.9, h)], 10)

def table(b, mn, mx, m="wood_dark", top_m=None):
    h = mx[1]; cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2; W, D = mx[0] - mn[0], mx[2] - mn[2]
    rbox(b, top_m or m, (cx - W / 2, h - 0.06, cz - D / 2), (cx + W / 2, h, cz + D / 2), 0.025, 3)
    band(b, top_m or m, (cx, h - 0.065, cz), W / 2 - 0.015, D / 2 - 0.015, 0.03, "xz", 0.025, 0.012)
    B(b, m, c=(cx, h - 0.075, cz), s=(W - 0.05, 0.035, D - 0.05), bevel=0.015, seg=3)
    B(b, m, c=(cx, h - 0.15, cz), s=(W - 0.18, 0.12, D - 0.18), bevel=0.01, seg=2)
    for x in (mn[0] + 0.1, mx[0] - 0.1):
        for z in (mn[2] + 0.1, mx[2] - 0.1):
            ox, oz = (1 if x > cx else -1), (1 if z > cz else -1)
            cabriole(b, m, x, z, h - 0.09, ox * 0.7, oz * 0.7, 0.04)

def book_row(b, x0, x1, y, z, depth, along="x", seed=0):
    """A row of books standing on a shelf between x0..x1 (or z0..z1 when along='z')."""
    import random
    rnd = random.Random(seed)
    p = x0
    mats = ["book_a", "book_b", "book_c", "book_d", "wood_red"]
    while p < x1 - 0.06:
        w = rnd.uniform(0.04, 0.09); h = rnd.uniform(0.22, 0.36)
        if rnd.random() < 0.07: p += rnd.uniform(0.1, 0.25); continue
        lean = rnd.random() < 0.08
        m = rnd.choice(mats)
        rot = (0, 0, -0.25) if lean and along == "x" else (0.25, 0, 0) if lean else None
        if along == "x": B(b, m, c=(p + w / 2, y + h / 2, z), s=(w, h, depth), bevel=0.008, seg=2, rot=rot)
        else: B(b, m, c=(z, y + h / 2, p + w / 2), s=(depth, h, w), bevel=0.008, seg=2, rot=rot)
        if rnd.random() < 0.5:  # gilt bands on the spine
            for yy in (0.15, 0.85):
                if along == "x": B(b, "brass", c=(p + w / 2, y + h * yy, z + depth / 2 + 0.001), s=(w * 0.9, 0.008, 0.003), bevel=0)
                else: B(b, "brass", c=(z + depth / 2 + 0.001, y + h * yy, p + w / 2), s=(0.003, 0.008, w * 0.9), bevel=0)
        p += w + 0.004 + (0.06 if lean else 0)

def bookcase(b, mn, mx, facing="z", seed=0):
    """Tall open bookcase opening toward +z."""
    x0, y0, z0 = mn; x1, y1, z1 = mx
    B(b, "wood_dark", mn, (x1, y1, z0 + 0.05), bevel=0)
    for xa, xb in ((x0, x0 + 0.07), (x1 - 0.07, x1)):
        rbox(b, "wood_dark", (xa, y0, z0), (xb, y1, z1), 0.02, 3)
        lathe(b, "wood_dark", ((xa + xb) / 2, y0 + 0.12, z1 + 0.02), [(0.03, 0), (0.026, 0.04), (0.022, 0.08), (0.022, y1 - y0 - 0.42), (0.03, y1 - y0 - 0.38), (0.026, y1 - y0 - 0.32)], 8)
    molding_line(b, "trim", (x0 - 0.04, y1 - 0.14, z1), (x1 + 0.04, y1 - 0.14, z1), (0, 0, 1), prof(P_CROWN, 0.08, 0.16))
    molding_line(b, "trim", (x0, y0, z1), (x1, y0, z1), (0, 0, 1), prof(P_BASE, 0.03, 0.12))
    n = max(2, int((y1 - y0) / 0.45))
    for i in range(n):
        yy = y0 + 0.06 + i * (y1 - y0 - 0.1) / n
        B(b, "wood_dark", (x0, yy - 0.03, z0), (x1, yy, z1), bevel=0.008, seg=2)
        book_row(b, x0 + 0.08, x1 - 0.08, yy, (z0 + z1) / 2 + 0.03, (z1 - z0) * 0.7, "x", seed + i)

def armor(b, mn, mx):
    """Suit of plate armour on a plinth."""
    x = (mn[0] + mx[0]) / 2; z = (mn[2] + mx[2]) / 2
    B(b, "stone", c=(x, 0.1, z), s=(mx[0] - mn[0], 0.2, mx[2] - mn[2]), bevel=0.03, seg=3)
    for s in (-1, 1):
        lathe(b, "steel", (x + s * 0.12, 0.2, z), [(0.0, 0), (0.09, 0.0), (0.08, 0.04), (0.06, 0.12), (0.075, 0.3), (0.065, 0.38), (0.085, 0.43), (0.08, 0.5), (0.07, 0.7), (0.085, 0.8), (0.0, 0.82)], 12)
        sphere(b, "steel", (x + s * 0.12, 0.62, z + 0.05), 0.06, (1, 1, 0.7), 10, 6)  # knee cop
        rbox(b, "steel", (x + s * 0.12 - 0.06, 0.2, z - 0.02), (x + s * 0.12 + 0.06, 0.26, z + 0.15), 0.025)  # sabaton
    lathe(b, "steel", (x, 0.92, z), [(0.0, 0), (0.18, 0), (0.22, 0.06), (0.24, 0.2), (0.27, 0.38), (0.26, 0.5), (0.2, 0.62), (0.11, 0.68), (0.0, 0.7)], 18, scale=(1, 0.78))
    lathe(b, "steel", (x, 0.84, z), [(0.0, 0), (0.2, 0), (0.23, 0.06), (0.2, 0.12), (0.0, 0.12)], 16, scale=(1, 0.8))  # fauld
    for s in (-1, 1):
        sphere(b, "steel", (x + s * 0.3, 1.52, z), 0.13, (1, 0.75, 1.05), 14, 8)  # pauldron
        tube(b, "steel", bez((x + s * 0.32, 1.45, z), (x + s * 0.36, 1.2, z + 0.02), (x + s * 0.34, 1.05, z + 0.08), (x + s * 0.3, 0.92, z + 0.14), 12), 0.05, 8,
             scale=lambda f: pw(f, [(0, 1.1), (0.45, 0.85), (0.55, 1.1), (0.65, 0.85), (1, 1.0)]))
        sphere(b, "steel", (x + s * 0.3, 0.9, z + 0.15), 0.055, (1, 1.2, 1), 10, 6)  # gauntlet
    lathe(b, "steel", (x, 1.6, z), [(0.0, 0), (0.07, 0), (0.13, 0.04), (0.15, 0.14), (0.145, 0.26), (0.12, 0.33), (0.06, 0.37), (0.0, 0.38)], 18)
    lathe(b, "steel", (x, 1.98, z), [(0.0, 0), (0.012, 0.0), (0.006, 0.12), (0.0, 0.14)], 6)
    B(b, "black", c=(x, 1.78, z + 0.14), s=(0.2, 0.022, 0.03), bevel=0)
    for k in range(5): B(b, "black", c=(x - 0.06 + k * 0.03, 1.7, z + 0.14), s=(0.008, 0.05, 0.02), bevel=0)
    cyl(b, "wood_dark", (x + 0.4, 0.2, z + 0.12), 0.018, 2.0, 6)  # halberd
    prism(b, "steel", [(x + 0.4 + a, b_) for a, b_ in [(-0.01, 2.15), (0.2, 2.25), (0.22, 2.38), (0.06, 2.3), (0.02, 2.55), (-0.01, 2.6), (-0.03, 2.4), (-0.12, 2.32), (-0.02, 2.25)]], z + 0.11, z + 0.13, "xy", 0.003)

def window(b, scene, wall, cx, y0, y1, w, rx0=None):
    """Tall window: moulded casing, mullions, sill and real cloth curtains tied back; outdoors() builds the view.
    wall='back' (z plane at rx0) or 'left' (x plane at rx0)."""
    t = 0.3
    if wall == "back":
        z = rx0
        molding_rect(b, "trim", (cx, (y0 + y1) / 2, z), w + 0.34, y1 - y0 + 0.34, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_FRAME, 0.17, 0.07))
        B(b, "trim", c=(cx, y0 - 0.1, z + 0.08), s=(w + 0.5, 0.08, 0.2), bevel=0.02, seg=3)
        B(b, "trim", c=(cx, (y0 + y1) / 2, z - t / 2), s=(0.05, y1 - y0, 0.06))
        for k in (0.35, 0.68): B(b, "trim", c=(cx, y0 + (y1 - y0) * k, z - t / 2), s=(w, 0.045, 0.06))
        B(b, "glass", c=(cx, (y0 + y1) / 2, z - t / 2), s=(w, y1 - y0, 0.01), bevel=0)
        for s in (-1, 1):
            drape(b, "velvet", cx + s * (w / 2 - 0.1), cx + s * (w / 2 + 0.55), y0 - 0.6, y1 + 0.6, z + 0.12, "x", 1, 4, 0.08, tie=(y0 + (y1 - y0) * 0.38, 1))
        cyl(b, "brass", (cx, y1 + 0.7, z + 0.22), 0.022, w + 1.5, 10, axis="x")
        for s in (-1, 1): lathe(b, "brass", (cx + s * (w / 2 + 0.8), y1 + 0.62, z + 0.22), [(0.0, 0), (0.03, 0.02), (0.045, 0.08), (0.02, 0.13), (0.0, 0.16)], 12)
        light(scene, "moon", (cx, (y0 + y1) / 2, z + 0.6), 0, 0)
    else:
        x = rx0
        molding_rect(b, "trim", (x, (y0 + y1) / 2, cx), w + 0.34, y1 - y0 + 0.34, (0, 0, 1), (0, 1, 0), (1, 0, 0), prof(P_FRAME, 0.17, 0.07))
        B(b, "trim", c=(x + 0.08, y0 - 0.1, cx), s=(0.2, 0.08, w + 0.5), bevel=0.02, seg=3)
        B(b, "trim", c=(x - t / 2, (y0 + y1) / 2, cx), s=(0.06, y1 - y0, 0.05))
        for k in (0.35, 0.68): B(b, "trim", c=(x - t / 2, y0 + (y1 - y0) * k, cx), s=(0.06, 0.045, w))
        B(b, "glass", c=(x - t / 2, (y0 + y1) / 2, cx), s=(0.01, y1 - y0, w), bevel=0)
        for s in (-1, 1):
            drape(b, "velvet", cx + s * (w / 2 - 0.1), cx + s * (w / 2 + 0.55), y0 - 0.6, y1 + 0.6, x + 0.12, "z", 1, 4, 0.08, tie=(y0 + (y1 - y0) * 0.38, 1))

def wall_visual(b, box, paper, holes=(), wains=True, cap=True, inner=None, base_m="wood_dark"):
    """Visual wall from a collider box, with rectangular window holes cut out.
    inner: which side faces the room: 'z+' (back wall), 'x+' (left wall), 'x-' (right wall)."""
    c, s = box["c"], box["s"]
    mn = [c[i] - s[i] / 2 for i in range(3)]; mx = [c[i] + s[i] / 2 for i in range(3)]
    along = 0 if inner and inner[0] == "z" else 2
    a0, a1 = mn[along], mx[along]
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
            B(b, paper, a, bb, bevel=0)
    if not inner: return
    sign = 1 if inner[1] == "+" else -1
    face = (mx if sign > 0 else mn)[2 if inner[0] == "z" else 0]
    N = (0, 0, sign) if inner[0] == "z" else (sign, 0, 0)
    U = (1, 0, 0) if inner[0] == "z" else (0, 0, 1)
    def pt(a, y, off=0.0): return (a, y, face + sign * off) if inner[0] == "z" else (face + sign * off, y, a)
    def parts(y0, y1):
        ps = [(a0, a1)]
        for h in holes:
            if h[2] < y1 and h[3] > y0:
                ps = [p for q in ps for p in ((q[0], min(q[1], h[0])), (max(q[0], h[1]), q[1])) if p[1] - p[0] > 0.01]
        return ps
    def run(y0, y1, depth, m, profile, off=0.0):
        for p0, p1 in parts(y0, y1):
            molding_line(b, m, pt(p0, y0, off), pt(p1, y0, off), N, prof(profile, depth, y1 - y0))
    if wains:
        for p0, p1 in parts(0, 1.25):  # backing board
            lo, hi = pt(p0, 0), pt(p1, 1.25, 0.04)
            B(b, base_m, [min(lo[i], hi[i]) for i in range(3)], [max(lo[i], hi[i]) for i in range(3)], bevel=0)
        n = max(1, int((a1 - a0) / 1.1))
        for k in range(n):
            p0 = a0 + (a1 - a0) * k / n + 0.12; p1 = a0 + (a1 - a0) * (k + 1) / n - 0.12
            if any(h[0] - 0.1 < p1 and h[1] + 0.1 > p0 and h[2] < 1.2 for h in holes): continue
            ctr = pt((p0 + p1) / 2, 0.68, 0.04)
            molding_rect(b, base_m, ctr, p1 - p0, 0.76, U, (0, 1, 0), N, prof(P_PANEL, 0.07, 0.035))
        run(1.2, 1.33, 0.07, "trim", P_RAIL)
    run(0, 0.18, 0.06, "trim", P_BASE)
    run(H - 0.3, H - 0.02, 0.16, "trim", P_CROWN)
    if cap:
        B(b, "cap", (mn[0], H - 0.01, mn[2]), (mx[0], H + 0.04, mx[2]), bevel=0)

def door_frame(b, gap_a, gap_b, y0, y1, plane, axis, inner_sign):
    """Moulded casing with a pediment around a doorway on the room side."""
    fw = 0.2
    if axis == "z":
        molding_rect(b, "trim", ((gap_a + gap_b) / 2, (y0 + y1 + fw) / 2, plane), gap_b - gap_a + 2 * fw, y1 - y0 + fw, (1, 0, 0), (0, 1, 0), (0, 0, inner_sign), prof(P_FRAME, fw, 0.08))
        cx = (gap_a + gap_b) / 2
        molding_line(b, "trim", (gap_a - fw - 0.1, y1 + fw, plane), (gap_b + fw + 0.1, y1 + fw, plane), (0, 0, inner_sign), prof(P_CROWN, 0.12, 0.2))
        lathe(b, "trim", (cx, y1 + fw + 0.2, plane + inner_sign * 0.06), [(0.0, 0), (0.09, 0), (0.12, 0.05), (0.06, 0.14), (0.03, 0.2), (0.0, 0.24)], 12)
    else:
        molding_rect(b, "trim", (plane, (y0 + y1 + fw) / 2, (gap_a + gap_b) / 2), gap_b - gap_a + 2 * fw, y1 - y0 + fw, (0, 0, 1), (0, 1, 0), (inner_sign, 0, 0), prof(P_FRAME, fw, 0.08))
        molding_line(b, "trim", (plane, y1 + fw, gap_a - fw - 0.1), (plane, y1 + fw, gap_b + fw + 0.1), (inner_sign, 0, 0), prof(P_CROWN, 0.12, 0.2))

def passage_visual(b, room, floor_m, paper):
    """The short corridor behind the exit doorway: dark, with a warm light pulling you onward."""
    for s in room["solids"]:
        if not s["id"].startswith("Passage"): continue
        c, sz = s["c"], s["s"]
        mn = [c[i] - sz[i] / 2 for i in range(3)]; mx = [c[i] + sz[i] / 2 for i in range(3)]
        B(b, floor_m if s["id"] == "Passage_Floor" else paper, mn, mx)
        if s["id"] != "Passage_Floor": B(b, "cap", (mn[0], H - 0.01, mn[2]), (mx[0], H + 0.04, mx[2]))

def bx(room, sid):
    s = next(x for x in room["solids"] + room["plates"] + room["levers"] + room["doors"] + room["lifts"] + room.get("crates", []) if x["id"] == sid)
    c, sz = s["c"], s["s"]
    return [c[i] - sz[i] / 2 for i in range(3)], [c[i] + sz[i] / 2 for i in range(3)]

# ============================================================== doors / mechanisms
def door_leaf_l(b, lw, h, t, handle_right, m="wood_red"):
    """Panelled door leaf in its own frame: x 0..lw, y 0..h, t thick, front facing +z.
    Rails and stiles with two raised fields per side, a lever handle with rose and keyhole plate, three hinge knuckles."""
    z = t / 2
    rbox(b, m, (0.01, 0, -z), (lw - 0.01, h - 0.02, z), 0.018, cuts=3)
    for py0, py1 in ((0.09 * h, 0.45 * h), (0.53 * h, 0.9 * h)):
        pw_, cy = lw - 0.24, (py0 + py1) / 2
        for sz in (1, -1):
            molding_rect(b, m, (lw / 2, cy, sz * z), pw_, py1 - py0, (1, 0, 0), (0, 1, 0), (0, 0, sz), prof(P_PANEL, 0.08, 0.035))
            zz = (z - 0.004, z + 0.02) if sz > 0 else (-z - 0.02, -z + 0.004)
            rbox(b, m, (lw / 2 - pw_ / 2 + 0.1, py0 + 0.1, zz[0]), (lw / 2 + pw_ / 2 - 0.1, py1 - 0.1, zz[1]), 0.014, cuts=3)
    hx = lw - 0.12 if handle_right else 0.12; ky = 0.4 * h; d = -1 if handle_right else 1
    for sz in (1, -1):
        zf = sz * z
        cyl(b, "brass", (hx, ky, zf + sz * 0.008), 0.034, 0.016, 12, axis="z")
        tube(b, "brass", bez((hx, ky, zf), (hx, ky, zf + sz * 0.06), (hx, ky, zf + sz * 0.07), (hx + d * 0.13, ky - 0.012, zf + sz * 0.07), 10),
             0.011, 6, scale=lambda f: 1 + 0.35 * f)
        sphere(b, "brass", (hx + d * 0.13, ky - 0.012, zf + sz * 0.07), 0.016, (1.2, 1, 1), 8, 6)
        rbox(b, "brass", (hx - 0.024, ky - 0.2, zf - 0.004 if sz > 0 else zf - 0.008), (hx + 0.024, ky - 0.08, zf + 0.008 if sz > 0 else zf + 0.004), 0.008, cuts=2)
        cyl(b, "black", (hx, ky - 0.125, zf + sz * 0.009), 0.007, 0.004, 4, axis="z")
        B(b, "black", c=(hx, ky - 0.142, zf + sz * 0.009), s=(0.006, 0.022, 0.004), bevel=0)
    ex = 0.0 if handle_right else lw
    for yy in (0.12 * h, 0.5 * h, 0.85 * h):
        lathe(b, "brass", (ex, yy - 0.07, z - 0.01), [(0.0, 0), (0.014, 0.002), (0.018, 0.012), (0.018, 0.128), (0.014, 0.138), (0.0, 0.14)], 8)

def build_door(scene, room, d):
    mn, mx = bx(room, d["id"])
    style = d["style"]; did = d["id"]
    along_x = (mx[0] - mn[0]) > (mx[2] - mn[2])
    if style == "double":
        if not d["by"]:
            return  # always-open doorway: just the frame (built with walls)
        w = (mx[0] - mn[0]) if along_x else (mx[2] - mn[2])
        y0, y1 = mn[1], mx[1]; h = y1 - y0
        t = ((mx[2] - mn[2]) if along_x else (mx[0] - mn[0])) - 0.1
        for side in (-1, 1):
            if along_x:
                hx = mn[0] if side < 0 else mx[0]; hz = (mn[2] + mx[2]) / 2
                pivot = (hx, y0, hz)
                x0 = hx if side < 0 else hx - w / 2
                def leaf(b, x0=x0, side=side, hz=hz): local(b, (x0, y0, hz), 0.0, lambda lb: door_leaf_l(lb, w / 2, h, t, side < 0))
            else:
                hz = mn[2] if side < 0 else mx[2]; hx = (mn[0] + mx[0]) / 2
                pivot = (hx, y0, hz)
                z0 = hz if side < 0 else hz - w / 2
                def leaf(b, z0=z0, side=side, hx=hx): local(b, (hx, y0, z0), -math.pi / 2, lambda lb: door_leaf_l(lb, w / 2, h, t, side < 0))
            part(scene, f"{did}__hinge{'L' if side < 0 else 'R'}", pivot, leaf)
    elif style == "lattice":
        # brass accordion gate, like an old service lift: folds toward the far post
        span = (mn[0], mx[0]) if along_x else (mn[2], mx[2])
        def pt(a, y): return (a, y, (mn[2] + mx[2]) / 2) if along_x else ((mn[0] + mx[0]) / 2, y, a)
        def gate(b):
            n = max(2, round((span[1] - span[0]) / 0.26)); rows = 5
            bw = (span[1] - span[0]) / n; rh = (mx[1] - mn[1] - 0.24) / rows
            for k in range(n + 1):
                lathe(b, "brass", pt(span[0] + k * bw, mn[1] + 0.06), [(0.02, 0), (0.016, 0.03), (0.016, mx[1] - mn[1] - 0.15), (0.02, mx[1] - mn[1] - 0.12)], 6)
            for k in range(n):
                for r in range(rows):
                    a0, a1 = span[0] + k * bw, span[0] + (k + 1) * bw; yb = mn[1] + 0.12 + r * rh
                    for sg, off in ((1, 0.012), (-1, -0.012)):  # the two scissor bars sit either side of the pins
                        p0, p1 = pt(a0, yb if sg > 0 else yb + rh), pt(a1, yb + rh if sg > 0 else yb)
                        p0 = (p0[0], p0[1], p0[2] + off) if along_x else (p0[0] + off, p0[1], p0[2])
                        p1 = (p1[0], p1[1], p1[2] + off) if along_x else (p1[0] + off, p1[1], p1[2])
                        tube(b, "brass", [p0, p1], 0.009, 3)
                    stud(b, "brass", pt((a0 + a1) / 2, yb + rh / 2), (0, 0, 1) if along_x else (1, 0, 0), 0.014)
            for yy in (mn[1] + 0.06, mx[1] - 0.06):
                tube(b, "brass", [pt(span[0] - 0.02, yy), pt(span[1] + 0.02, yy)], 0.022, 6)
            for a_ in (span[0], span[1]): sphere(b, "brass", pt(a_, mx[1] + 0.02), 0.04, (1, 1, 1), 8, 6)
        part(scene, f"{did}__fold", pt(span[1], mn[1]), gate)
        sb = Batch()  # fixed track the gate hangs from
        t0, t1 = pt(span[0], mx[1] + 0.06), pt(span[1], mx[1] + 0.06)
        rbox(sb, "iron", [min(t0[i], t1[i]) - 0.05 for i in range(3)], [max(t0[i], t1[i]) + 0.05 for i in range(3)], 0.015, cuts=2)
        sb.emit(scene, f"{did}_Track")
    elif style == "cellar":
        # ledged and braced plank door with iron strap hinges, hinged on its left post
        hz = (mn[2] + mx[2]) / 2; zf, zb = mx[2] - 0.06, mn[2] + 0.06
        def planks(b):
            n = 5; w = (mx[0] - mn[0]) / n
            rnd = random.Random(7)
            for k in range(n):
                plank(b, "wood_mid", (mn[0] + k * w + 0.004, mn[1], zb), (mn[0] + (k + 1) * w - 0.004, mx[1] - 0.03 - (k % 2) * 0.02 - rnd.uniform(0, 0.03), zf - 0.01), k, 0.008, 0.014)
            ledges = (0.3, 1.2, 2.0)
            for i, yy in enumerate(ledges):
                plank(b, "wood_dark", (mn[0] + 0.06, mn[1] + yy, zf - 0.012), (mx[0] - 0.06, mn[1] + yy + 0.13, zf + 0.018), 20 + i, 0.005, 0.01)
            for (ya, yb_) in ((ledges[0] + 0.13, ledges[1]), (ledges[1] + 0.13, ledges[2])):  # diagonal braces between the ledges
                L = math.hypot(mx[0] - mn[0] - 0.3, yb_ - ya); ang = math.atan2(yb_ - ya, mx[0] - mn[0] - 0.3)
                cxm, cym = (mn[0] + mx[0]) / 2, mn[1] + (ya + yb_) / 2
                plank(b, "wood_dark", (cxm - L / 2, cym - 0.055, zf - 0.012), (cxm + L / 2, cym + 0.055, zf + 0.014), 30, 0.004, 0.01, rot=(0, 0, -ang))
            for yy in ledges:  # strap hinges: tapered bars ending in a rounded tip, nailed through
                yc = mn[1] + yy + 0.065; x_end = mn[0] + (mx[0] - mn[0]) * 0.78
                pts = [(mn[0] - 0.03, yc - 0.04), (x_end - 0.08, yc - 0.022)] + \
                      [(x_end - 0.08 + math.cos(a) * 0.035, yc + math.sin(a) * 0.035) for a in [(-90 + 180 * k / 8) * math.pi / 180 for k in range(9)]] + \
                      [(x_end - 0.08, yc + 0.022), (mn[0] - 0.03, yc + 0.04)]
                prism(b, "iron", pts, zf + 0.018, zf + 0.027, "xy", 0.002)
                for k in range(6):
                    stud(b, "iron", (mn[0] + 0.05 + k * (x_end - mn[0] - 0.15) / 5, yc, zf + 0.029), (0, 0, 1), 0.014)
                cyl(b, "iron", (mn[0] - 0.02, yc - 0.06, zf + 0.0), 0.022, 0.12, 8)
            cyl(b, "iron", (mx[0] - 0.22, mn[1] + 1.07, zf + 0.025), 0.04, 0.014, 10, axis="z")
            torus(b, "iron", (mx[0] - 0.22, mn[1] + 0.98, zf + 0.04), 0.075, 0.012, "z", 16, 4)
            B(b, "iron", c=(mx[0] - 0.22, mn[1] + 1.05, zf + 0.04), s=(0.02, 0.04, 0.02), bevel=0.004)
        part(scene, f"{did}__hingeL", (mn[0], mn[1], hz), planks)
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
            cx = (mn[0] + mx[0]) / 2; h = mx[1] - mn[1]; w = mx[0] - mn[0]
            rbox(b, "steel", (mn[0] + 0.02, mn[1], mn[2] + 0.05), (mx[0] - 0.02, mx[1], mx[2]), 0.04, cuts=3)
            ez = mx[2]
            molding_rect(b, "steel", (cx, mn[1] + h / 2 + 0.05, ez), w - 0.14, h - 0.2, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_FRAME, 0.07, 0.03))
            rbox(b, "steel", (mn[0] + 0.12, mn[1] + 0.08, ez - 0.01), (mx[0] - 0.12, mn[1] + 0.5, ez + 0.02), 0.012, cuts=2)  # kick plate
            for k in range(8):  # hazard stripes on it, slanted
                x0 = mn[0] + 0.12 + k * (w - 0.24) / 8
                if k % 2 == 0:
                    prism(b, "hazard", [(x0, mn[1] + 0.12), (x0 + (w - 0.24) / 8, mn[1] + 0.12), (x0 + (w - 0.24) / 8 + 0.06, mn[1] + 0.46), (x0 + 0.06, mn[1] + 0.46)], ez + 0.02, ez + 0.023, "xy", 0)
            for x in (mn[0] + 0.07, mx[0] - 0.07):  # rivet rows down both stiles and across top and bottom
                for k in range(int(h / 0.2)): stud(b, "iron", (x, mn[1] + 0.1 + k * 0.2, ez + 0.003), (0, 0, 1), 0.016)
            for y in (mn[1] + 0.06, mx[1] - 0.06):
                for k in range(1, int(w / 0.2)): stud(b, "iron", (mn[0] + k * 0.2, y, ez + 0.003), (0, 0, 1), 0.016)
            py = mn[1] + min(2.5, 0.72 * h)
            torus(b, "steel", (cx, py, ez + 0.02), 0.2, 0.035, "z", 24, 6)
            cyl(b, "glass", (cx, py, ez + 0.01), 0.19, 0.012, 20, axis="z")
            for k in range(8):
                a = k * math.pi / 4; stud(b, "iron", (cx + math.cos(a) * 0.2, py + math.sin(a) * 0.2, ez + 0.055), (0, 0, 1), 0.015)
            wy = mn[1] + 1.5  # pressure wheel
            cyl(b, "steel", (cx, wy, ez + 0.05), 0.035, 0.1, 10, axis="z")
            torus(b, "iron", (cx, wy, ez + 0.1), 0.2, 0.022, "z", 24, 5)
            for k in range(4):
                a = k * math.pi / 2 + math.pi / 4
                tube(b, "iron", [(cx, wy, ez + 0.1), (cx + math.cos(a) * 0.19, wy + math.sin(a) * 0.19, ez + 0.1)], 0.012, 4)
            sphere(b, "iron", (cx, wy, ez + 0.11), 0.045, (1, 1, 0.6), 10, 6)
            B(b, "rune", c=(cx, min(mx[1] - 0.3, py + 0.4), ez + 0.012), s=(0.5, 0.08, 0.01))
        part(scene, f"{did}__slide", (mn[0], mn[1], mn[2]), slab)

def build_plate(scene, room, p, style):
    mn, mx = bx(room, p["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    w = mx[0] - mn[0]; dd = mx[2] - mn[2]; y = mn[1]
    def plate(b):
        if style == "marble":
            rbox(b, "brass", (mn[0], y, mn[2]), (mx[0], y + 0.035, mx[2]), 0.014, cuts=2)
            rbox(b, "marble", (mn[0] + 0.06, y + 0.01, mn[2] + 0.06), (mx[0] - 0.06, y + 0.046, mx[2] - 0.06), 0.012, cuts=2)
            torus(b, "rune", (cx, y + 0.047, cz), w * 0.24, 0.006, "y", 24, 3)
            for k in range(4):
                a = k * math.pi / 2
                prism(b, "rune", [(cx + math.cos(a) * w * 0.12, cz + math.sin(a) * w * 0.12), (cx + math.cos(a + 0.25) * w * 0.2, cz + math.sin(a + 0.25) * w * 0.2),
                                  (cx + math.cos(a) * w * 0.3, cz + math.sin(a) * w * 0.3), (cx + math.cos(a - 0.25) * w * 0.2, cz + math.sin(a - 0.25) * w * 0.2)], y + 0.045, y + 0.048, "xz", 0)
        elif style == "iron":
            B(b, "black", (mn[0] + 0.06, y, mn[2] + 0.06), (mx[0] - 0.06, y + 0.012, mx[2] - 0.06), bevel=0)
            band(b, "iron", (cx, y + 0.022, cz), w / 2 - 0.06, dd / 2 - 0.06, 0.02, "xz", 0.044, 0.05)
            for k in range(7):
                xx = mn[0] + 0.14 + k * (w - 0.28) / 6
                tube(b, "iron", [(xx, y + 0.026, mn[2] + 0.07), (xx, y + 0.026, mx[2] - 0.07)], 0.014, 4)
            tube(b, "iron", [(mn[0] + 0.07, y + 0.018, cz), (mx[0] - 0.07, y + 0.018, cz)], 0.012, 4)
            for xx in (mn[0] + 0.035, mx[0] - 0.035):
                for zz in (mn[2] + 0.035, mx[2] - 0.035): stud(b, "iron", (xx, y + 0.044, zz), (0, 1, 0), 0.016)
        elif style == "board":
            for k in range(3):
                z0 = mn[2] + 0.03 + k * (dd - 0.06) / 3
                plank(b, "wood_mid", (mn[0] + 0.03, y, z0 + 0.006), (mx[0] - 0.03, y + 0.034, z0 + (dd - 0.06) / 3 - 0.006), 50 + k, 0.003, 0.008)
                for xx in (mn[0] + 0.1, mx[0] - 0.1):
                    for dz in (0.05, (dd - 0.06) / 3 - 0.05): stud(b, "iron", (xx, y + 0.035, z0 + dz), (0, 1, 0), 0.01)
            band(b, "brass", (cx, y + 0.018, cz), w / 2 - 0.03, dd / 2 - 0.03, 0.02, "xz", 0.036, 0.02)
        elif style == "slab":
            rbox(b, "stone", (mn[0], y, mn[2]), (mx[0], y + 0.05, mx[2]), 0.025, cuts=5, noise=0.004)
            for a, s in (((cx - w * 0.3, cz), (cx + w * 0.3, cz)), ((cx, cz - w * 0.3), (cx, cz + w * 0.3))):
                tube(b, "rune", [(a[0], y + 0.051, a[1]), (s[0], y + 0.051, s[1])], 0.01, 3)
            torus(b, "rune", (cx, y + 0.051, cz), w * 0.18, 0.007, "y", 20, 3)
            for k in range(5):  # moss creeping in at the edges
                a = k * 1.3; sphere(b, "leaf", (cx + math.cos(a) * w * 0.47, y + 0.04, cz + math.sin(a) * dd * 0.47), 0.05, (1.4, 0.25, 1), 6, 3)
        elif style == "lab":
            cyl(b, "steel", (cx, y, cz), w * 0.5, 0.04, 28)
            lathe(b, "steel", (cx, y + 0.04, cz), [(w * 0.5, 0), (w * 0.48, 0.008), (0.0, 0.008)], 28)
            lathe(b, "plate_glow", (cx, y + 0.045, cz), [(w * 0.42, 0), (w * 0.46, 0), (w * 0.46, 0.006), (w * 0.42, 0.006)], 28)
            for k in range(12):
                a = k * math.pi / 6; stud(b, "iron", (cx + math.cos(a) * w * 0.485, y + 0.046, cz + math.sin(a) * w * 0.485), (0, 1, 0), 0.012)
    part(scene, p["id"], (cx, y, cz), plate)

def build_lever(scene, room, l):
    mn, mx = bx(room, l["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    wx = mx[0]  # mounted on the right wall
    sb = Batch()
    rbox(sb, "iron", (wx - 0.06, 0.9, cz - 0.25), (wx, 1.7, cz + 0.25), 0.025, cuts=3)
    for yy in (0.96, 1.64):
        for zz in (cz - 0.19, cz + 0.19): stud(sb, "iron", (wx - 0.062, yy, zz), (1, 0, 0), 0.018)
    # quadrant guide the handle travels along
    arc = [(0.34 * math.sin(a), 0.34 * math.cos(a)) for a in [math.radians(-50 + 100 * k / 12) for k in range(13)]]
    pts = [(cz + u * 1.08, 1.3 + v * 1.08) for u, v in arc] + [(cz + u * 0.82, 1.3 + v * 0.82) for u, v in reversed(arc)]
    bm = bmesh.new()  # the guide lies in the wall plane (z, y), extruded along x
    bot = [bm.verts.new((wx - 0.085, yy, zz)) for zz, yy in pts]; top = [bm.verts.new((wx - 0.06, yy, zz)) for zz, yy in pts]
    n = len(pts)
    for i in range(n): bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    bm.faces.new(bot); bm.faces.new(top); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.normal_update()
    sb.add("iron", bm, False)
    for a in (-50, 50):
        stud(sb, "hazard", (wx - 0.088, 1.3 + 0.32 * math.cos(math.radians(a)), cz + 0.32 * math.sin(math.radians(a))), (1, 0, 0), 0.02)
    cyl(sb, "iron", (wx - 0.12, 1.3, cz), 0.065, 0.12, 12, axis="x")
    cyl(sb, "iron", (wx - 0.19, 1.3, cz), 0.03, 0.03, 3, axis="x")  # hex bolt head
    sb.emit(scene, f"{l['id']}_Base")
    def handle(b):
        px = wx - 0.15
        cyl(b, "iron", (px, 1.3, cz), 0.05, 0.05, 12, axis="x")
        tube(b, "iron", [(px, 1.3, cz), (px, 1.5, cz), (px, 1.7, cz)], 0.022, 6, scale=lambda f: 1.25 - 0.4 * f)
        lathe(b, "brass", (px, 1.68, cz), [(0.022, 0), (0.026, 0.01), (0.026, 0.03), (0.02, 0.04)], 10)
        lathe(b, "wood_dark", (px, 1.72, cz), [(0.022, 0), (0.03, 0.03), (0.034, 0.09), (0.03, 0.15), (0.024, 0.18), (0.012, 0.195), (0.0, 0.2)], 12)
    part(scene, f"{l['id']}__pivot", (wx - 0.12, 1.3, cz), handle)
    light(scene, "warm", (wx - 0.4, 2.1, cz), 1.5, 3, (1.0, 0.5, 0.2))

def slat_box(b, mn, mx, m="wood_mid", post="wood_dark", seed=0, brace=True):
    """Slatted crate: chamfered corner posts, gapped and slightly warped side boards nailed on, diagonal braces, a closed lid you can stand on."""
    n = 4; h = mx[1] - mn[1] - 0.06; t = 0.024
    B(b, "black", (mn[0] + 0.05, mn[1] + 0.02, mn[2] + 0.05), (mx[0] - 0.05, mx[1] - 0.04, mx[2] - 0.05), bevel=0)  # dark inside seen through the gaps
    for k in range(n):
        y0 = mn[1] + 0.03 + k * h / n; y1 = y0 + h / n - 0.035
        for i, (lo, hi) in enumerate((((mn[0] + 0.07, y0, mx[2] - 0.02 - t), (mx[0] - 0.07, y1, mx[2] - 0.02)),
                                      ((mn[0] + 0.07, y0, mn[2] + 0.02), (mx[0] - 0.07, y1, mn[2] + 0.02 + t)),
                                      ((mx[0] - 0.02 - t, y0, mn[2] + 0.07), (mx[0] - 0.02, y1, mx[2] - 0.07)),
                                      ((mn[0] + 0.02, y0, mn[2] + 0.07), (mn[0] + 0.02 + t, y1, mx[2] - 0.07)))):
            plank(b, m, lo, hi, seed * 31 + k * 4 + i, 0.006, 0.008)
            yc = (y0 + y1) / 2
            if i < 2:
                zz = hi[2] + 0.001 if i == 0 else lo[2] - 0.001
                for xx in (mn[0] + 0.04, mx[0] - 0.04): stud(b, "iron", (xx, yc, zz), (0, 0, 1), 0.01)
            else:
                xx = hi[0] + 0.001 if i == 2 else lo[0] - 0.001
                for zz in (mn[2] + 0.04, mx[2] - 0.04): stud(b, "iron", (xx, yc, zz), (1, 0, 0), 0.01)
    for x in (mn[0], mx[0] - 0.08):
        for z in (mn[2], mx[2] - 0.08): plank(b, post, (x, mn[1], z), (x + 0.08, mx[1] - 0.04, z + 0.08), seed + int(x * 10 + z * 3), 0.003, 0.012)
    if brace:
        L = math.hypot(mx[0] - mn[0] - 0.16, h - 0.04); ang = math.atan2(h - 0.04, mx[0] - mn[0] - 0.16)
        cy = mn[1] + 0.03 + h / 2
        for zf in (mx[2] - 0.02, mn[2] + 0.02 - 0.02):
            plank(b, post, ((mn[0] + mx[0]) / 2 - L / 2, cy - 0.035, zf), ((mn[0] + mx[0]) / 2 + L / 2, cy + 0.035, zf + 0.02), seed + 9, 0.003, 0.008, rot=(0, 0, ang))
    for k in range(3):
        z0 = mn[2] + k * (mx[2] - mn[2]) / 3
        plank(b, m, (mn[0], mx[1] - 0.04, z0 + 0.006), (mx[0], mx[1], z0 + (mx[2] - mn[2]) / 3 - 0.006), seed * 7 + 40 + k, 0.003, 0.008)
        for xx in (mn[0] + 0.04, mx[0] - 0.04): stud(b, "iron", (xx, mx[1] + 0.001, z0 + (mx[2] - mn[2]) / 6), (0, 1, 0), 0.011)

def build_crate(scene, room, c):
    mn, mx = bx(room, c["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    sx, sz = mx[0] - mn[0], mx[2] - mn[2]
    style = c["style"]
    def body(b):
        if style == "trolley":  # library book trolley: turned posts, galleried shelves, brass push bar, swivel castors
            y0 = mn[1] + 0.16; ht = mx[1] - 0.05 - y0
            rbox(b, "wood_dark", (mn[0], mx[1] - 0.05, mn[2]), mx, 0.018, cuts=3)
            for yy in (y0, y0 + 0.36):
                rbox(b, "wood_dark", (mn[0] + 0.02, yy, mn[2] + 0.02), (mx[0] - 0.02, yy + 0.035, mx[2] - 0.02), 0.012, cuts=2)
                book_row(b, mn[0] + 0.08, mx[0] - 0.08, yy + 0.035, cz, sz - 0.15, along="x", seed=int(yy * 10))
            for x in (mn[0] + 0.04, mx[0] - 0.04):
                for z in (mn[2] + 0.04, mx[2] - 0.04):
                    lathe(b, "wood_dark", (x, y0 - 0.02, z), [(0.03, 0), (0.032, 0.02), (0.022, 0.05), (0.02, ht * 0.28), (0.028, ht * 0.33), (0.02, ht * 0.38),
                                                            (0.019, ht * 0.68), (0.027, ht * 0.73), (0.02, ht * 0.78), (0.022, ht - 0.02), (0.03, ht + 0.02)], 10)
            for z in (mn[2] + 0.035, mx[2] - 0.035):  # brass gallery rails along the long sides
                for yy in (y0 + 0.2, mx[1] - 0.14):
                    tube(b, "brass", [(mn[0] + 0.04, yy, z), (mx[0] - 0.04, yy, z)], 0.007, 4)
            tube(b, "brass", [(mx[0] - 0.01, mx[1] - 0.1, mn[2] + 0.1), (mx[0] + 0.025, mx[1] - 0.1, mn[2] + 0.12), (mx[0] + 0.025, mx[1] - 0.1, mx[2] - 0.12), (mx[0] - 0.01, mx[1] - 0.1, mx[2] - 0.1)], 0.013, 6)
            for x in (mn[0] + 0.1, mx[0] - 0.1):
                for z in (mn[2] + 0.1, mx[2] - 0.1): castor(b, "brass", x, mn[1], z, 0.05, "x")
        elif style == "potting":  # gardener's slatted crate with rope handles
            slat_box(b, mn, mx, seed=3)
            for x in (mn[0] - 0.005, mx[0] + 0.005):
                tube(b, "rope", [(x, mx[1] - 0.2, cz - 0.14), (x + (0.06 if x > cx else -0.06), mx[1] - 0.26, cz - 0.07), (x + (0.07 if x > cx else -0.07), mx[1] - 0.28, cz),
                                 (x + (0.06 if x > cx else -0.06), mx[1] - 0.26, cz + 0.07), (x, mx[1] - 0.2, cz + 0.14)], 0.014, 5)
            B(b, "black", c=(cx, mx[1] + 0.002, cz), s=(sx - 0.3, 0.003, 0.08), bevel=0)  # stencilled mark
        elif style == "crate":  # spare-parts crate with bent iron corner brackets
            slat_box(b, mn, mx, seed=8)
            for x, sxn in ((mn[0] - 0.006, 1), (mx[0] + 0.006, -1)):
                for z, szn in ((mn[2] - 0.006, 1), (mx[2] + 0.006, -1)):
                    for y in (mn[1] + 0.005, mx[1] - 0.125):
                        x0, x1 = sorted((x, x + sxn * 0.13)); z0, z1 = sorted((z, z + szn * 0.13))
                        rbox(b, "iron", (x0, y, min(z, z + szn * 0.012)), (x1, y + 0.12, max(z, z + szn * 0.012)), 0.004, cuts=2)
                        rbox(b, "iron", (min(x, x + sxn * 0.012), y, z0), (max(x, x + sxn * 0.012), y + 0.12, z1), 0.004, cuts=2)
                        stud(b, "iron", (x + sxn * 0.08, y + 0.06, z - szn * 0.002), (0, 0, 1), 0.012)
                        stud(b, "iron", (x - sxn * 0.002, y + 0.06, z + szn * 0.08), (1, 0, 0), 0.012)
            for x in (mn[0] - 0.008, mx[0] + 0.008):  # rope grab handles
                torus(b, "rope", (x, mx[1] - 0.28, cz), 0.07, 0.013, "x", 12, 4)
        elif style == "trunk":  # steamer trunk: leather over wood, wooden ribs, straps, brass corners; flat lid so the top is where you stand
            seam = mx[1] - 0.2
            rbox(b, "leather", mn, (mx[0], seam, mx[2]), 0.035, cuts=5)
            rbox(b, "leather", (mn[0] - 0.012, seam, mn[2] - 0.012), (mx[0] + 0.012, mx[1], mx[2] + 0.012), 0.045, cuts=5, puff=0.006)
            band(b, "wood_mid", (cx, seam - 0.035, cz), sx / 2, sz / 2, 0.035, "xz", 0.05, 0.012)
            band(b, "wood_mid", (cx, mn[1] + 0.06, cz), sx / 2, sz / 2, 0.035, "xz", 0.05, 0.012)
            band(b, "wood_mid", (cx, seam + 0.03, cz), sx / 2 + 0.012, sz / 2 + 0.012, 0.045, "xz", 0.04, 0.012)
            for x in (mn[0] + 0.32, mx[0] - 0.32):
                band(b, "strap", (x, (mn[1] + mx[1]) / 2, cz), (mx[1] - mn[1]) / 2, sz / 2 + 0.012, 0.05, "yz", 0.06, 0.016)
                rbox(b, "brass", (x - 0.04, seam - 0.16, mx[2] + 0.022), (x + 0.04, seam - 0.08, mx[2] + 0.036), 0.006, cuts=2)  # buckle
            for x in (mn[0], mx[0]):
                for y in (mn[1], mx[1]):
                    for z in (mn[2], mx[2]):
                        sxn, syn, szn = (1 if x == mn[0] else -1), (1 if y == mn[1] else -1), (1 if z == mn[2] else -1)
                        lo = (x - sxn * 0.018, y - syn * 0.012, z - szn * 0.018); hi = (x + sxn * 0.09, y + syn * 0.09, z + szn * 0.09)
                        rbox(b, "brass", [min(lo[i], hi[i]) for i in range(3)], [max(lo[i], hi[i]) for i in range(3)], 0.03, cuts=3)
            rbox(b, "brass", (cx - 0.07, seam - 0.12, mx[2] + 0.01), (cx + 0.07, seam + 0.08, mx[2] + 0.03), 0.01, cuts=2)  # lock and hasp
            cyl(b, "black", (cx, seam - 0.05, mx[2] + 0.031), 0.01, 0.004, 4, axis="z")
            for k in range(1, 12): stud(b, "brass", (mn[0] + k * sx / 12, seam + 0.1, mx[2] + 0.013), (0, 0, 1), 0.01)
            for x in (mn[0] - 0.014, mx[0] + 0.014):  # leather carrying handles
                o = -0.05 if x < cx else 0.05
                tube(b, "strap", bez((x, seam - 0.12, cz - 0.15), (x + o, seam - 0.08, cz - 0.1), (x + o, seam - 0.08, cz + 0.1), (x, seam - 0.12, cz + 0.15), 10), 0.016, 5, scale=lambda f: 1.0)
                for zz in (cz - 0.15, cz + 0.15): rbox(b, "brass", (x - 0.008, seam - 0.16, zz - 0.03), (x + 0.008, seam - 0.08, zz + 0.03), 0.005, cuts=2)
        elif style == "weight":  # cast-iron clock counterweight: pitted casting, brass bands, lifting eye
            rbox(b, "iron", mn, mx, 0.07, cuts=8, noise=0.004, seed=5)
            for y in (mn[1] + 0.18, mx[1] - 0.18): band(b, "brass", (cx, y, cz), sx / 2, sz / 2, 0.07, "xz", 0.06, 0.012)
            lathe(b, "iron", (cx, mx[1] - 0.01, cz), [(0.12, 0), (0.1, 0.03), (0.05, 0.05), (0.04, 0.07)], 12)
            torus(b, "iron", (cx, mx[1] + 0.13, cz), 0.08, 0.024, "z", 16, 6)
            for zz in (mx[2] + 0.006, mn[2] - 0.006):
                rbox(b, "brass", (cx - 0.16, (mn[1] + mx[1]) / 2 - 0.09, min(zz, zz + (0.012 if zz > cz else -0.012))), (cx + 0.16, (mn[1] + mx[1]) / 2 + 0.09, max(zz, zz + (0.012 if zz > cz else -0.012))), 0.008, cuts=2)
                for dx in (-0.12, 0.12):
                    for dy in (-0.055, 0.055): stud(b, "iron", (cx + dx, (mn[1] + mx[1]) / 2 + dy, zz + (0.014 if zz > cz else -0.014)), (0, 0, 1), 0.012)
        elif style == "cart":  # lab cart: tubular frame, three trays, flasks and a coil of copper wire on the middle one
            ymid, ylow = mn[1] + 0.48, mn[1] + 0.17
            rbox(b, "steel", (mn[0], mx[1] - 0.06, mn[2]), mx, 0.02, cuts=3)
            for yy in (ymid, ylow):
                rbox(b, "steel", (mn[0] + 0.03, yy, mn[2] + 0.03), (mx[0] - 0.03, yy + 0.03, mx[2] - 0.03), 0.01, cuts=2)
                tube(b, "steel", rrect_pts((cx, yy + 0.05, cz), sx / 2 - 0.04, sz / 2 - 0.04, 0.04, "xz", 4), 0.008, 4, closed=True)
            for x in (mn[0] + 0.04, mx[0] - 0.04):
                for z in (mn[2] + 0.04, mx[2] - 0.04): tube(b, "steel", [(x, mn[1] + 0.13, z), (x, mx[1] - 0.06, z)], 0.02, 6)
            for k in range(6):
                x0 = mn[0] + k * sx / 6
                if k % 2 == 0: B(b, "hazard", (x0, mx[1] - 0.05, mx[2] + 0.0), (x0 + sx / 6, mx[1] - 0.012, mx[2] + 0.004), bevel=0)
            for i, (fx, fz) in enumerate(((cx - 0.22, cz - 0.1), (cx - 0.05, cz + 0.12), (cx + 0.1, cz - 0.12))):
                hgt = 0.2 + 0.03 * i
                lathe(b, "glass", (fx, ymid + 0.03, fz), [(0.0, 0), (0.06, 0), (0.065, 0.03), (0.05, hgt * 0.55), (0.02, hgt * 0.7), (0.018, hgt), (0.022, hgt + 0.01)], 10)
                lathe(b, "goo", (fx, ymid + 0.032, fz), [(0.0, 0), (0.055, 0), (0.058, 0.03), (0.045, hgt * 0.4), (0.0, hgt * 0.4)], 10)
            helix(b, "copper", (cx + 0.24, ymid + 0.04, cz + 0.1), 0.07, 0.008, 0.12, 6, 12)
            for x in (mn[0] + 0.1, mx[0] - 0.1):
                for z in (mn[2] + 0.1, mx[2] - 0.1): castor(b, "iron", x, mn[1], z, 0.05, "x")
    part(scene, f"{c['id']}__crate", (cx, mn[1], cz), body)

def build_lift(scene, room, lf):
    mn, mx = bx(room, lf["id"])
    cx, cz = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    sx, sz = mx[0] - mn[0], mx[2] - mn[2]
    def platform(b):
        for k in range(5):
            x0 = mn[0] + 0.03 + k * (sx - 0.06) / 5
            plank(b, "wood_mid", (x0 + 0.006, mx[1] - 0.04, mn[2] + 0.03), (x0 + (sx - 0.06) / 5 - 0.006, mx[1], mx[2] - 0.03), 60 + k, 0.004, 0.008)
            for zz in (mn[2] + 0.08, mx[2] - 0.08): stud(b, "iron", (x0 + (sx - 0.06) / 10, mx[1] + 0.001, zz), (0, 1, 0), 0.011)
        rbox(b, "iron", (mn[0] + 0.03, mn[1], mn[2] + 0.03), (mx[0] - 0.03, mx[1] - 0.04, mx[2] - 0.03), 0.02, cuts=2)
        band(b, "iron", (cx, mx[1] - 0.05, cz), sx / 2 - 0.02, sz / 2 - 0.02, 0.03, "xz", 0.1, 0.02)
        for xx in (mn[0] + 0.06, mx[0] - 0.06):
            for zz in (mn[2] + 0.06, mx[2] - 0.06):
                cyl(b, "iron", (xx, mx[1], zz), 0.03, 0.05, 8)
                for k in range(int(2.15 / 0.05)):  # chain up to the crossbar: alternating links
                    torus(b, "iron", (xx, mx[1] + 0.07 + k * 0.05, zz), 0.03, 0.007, "x" if k % 2 else "z", 5, 2)
        rbox(b, "iron", (mn[0], mx[1] + 2.15, cz - 0.05), (mx[0], mx[1] + 2.27, cz + 0.05), 0.02, cuts=2)
        for xx in (mn[0] + 0.06, mx[0] - 0.06):
            for zz in (mn[2] + 0.06, mx[2] - 0.06):
                tube(b, "iron", [(xx, mx[1] + 2.17, zz), (xx, mx[1] + 2.21, (zz + cz) / 2), (xx, mx[1] + 2.21, cz)], 0.01, 3)
        torus(b, "iron", (cx, mx[1] + 2.4, cz), 0.1, 0.02, "z", 16, 4)
    part(scene, f"{lf['id']}__lift", (cx, mx[1], cz), platform)
    # fixed rails up the shaft
    sb = Batch()
    for xx in (mn[0] - 0.08, mx[0] + 0.08):
        for z0, z1 in ((mn[2] - 0.05, mn[2] + 0.1), (mx[2] - 0.1, mx[2] + 0.05)):
            rbox(sb, "iron", (xx - 0.05, 0, z0), (xx + 0.05, H, z1), 0.012, cuts=2)
            for k in range(int(H / 0.5)): stud(sb, "iron", (xx + (0.051 if xx > cx else -0.051), 0.25 + k * 0.5, (z0 + z1) / 2), (1, 0, 0), 0.014)
    cyl(sb, "iron", (cx, H - 0.2, cz), 0.18, 0.2, 16, axis="x")
    torus(sb, "iron", (cx, H - 0.2, cz), 0.16, 0.02, "x", 16, 4)
    sb.emit(scene, f"{lf['id']}_Rails")

# ============================================================== rooms
PLATE_STYLE = {"dining": "board", "conservatory": "slab", "attic": "board", "ballroom": "marble", "clocktower": "iron", "foyer": "marble", "corridor": "iron", "library": "board", "basement": "slab", "lab": "lab"}
ROOM_MATS = {  # floor, wall, wainscot
    "dining": ("floor_wood", "paper_red", "wood_dark"),
    "conservatory": ("flagstone", "brick", None),
    "attic": ("floor_wood", "attic_wall", None),
    "ballroom": ("floor_wood", "paper_violet", "wood_dark"),
    "clocktower": ("floor_wood", "brick", None),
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
    outdoors(b, room)
    # dark plinth under the floor: hides the garden below floor level from the camera, which sees past the open front
    w, d = room["size"]
    B(b, "black", (-w / 2 - 0.3, -16, -d / 2 - 0.3), (w / 2 + 0.3, -0.02, d / 2 - 0.05), bevel=0)
    # exit doorway casing
    ex = next(d for d in room["doors"] if d["id"] == "Door_Exit")
    mn, mx = bx(room, "Door_Exit")
    if (mx[0] - mn[0]) > (mx[2] - mn[2]): door_frame(b, mn[0], mx[0], mn[1], mx[1], mx[2], "z", 1)
    else: door_frame(b, mn[2], mx[2], mn[1], mx[1], mn[0], "x", -1)
    # warm light at the end of the passage, pulling players onward
    e = room["exit"]["c"]
    light(scene, "warm", (e[0], e[1] + 1.4, e[2]), 6, 5, (1.0, 0.75, 0.45))

# ============================================================== the world outside the windows
# Every room looks out on its own small 3D scene (garden, graveyard, rooftops...), so the view shifts with the camera
# instead of reading as a picture glued behind the glass. A recipe is written in wall space: u runs along the wall,
# s is the distance out from its outer face; Out maps that onto the back wall (z) or the left wall (x).
class Out:
    def __init__(self, b, room, side):
        self.b, self.side, self.r = b, side, random.Random(sum(map(ord, room["id"] + side)))  # stable across builds
        w, d = room["size"]
        self.face = (-d / 2 - 0.3) if side == "back" else (-w / 2 - 0.3)
        self.span = w if side == "back" else d
        ex = room["exit"]["c"]
        on_wall = (ex[2] < -d / 2) if side == "back" else (ex[0] < -w / 2)
        self.exit_u = (ex[0] if side == "back" else ex[2]) if on_wall else None
        # nothing may stand in front of the room's open front edge, where the camera would see it in the void
        # the left-wall views look back and down at a steep angle, so their ground runs far toward the back
        self.u_lo, self.u_hi = (-self.span / 2 - 8, self.span / 2 + 8) if side == "back" else (-60, self.span / 2 - 0.4)
        # the camera looks in from the front-right, so past the left wall it sees a wedge that widens with distance;
        # anything out there must sit behind the line from the camera past the room's front-left corner
        cam = room["cam"]["pos"]
        self.k = (cam[2] - d / 2) / (cam[0] + w / 2 + 0.3) if side == "left" else 0.0
    def uhi(self, s): return self.u_hi if self.side == "back" else min(self.u_hi, self.span / 2 - 0.3 - self.k * s)
    def ok(self, u, s, r=0.0): return u + r <= self.uhi(s)
    def u(self, a, b, s=None):
        """random spot along the wall; on the left wall, at distance s, inside the visible wedge"""
        if self.side == "left" and s is not None: return self.uhi(s) - self.r.uniform(0.5, b - a)
        return self.r.uniform(max(self.u_lo, a), min(self.u_hi, b))
    def p(self, u, s, y):
        return (u, y, self.face - s) if self.side == "back" else (self.face - s, y, u)
    def free(self, u, s, pad=1.0):
        """keep clear of the exit passage that runs out through this wall"""
        return self.exit_u is None or s > 4.5 or abs(u - self.exit_u) > 1.6 + pad
    def box(self, m, u0, u1, s0, s1, y0, y1, bevel=None):
        if self.side == "left":
            if s1 - s0 > 1.5:  # long slabs go out in strips that narrow with the camera wedge
                k = int(math.ceil((s1 - s0) / 1.0))
                for i in range(k): self.box(m, u0, u1, s0 + (s1 - s0) * i / k, s0 + (s1 - s0) * (i + 1) / k, y0, y1, bevel)
                return
            u1 = min(u1, self.uhi(max(s0, s1)))
            if u1 <= u0: return
        a, c = self.p(u0, s0, y0), self.p(u1, s1, y1)
        B(self.b, m, [min(a[i], c[i]) for i in range(3)], [max(a[i], c[i]) for i in range(3)], bevel=bevel)
    def rounded(self, m, u0, u1, s0, s1, y0, y1, r=0.05, puff=0.0):
        if u1 > self.uhi(max(s0, s1)): return
        a, c = self.p(u0, s0, y0), self.p(u1, s1, y1)
        rbox(self.b, m, [min(a[i], c[i]) for i in range(3)], [max(a[i], c[i]) for i in range(3)], r, 4, puff)
    def ground(self, m, y, s1=15, extra=8):
        u0 = self.u_lo if self.side == "left" else max(self.u_lo, -self.span / 2 - extra)
        self.box(m, u0, min(self.u_hi, self.span / 2 + extra), 0.0, s1, y - 0.3, y)

def o_tree(o, u, s, y, h, depth=3):
    """Bare, crooked tree: tapered branches that fork and wander."""
    if not o.ok(u, s, h * 0.45): return
    r = o.r
    def branch(p, d, length, rad, lvl):
        pts, cur, dv = [p], Vector(p), Vector(d).normalized()
        for _ in range(4):
            dv = (dv + Vector((r.uniform(-.4, .4), r.uniform(-.05, .3), r.uniform(-.4, .4)))).normalized()
            cur = cur + dv * length / 4; pts.append(tuple(cur))
        tube(o.b, "bark", pts, rad, 5 if lvl else 4, scale=lambda f: 1 - 0.7 * f)
        if lvl:
            for _ in range(r.randint(2, 3)):
                i = r.randint(2, 4)
                nd = dv + Vector((r.uniform(-1.2, 1.2), r.uniform(0.1, 0.8), r.uniform(-1.2, 1.2)))
                branch(pts[i], nd, length * r.uniform(0.5, 0.72), rad * (1 - 0.7 * i / 4) * 0.85, lvl - 1)
    branch(o.p(u, s, y - 0.2), (r.uniform(-.15, .15), 1, r.uniform(-.15, .15)), h * 0.5, max(0.05, h * 0.035), depth)

def o_bush(o, u, s, y, rad, m="hedge"):
    if not o.ok(u, s, rad * 1.4): return
    for _ in range(5):
        du, ds, dy = o.r.uniform(-rad, rad) * 0.7, o.r.uniform(-rad, rad) * 0.7, o.r.uniform(0, rad * 0.6)
        q = rad * o.r.uniform(0.55, 0.85)
        sphere(o.b, m, o.p(u + du, s + ds, y + q * 0.7 + dy), q, (1, 0.8, 1), 7, 5)

def o_cone(o, u, s, y, h, rad):
    """clipped topiary on a stone pot"""
    if not o.ok(u, s, rad): return
    lathe(o.b, "stone_out", o.p(u, s, y), [(rad * 0.7, 0), (rad * 0.8, 0.3), (rad * 0.9, 0.42), (0, 0.42)], 12)
    lathe(o.b, "hedge", o.p(u, s, y + 0.4), [(0, 0), (rad, 0.15), (rad * 0.85, h * 0.4), (rad * 0.45, h * 0.8), (0.0, h)], 14)

def o_lamp(o, u, s, y, h=2.6):
    if not o.ok(u, s, 0.2): return
    cyl(o.b, "iron", o.p(u, s, y), 0.05, h, 8)
    lathe(o.b, "iron", o.p(u, s, y), [(0.14, 0), (0.12, 0.1), (0.06, 0.25), (0, 0.25)], 10)
    c = o.p(u, s, y + h + 0.18)
    B(o.b, "flame", c=c, s=(0.14, 0.24, 0.14), bevel=0)
    for du in (-0.08, 0.08):
        for ds in (-0.08, 0.08): cyl(o.b, "iron", o.p(u + du, s + ds, y + h + 0.04), 0.012, 0.3, 4)
    lathe(o.b, "iron", o.p(u, s, y + h + 0.32), [(0.13, 0), (0.06, 0.12), (0.0, 0.2)], 8)

def o_fence(o, u0, u1, s, y, h=1.6):
    n = int((u1 - u0) / 0.16)
    for k in range(n + 1):
        u = u0 + (u1 - u0) * k / n
        if not o.free(u, s, 0.2) or not o.ok(u, s): continue
        cyl(o.b, "iron", o.p(u, s, y), 0.014, h, 5)
        lathe(o.b, "iron", o.p(u, s, y + h), [(0.03, 0), (0.0, 0.12)], 5)
    for yy in (0.25, h - 0.15): o.box("iron", u0, u1, s - 0.02, s + 0.02, y + yy, y + yy + 0.035, bevel=0)

def o_stone_wall(o, u0, u1, s, y, h=0.9):
    o.box("brick", u0, u1, s, s + 0.4, y, y + h, bevel=0)
    o.box("stone_out", u0 - 0.05, u1 + 0.05, s - 0.05, s + 0.45, y + h, y + h + 0.1, bevel=0.02)

def o_grave(o, u, s, y):
    if not o.ok(u, s, 0.4): return
    r = o.r
    if r.random() < 0.35:  # cross
        o.box("stone_out", u - 0.05, u + 0.05, s - 0.05, s + 0.05, y, y + 0.95, bevel=0.01)
        o.box("stone_out", u - 0.25, u + 0.25, s - 0.05, s + 0.05, y + 0.6, y + 0.7, bevel=0.01)
    else:
        w, h = r.uniform(0.45, 0.6), r.uniform(0.6, 0.9)
        o.rounded("stone_out", u - w / 2, u + w / 2, s - 0.07, s + 0.07, y - 0.1, y + h, r=w * 0.45)
    o.box("soil", u - 0.35, u + 0.35, s + 0.15, s + 1.4, y - 0.1, y + 0.06, bevel=0)

def o_fountain(o, u, s, y):
    if not o.ok(u, s, 1.4): return
    lathe(o.b, "stone_out", o.p(u, s, y), [(1.3, 0), (1.35, 0.4), (1.2, 0.45), (1.15, 0.12), (0, 0.12)], 24)
    lathe(o.b, "stone_out", o.p(u, s, y), [(0.2, 0), (0.15, 0.8), (0.6, 0.95), (0.62, 1.05), (0.12, 1.05), (0.1, 1.6), (0.18, 1.75), (0, 1.9)], 16)
    lathe(o.b, "lake", o.p(u, s, y + 0.32), [(1.15, 0), (0, 0.001)], 24)

def o_baluster_row(o, u0, u1, s, y):
    u1 = min(u1, o.uhi(s + 0.15) - 0.1)
    if u1 <= u0: return
    n = int((u1 - u0) / 0.28)
    for k in range(n + 1):
        u = u0 + (u1 - u0) * k / n
        lathe(o.b, "stone_out", o.p(u, s, y + 0.12), [(0.06, 0), (0.09, 0.15), (0.05, 0.35), (0.07, 0.6), (0.05, 0.72)], 10)
    o.box("stone_out", u0 - 0.1, u1 + 0.1, s - 0.14, s + 0.14, y, y + 0.12, bevel=0.01)
    o.box("stone_out", u0 - 0.1, u1 + 0.1, s - 0.15, s + 0.15, y + 0.84, y + 0.98, bevel=0.02)

def o_urn(o, u, s, y):
    if not o.ok(u, s, 0.4): return
    o.box("stone_out", u - 0.3, u + 0.3, s - 0.3, s + 0.3, y, y + 0.9, bevel=0.02)
    lathe(o.b, "stone_out", o.p(u, s, y + 0.9), [(0.15, 0), (0.1, 0.1), (0.32, 0.35), (0.36, 0.55), (0.3, 0.6), (0, 0.6)], 14)

def o_chimney(o, u, s, y, h):
    if not o.ok(u, s, 0.5): return
    o.box("brick", u - 0.4, u + 0.4, s - 0.3, s + 0.3, y, y + h, bevel=0)
    o.box("stone_out", u - 0.47, u + 0.47, s - 0.37, s + 0.37, y + h, y + h + 0.12, bevel=0.01)
    for du in (-0.18, 0.18): cyl(o.b, "terracotta", o.p(u + du, s, y + h + 0.12), 0.09, 0.35, 8)

def o_roof(o, s0, s1, y0, y1, u0, u1):
    """slate roof stepping down in overlapping rows, with a gutter on the eave"""
    rows = max(2, int((s1 - s0) / 0.28))
    for k in range(rows):
        a = k / rows; ss = s0 + (s1 - s0) * a; yy = y0 + (y1 - y0) * a
        o.box("slate", u0, u1, ss, ss + (s1 - s0) / rows + 0.06, yy - 0.05, yy + 0.02, bevel=0)
    o.box("iron", u0, u1, s1, s1 + 0.14, y1 - 0.14, y1 - 0.02, bevel=0)

def o_house(o, u, s, y, w, h):
    if not o.ok(u, s, w): return
    o.box("stone_out", u - w / 2, u + w / 2, s - w * 0.4, s + w * 0.4, y, y + h, bevel=0)
    for k in range(4):
        t = 0.08 + k * 0.06
        o.box("slate", u - w / 2 - 0.1 + k * w * 0.12, u + w / 2 + 0.1 - k * w * 0.12, s - w * 0.45, s + w * 0.45, y + h + k * 0.25, y + h + k * 0.25 + 0.25, bevel=0)
    for k in range(2):
        if o.r.random() < 0.7:
            uu = u - w / 4 + k * w / 2
            o.box("bulb_win", uu - 0.12, uu + 0.12, s - w * 0.41, s - w * 0.4, y + h * 0.4, y + h * 0.4 + 0.3, bevel=0)

def o_crowns(o, n, s0, s1, ytop, size):
    """a distant wood seen from above: dark rounded crowns"""
    for _ in range(n):
        s = o.r.uniform(s0, s1); u = o.u(-o.span / 2 - 6, o.span / 2 + 6, s); rr = size * o.r.uniform(0.7, 1.3)
        if not o.ok(u, s, rr): continue
        sphere(o.b, "hedge", o.p(u, s, ytop - rr * 0.6 + o.r.uniform(-0.6, 0.3)), rr, (1, 0.75, 1), 9, 6)

def o_scatter(o, n, s0=2.0, s1=12.0, y=0.0):
    """loose clumps of shrub, stones and leaf piles so the lawn is never an empty plane"""
    for _ in range(n):
        s = o.r.uniform(s0, s1); u = o.u(-o.span / 2 - 4, o.span / 2 + 4, s)
        if not o.free(u, s): continue
        k = o.r.random()
        if k < 0.55: o_bush(o, u, s, y, o.r.uniform(0.25, 0.55))
        elif not o.ok(u, s, 0.6): continue
        elif k < 0.8: sphere(o.b, "stone_out", o.p(u, s, y + 0.02), o.r.uniform(0.1, 0.25), (1.4, 0.5, 1), 8, 5)
        else: sphere(o.b, "soil", o.p(u, s, y), o.r.uniform(0.3, 0.6), (1.5, 0.25, 1), 8, 5)

def out_foyer(o):
    o.ground("grass", -0.05)
    o_scatter(o, 18)
    o.box("gravel", -1.8, 1.8, 0, 14, -0.3, -0.02)  # the drive leads off from the front door passage
    for u in (-2.8, 2.8): o_lamp(o, u, 2.2, 0)
    for u, s in ((-5.2, 1.0), (-3.6, 1.2), (4.0, 1.1), (5.6, 1.4)): o_bush(o, u, s, 0, 0.6)
    o_fence(o, -11, -2.2, 7, 0); o_fence(o, 2.2, 11, 7, 0)
    for u, s, h in ((-6.4, 3.4, 5.5), (6.2, 4.6, 6.0), (-2.6, 10, 6.5), (3.4, 11, 5.0)): o_tree(o, u, s, 0, h)

def out_corridor(o):
    o.ground("grass", -0.05)
    o_scatter(o, 22, 1.0)
    for u in (-4.8, -0.1, 4.3, 8.4): o_cone(o, u, 1.3, 0, 1.7, 0.42)
    o_stone_wall(o, -14, 14, 3.6, 0)
    o_lamp(o, -2.6, 2.6, 0)
    for u, s, h in ((-8, 6, 5.5), (-3.5, 7.5, 6.5), (1.5, 5.8, 5.0), (6.5, 7, 6.0)): o_tree(o, u, s, 0, h)

def out_dining(o):
    o.ground("flagstone", -0.05, 9)
    o.ground("grass", -0.1)
    o_scatter(o, 8, 9.5, 14.0, -0.1)
    o_fountain(o, -1.0, 4.6, -0.05)
    for u in (-6.2, 4.4): o_lamp(o, u, 2.4, 0)
    for u, s in ((-3.6, 1.2), (1.4, 1.1), (6.2, 1.3), (-8, 2)): o_bush(o, u, s, 0, 0.55)
    o_stone_wall(o, -14, 14, 9, -0.05, 1.2)
    for u, s, h in ((-6, 11, 6), (2.6, 12, 6.5), (7.5, 10.5, 5)): o_tree(o, u, s, 0, h)

def out_library(o):
    o.ground("grass", -0.05)
    o_scatter(o, 14, 1.8)
    o_fence(o, -10, 10, 1.4, 0, 1.2)
    for row, s in enumerate((2.6, 4.6, 6.6)):
        for k in range(6):
            u = -6.5 + k * 2.3 + (row % 2) * 1.1 + o.r.uniform(-0.3, 0.3)
            o_grave(o, u, s + o.r.uniform(-0.2, 0.2), 0)
    o.box("stone_out", -3.2, -0.6, 7.6, 9.4, -0.05, 2.0, bevel=0.03)  # small family vault
    o.box("slate", -3.4, -0.4, 7.4, 9.6, 2.0, 2.2, bevel=0)
    o.box("black", -2.3, -1.5, 7.58, 7.62, 0, 1.6, bevel=0)
    for u, s, h in ((-6.8, 5.5, 6), (3.6, 7.5, 6.5), (6.8, 3.5, 4.5)): o_tree(o, u, s, 0, h)

def out_conservatory(o):
    o.ground("gravel", -0.05, 4)
    o.ground("grass", -0.1)
    o_scatter(o, 14, 5.0, 12.0, -0.1)
    for k in range(-3, 4):
        u = k * 3.2
        if o.free(u, 1.6) and u + 1.1 < o.u_hi: o.rounded("hedge", u - 1.1, u + 1.1, 1.2, 2.2, -0.05, 0.85, r=0.2, puff=0.05)
    for k in (-2, 2):
        if o.free(k * 3.2 + 1.6, 4.5) and k * 3.2 + 1.9 < o.u_hi: o_urn(o, k * 3.2 + 1.6, 4.5, 0)
    for u, s, h in ((-7, 6.5, 6), (-1.5, 8, 7), (5.5, 7, 5.5), (10, 6, 6)):
        if u < o.u_hi: o_tree(o, u, s, 0, h)

def out_attic(o):
    o_roof(o, 0.0, 3.2, 2.0, 1.25, -o.span / 2 - 6, o.span / 2 + 6)
    o_chimney(o, -1.5, 1.6, 1.6, 1.6); o_chimney(o, 6.8, 1.0, 1.8, 1.4)
    o.ground("grass", -9, 30)
    o_crowns(o, 40, 6, 22, -3.5, 1.6)

def out_ballroom(o):
    o.ground("flagstone", -0.05, 3.3)
    o_baluster_row(o, -o.span / 2 - 4, -1.8, 3.2, -0.05); o_baluster_row(o, 1.8, min(o.u_hi, o.span / 2 + 4), 3.2, -0.05)
    for u in (-5, 5):
        if u < o.u_hi: o_urn(o, u, 3.2, -0.05)
    o.box("grass", o.u_lo, o.u_hi, 3.4, 6.5, -1.9, -1.6, bevel=0)
    o.box("lake", o.u_lo, o.u_hi, 6.5, 22, -2.0, -1.9, bevel=0)

def out_clocktower(o):
    # high up: the mansion's own roofs below, then a village and woods far down
    o_roof(o, 0.0, 4.0, -2.5, -4.5, -6, min(6, o.u_hi)); o_chimney(o, -2, 2.2, -3.6, 1.6); o_chimney(o, 3, 1.5, -3.2, 1.2)
    o.ground("grass", -13, 34, 14)
    for _ in range(14):
        s = o.r.uniform(12, 26); w_ = o.r.uniform(1.6, 2.6)
        o_house(o, o.u(-7, 7, s) - w_, s, -13, w_, o.r.uniform(1.2, 2.0))
    o_crowns(o, 30, 9, 30, -9.5, 1.4)

def out_basement(o):
    # half-sunk windows: the garden earth sits right at the sill, close enough to see the grass blades
    o.box("soil", -o.span / 2 - 2, o.span / 2 + 2, 0, 4.5, 3.1, 3.45, bevel=0)
    o.box("grass", -o.span / 2 - 2, o.span / 2 + 2, 0.5, 4.5, 3.4, 3.5, bevel=0)
    for _ in range(260):
        u = o.r.uniform(-o.span / 2, o.span / 2); s = o.r.uniform(0.15, 2.6)
        if not o.free(u, s, 0.0): continue
        h = o.r.uniform(0.12, 0.35); a = o.p(u, s, 3.45); lean = o.r.uniform(-0.08, 0.08)
        tube(o.b, "leaf", [a, (a[0] + lean, a[1] + h * 0.6, a[2] + lean * 0.5), (a[0] + lean * 2.2, a[1] + h, a[2] + lean)], 0.008, 3, scale=lambda f: 1 - 0.9 * f)
    for u, s in ((-4.4, 1.1), (2.6, 0.9), (-6.2, 1.8)): sphere(o.b, "stone_out", o.p(u, s, 3.47), 0.14, (1.3, 0.6, 1), 8, 5)
    for u, s in ((-3, 3.2), (0.5, 3.6)): o_bush(o, u, s, 3.45, 0.5)

OUTDOORS = {
    "foyer": [("back", out_foyer)], "corridor": [("back", out_corridor)], "dining": [("back", out_dining)],
    "library": [("back", out_library)], "conservatory": [("back", out_conservatory), ("left", out_conservatory)],
    "attic": [("back", out_attic)], "ballroom": [("back", out_ballroom), ("left", out_ballroom)],
    "clocktower": [("left", out_clocktower)], "basement": [("back", out_basement)],
}

def outdoors(b, room):
    for side, recipe in OUTDOORS.get(room["id"], []): recipe(Out(b, room, side))
    # basement windows are barred
    if room["id"] == "basement":
        for wall, cx, w, y0, y1 in ROOM_WINDOWS["basement"]:
            z = -room["size"][1] / 2 - 0.2
            for k in range(5): cyl(b, "iron", (cx - w / 2 + w * (k + 0.5) / 5, y0, z), 0.018, y1 - y0, 6)

ROOM_WINDOWS = {
    "dining": [("back", -5.4, 1.3, 1.5, 3.9), ("back", 3.4, 1.3, 1.5, 3.9)],
    "conservatory": [("back", -5.6, 1.8, 0.8, 4.4), ("back", 0.6, 1.6, 0.8, 4.4), ("back", 6.6, 1.4, 0.8, 4.4), ("left", -2.5, 1.8, 0.8, 4.4), ("left", 1.8, 1.8, 0.8, 4.4)],
    "attic": [("back", -4.0, 0.9, 2.2, 3.4), ("back", 4.5, 0.9, 2.2, 3.4)],
    "ballroom": [("back", -6.5, 1.3, 1.4, 4.0), ("back", 6.5, 1.3, 1.4, 4.0), ("left", -0.3, 1.2, 1.2, 4.0)],
    "clocktower": [("left", -2.5, 0.9, 1.8, 4.2), ("left", 2.0, 0.9, 1.8, 4.2)],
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
    for k in range(7):  # dead stems drooping out of the vase, dried heads hanging off them
        a = k * 0.9; L = 0.55 + 0.08 * (k % 3)
        tip = (3.7 + math.cos(a) * 0.26, 1.32 + L * 0.75, -4.7 + math.sin(a) * 0.12)
        tube(b, "black", bez((3.7 + math.cos(a) * 0.03, 1.36, -4.7 + math.sin(a) * 0.02), (3.7 + math.cos(a) * 0.06, 1.36 + L * 0.6, -4.7), (3.7 + math.cos(a) * 0.18, 1.36 + L, -4.7 + math.sin(a) * 0.08), tip, 10), 0.005, 3)
        sphere(b, "flower", tip, 0.03, (1, 0.7, 1), 6, 4)
    candlestick(b, 4.8, 0.9, -4.65)
    # mirror above the console (dark glass in a gilded frame)
    molding_rect(b, "brass", (4.2, 2.3, -4.98), 1.4, 1.6, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_FRAME, 0.14, 0.07))
    B(b, "marble_dark", c=(4.2, 2.3, -4.96), s=(1.14, 1.34, 0.02), bevel=0)
    lathe(b, "brass", (4.2, 3.08, -4.93), [(0.0, 0), (0.07, 0), (0.05, 0.06), (0.08, 0.12), (0.03, 0.2), (0.0, 0.24)], 10)  # crest
    sheet_blob(b, *bx(room, "Covered_Sofa"), seed=1)
    sheet_blob(b, (5.6, 0, 3.2), (6.6, 1.4, 4.4), seed=3)
    chandelier(b, scene, (0, 4.2, 0.5))
    B(b, "rug", c=(0, 0.012, 0.6), s=(6, 0.02, 4))
    portrait(b, -6.85, 2.9, -1.8, 0.9, 1.2, nx=1, nz=0)
    portrait(b, -6.85, 2.9, 3.2, 0.7, 0.9, nx=1, nz=0)
    portrait(b, 6.85, 2.9, 0.0, 1.1, 1.4, nx=-1, nz=0)
    sconce(b, scene, -6.98, 2.4, 0.6, 1, 0); sconce(b, scene, 6.98, 2.4, -2.8, -1, 0); sconce(b, scene, 6.98, 2.4, 2.8, -1, 0)
    # umbrella stand + coat rack near the entrance side
    lathe(b, "brass", (6.3, 0, -1.4), [(0.14, 0), (0.15, 0.5), (0.13, 0.55)], 14)
    for k in range(3): cyl(b, "black", (6.28 + k * 0.03, 0.3, -1.42 + k * 0.02), 0.015, 0.75, 6)
    lathe(b, "wood_dark", (6.3, 0, 1.4), [(0.22, 0), (0.05, 0.06), (0.03, 0.1), (0.03, 1.8), (0.06, 1.85)], 10)
    for k in range(4):  # curled hooks
        a = k * math.pi / 2; ca, sa = math.cos(a), math.sin(a)
        tube(b, "wood_dark", bez((6.3, 1.7, 1.4), (6.3 + ca * 0.12, 1.68, 1.4 + sa * 0.12), (6.3 + ca * 0.22, 1.74, 1.4 + sa * 0.22), (6.3 + ca * 0.22, 1.84, 1.4 + sa * 0.22), 10), 0.014, 5)
        sphere(b, "wood_dark", (6.3 + ca * 0.22, 1.85, 1.4 + sa * 0.22), 0.02, (1, 1, 1), 6, 4)
    lathe(b, "velvet_green", (6.48, 0.9, 1.4), [(0.0, 0), (0.2, 0), (0.19, 0.25), (0.15, 0.55), (0.12, 0.7), (0.06, 0.8), (0.02, 0.84)], 14, scale=(0.45, 1))  # a coat left behind
    for k in range(3): sphere(b, "brass", (6.56, 1.25 + k * 0.14, 1.4), 0.014, (0.5, 1, 1), 6, 4)
    light(scene, "fill", (0, 3.5, 3), 3, 14, (0.5, 0.55, 0.9))

def deco_corridor(b, scene, room):
    mn, mx = bx(room, "Bench")
    local(b, ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2), 0.0, lambda t: bench_l(t, mx[0] - mn[0], mx[2] - mn[2]))
    armor(b, *bx(room, "Armor_A")); armor(b, *bx(room, "Armor_B"))
    mn, mx = bx(room, "Side_Table")
    table(b, mn, mx); candlestick(b, (mn[0] + mx[0]) / 2, 0.9, (mn[2] + mx[2]) / 2)
    B(b, "rug", c=(0, 0.012, 0.0), s=(19, 0.02, 1.6))
    for x in (-9.0, -4.8, 2.0, 7.0):
        sconce(b, scene, x, 2.5, -2.48, 0, 1)
    portrait(b, -4.8, 3.0, -2.5, 0.8, 1.0); portrait(b, 2.0, 3.0, -2.5, 0.8, 1.0); portrait(b, 8.8 - 0.01, 3.0, -2.5, 0.6, 0.8)
    for pid in ("A", "B"):
        for part_ in ("Back", "Front", "Top"):
            s = next(x for x in room["solids"] if x["id"] == f"Partition_{pid}_{part_}")
            dress = part_ != "Top"
            for inner in ("x-", "x+"):
                wall_visual(b, s, "paper_red", (), wains=dress, cap=inner == "x-", inner=inner if dress else None)
        mn, mx = bx(room, f"Partition_{pid}_Top")
        for sg in (-1, 1): door_frame(b, -1.1, 1.1, 0, 3.0, mn[0] if sg < 0 else mx[0], "x", sg)
    # one chain over two pulleys ties the doors together: as one opens, the other is drawn shut
    for x in (-0.5, 4.5):
        cyl(b, "brass", (x, H - 0.45, -1.6), 0.16, 0.06, 20, axis="z")
        cyl(b, "iron", (x, H - 0.45, -1.6), 0.03, 0.4, 8, axis="z")
        B(b, "iron", c=(x, H - 0.25, -1.6), s=(0.05, 0.4, 0.05))
    for y in (H - 0.29, H - 0.61):
        tube(b, "iron", [(-0.5, y, -1.56), (1.0, y - 0.12, -1.56), (3.0, y - 0.12, -1.56), (4.5, y, -1.56)], 0.018, 5)
    portrait(b, -9.85, 2.8, 0, 1.0, 1.3, nx=1, nz=0)
    sheet_blob(b, (8.0, 0, 1.4), (9.3, 1.1, 2.4), seed=5)
    light(scene, "fill", (0, 3.5, 2), 3, 22, (0.5, 0.55, 0.9))

def deco_library(b, scene, room):
    mn, mx = bx(room, "Balcony")
    B(b, "wood_dark", mn, mx, bevel=0.03)
    molding_line(b, "trim", (mn[0], mn[1] - 0.12, mx[2]), (mx[0], mn[1] - 0.12, mx[2]), (0, 0, 1), prof(P_CROWN, 0.06, 0.17))
    ytop = mn[1]
    curve = [(mx[2] - 0.06 - (mx[2] - mn[2] - 0.08) * (1 - math.cos(t)), ytop - 0.1 - 0.4 * math.sin(t)) for t in [math.pi / 2 * k / 10 for k in range(11)]]
    for x in range(int((mx[0] - mn[0]) / 0.8)):  # scrolled corbels carrying the balcony
        xc = mn[0] + 0.4 + x * 0.8
        prism(b, "trim", [(mn[2], ytop), (mx[2] - 0.06, ytop), (mx[2] - 0.06, ytop - 0.1)] + curve[1:] + [(mn[2], ytop - 0.5)], xc - 0.05, xc + 0.05, "zy", 0.01)
        sphere(b, "trim", (xc, ytop - 0.12, mx[2] - 0.08), 0.045, (1.2, 1, 1), 8, 6)
    mn, mx = bx(room, "Balcony_Rail")
    tube(b, "trim", [(mn[0], mx[1] - 0.02, (mn[2] + mx[2]) / 2), (mx[0], mx[1] - 0.02, (mn[2] + mx[2]) / 2)], 0.045, 8)
    rbox(b, "trim", (mn[0], mn[1], mn[2] - 0.02), (mx[0], mn[1] + 0.05, mx[2] + 0.02), 0.015, 2)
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
    fz = (mn[2] + mx[2]) / 2
    rbox(b, "marble_dark", mn, (mx[0], 1.22, mx[2]), 0.03, 3)
    for za, zb in ((mn[2] + 0.12, mn[2] + 0.42), (mx[2] - 0.42, mx[2] - 0.12)):  # pilasters with scrolled consoles
        rbox(b, "marble_dark", (mx[0] - 0.01, 0, za), (mx[0] + 0.07, 1.08, zb), 0.02, 3)
        molding_rect(b, "marble_dark", (mx[0] + 0.07, 0.6, (za + zb) / 2), zb - za - 0.06, 0.9, (0, 0, 1), (0, 1, 0), (1, 0, 0), prof(P_PANEL, 0.04, 0.02))
        tube(b, "marble_dark", [(mx[0] + 0.07 + 0.05 * math.cos(t) * (1 - t / 6), 1.0 + 0.06 * math.sin(t) * (1 - t / 6), (za + zb) / 2) for t in [math.pi * 1.6 * k / 14 for k in range(15)]], 0.03, 6)  # volute
    rbox(b, "marble_dark", (mn[0], 1.3, mn[2] - 0.1), (mx[0] + 0.12, 1.42, mx[2] + 0.1), 0.025, 3)
    molding_line(b, "marble_dark", (mx[0], 1.22, mn[2] - 0.06), (mx[0], 1.22, mx[2] + 0.06), (1, 0, 0), prof(P_CROWN, 0.1, 0.08))
    rbox(b, "black", (mx[0] - 0.3, 0.06, mn[2] + 0.5), (mx[0] + 0.005, 1.0, mx[2] - 0.5), 0.04, 3)
    for zz in (fz - 0.3, fz + 0.3):  # andirons
        lathe(b, "iron", (mx[0] - 0.08, 0.06, zz), [(0.05, 0), (0.03, 0.04), (0.02, 0.18), (0.035, 0.22), (0.0, 0.28)], 8)
        tube(b, "iron", [(mx[0] - 0.08, 0.12, zz), (mx[0] - 0.28, 0.1, zz)], 0.012, 4)
    for k, (zz, yy, ang) in enumerate(((fz - 0.18, 0.16, 0.15), (fz + 0.12, 0.16, -0.1), (fz - 0.02, 0.27, 0.05))):
        log(b, (mx[0] - 0.22 - 0.3 * math.sin(ang), yy, zz - 0.35), (mx[0] - 0.22 + 0.3 * math.sin(ang), yy, zz + 0.35), 0.065, k)
    for k in range(12):  # glowing embers
        a = k * 2.4; rr = 0.08 + 0.02 * (k % 4)
        sphere(b, "ember", (mx[0] - 0.22 + math.cos(a) * rr, 0.08, fz + math.sin(a) * rr * 3), 0.035 + 0.01 * (k % 3), (1, 0.5, 1), 6, 4)
    B(b, "stone", (mn[0], 1.42, mn[2] + 0.3), (mx[0] - 0.2, H, mx[2] - 0.3))
    candlestick(b, mx[0] - 0.05, 1.42, mn[2] + 0.2); candlestick(b, mx[0] - 0.05, 1.42, mx[2] - 0.2)
    portrait(b, mn[0] + 0.25, 2.7, (mn[2] + mx[2]) / 2, 0.9, 1.1, nx=1, nz=0)
    light(scene, "fire", (mx[0] + 0.3, 0.5, (mn[2] + mx[2]) / 2), 10, 8)
    mn, mx = bx(room, "Reading_Table")
    table(b, mn, mx, "wood_dark")
    for k in range(4): rbox(b, ["book_a", "book_c", "book_b", "book_d"][k], (-1.75 + k * 0.05, 0.815 + k * 0.05, 2.9), (-1.45 + k * 0.05, 0.865 + k * 0.05, 3.3), 0.012, 2)
    for k in range(4): B(b, "paper", c=(-1.6 + k * 0.05, 0.84 + k * 0.05, 3.1), s=(0.28, 0.04, 0.39), bevel=0)  # page blocks
    B(b, "paper", c=(-2.1, 0.81, 3.0), s=(0.3, 0.01, 0.42)); candlestick(b, -0.8, 0.8, 3.4)
    mn, mx = bx(room, "Armchair")
    local(b, ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2), math.pi / 2, lambda t: armchair_l(t, 0.95, 0.95))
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
        plank(b, "wood_mid", (x - 0.15, H - 0.45, -d / 2), (x + 0.15, H - 0.05, -d / 2 + 0.9), 70 + k, 0.012, 0.035)
        for yy in (H - 0.38, H - 0.12): stud(b, "iron", (x + 0.151, yy, -d / 2 + 0.75), (1, 0, 0), 0.022)
    mn, mx = bx(room, "Alcove_Side"); B(b, "brick", mn, mx)
    for sid in ("Alcove_FrontA", "Alcove_FrontB", "Alcove_Top", "Alcove_Lintel"): B(b, "brick", *bx(room, sid))
    plank(b, "wood_dark", (-5.55, 2.4, -1.15), (-3.95, 2.58, -1.08), 80, 0.01, 0.025)  # timber lintel
    mn, mx = bx(room, "Barrels")
    for k, (x, z) in enumerate(((-6.5, 2.6), (-5.85, 2.7), (-6.45, 3.4), (-5.8, 3.5), (-6.5, 4.1))):
        lathe(b, "wood_mid", (x, 0, z), [(0.28, 0), (0.33, 0.3), (0.35, 0.55), (0.33, 0.8), (0.28, 1.1)], 16)
        for yy, rr in ((0.12, 0.315), (0.3, 0.338), (0.8, 0.338), (0.98, 0.315)): lathe(b, "iron", (x, yy, z), [(rr, 0), (rr + 0.008, 0.01), (rr + 0.008, 0.04), (rr, 0.05)], 16)
        lathe(b, "wood_dark", (x, 1.1, z), [(0.27, -0.03), (0.27, 0.0), (0.0, 0.0)], 16)
        cyl(b, "wood_dark", (x + 0.18, 0.55, z + 0.28), 0.025, 0.04, 8, axis="z")  # bung
    mn, mx = bx(room, "Wine_Rack")
    B(b, "wood_mid", mn, (mx[0], mx[1], mn[2] + 0.05), bevel=0)
    for k in range(7): plank(b, "wood_mid", (mn[0] + k * (mx[0] - mn[0]) / 6 - 0.03, 0, mn[2]), (mn[0] + k * (mx[0] - mn[0]) / 6 + 0.03, mx[1], mx[2]), 90 + k, 0.005, 0.01)
    for r in range(7): plank(b, "wood_mid", (mn[0], 0.08 + r * 0.36, mx[2] - 0.05), (mx[0], 0.12 + r * 0.36, mx[2]), 100 + r, 0.004, 0.008)
    BOTTLE = [(0.0, 0), (0.04, 0), (0.043, 0.01), (0.043, 0.2), (0.03, 0.245), (0.015, 0.27), (0.013, 0.31), (0.017, 0.315), (0.016, 0.33), (0.0, 0.33)]
    for r in range(6):
        for k in range(12):
            if (r * 7 + k * 3) % 5 == 0: continue
            lathe_axis(b, "bottle", (mn[0] + 0.15 + k * 0.28, 0.25 + r * 0.36, (mn[2] + mx[2]) / 2 - 0.18), BOTTLE, 8, "z")
    mn, mx = bx(room, "Crates")
    slat_box(b, mn, (mn[0] + 0.7, 0.7, mn[2] + 0.7), seed=21); slat_box(b, (mn[0] + 0.7, 0, mn[2] + 0.2), (mx[0], 0.65, mx[2]), seed=22, brace=False)
    slat_box(b, (mn[0] + 0.1, 0.7, mn[2] + 0.1), (mn[0] + 0.7, 1.35, mn[2] + 0.7), seed=23)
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
    rbox(b, "steel", mn, mx, 0.03, 3)
    for k in range(int((mx[0] - mn[0]) / 0.5)):  # vent slots and rivets down the front
        rbox(b, "black", (mn[0] + 0.14 + k * 0.5, mx[1] - 0.24, mx[2] - 0.01), (mn[0] + 0.36 + k * 0.5, mx[1] - 0.16, mx[2] + 0.004), 0.02, 2)
        for yy in (mn[1] + 0.12, mx[1] - 0.1): stud(b, "iron", (mn[0] + 0.05 + k * 0.5, yy, mx[2] + 0.002), (0, 0, 1), 0.012)
    rbox(b, "hazard", (mn[0], mx[1] - 0.06, mx[2] - 0.08), (mx[0], mx[1], mx[2] + 0.01), 0.012, 2)
    for x in (mn[0] + 0.05, mx[0] - 0.05): cyl(b, "steel", (x, mx[1], mn[2] + 0.1), 0.025, 0.9, 8)
    tube(b, "steel", [(mn[0] + 0.05, mx[1] + 0.91, mn[2] + 0.1), (mx[0] - 0.05, mx[1] + 0.91, mn[2] + 0.1)], 0.025, 6)
    for x in (mn[0] + 0.05, mx[0] - 0.05): sphere(b, "steel", (x, mx[1] + 0.91, mn[2] + 0.1), 0.032, (1, 1, 1), 8, 6)
    # broken ladder (teasing: it ends too high to use)
    for x in (mn[0] + 0.3, mn[0] + 0.8): tube(b, "steel", [(x, 1.25, mx[2] + 0.04), (x, mx[1], mx[2] + 0.04)], 0.02, 6)
    for y in (1.35, 1.65, 1.95): tube(b, "steel", [(mn[0] + 0.3, y, mx[2] + 0.04), (mn[0] + 0.8, y, mx[2] + 0.04)], 0.014, 5)
    tube(b, "steel", [(mn[0] + 0.3, 1.25, mx[2] + 0.04), (mn[0] + 0.33, 1.1, mx[2] + 0.06)], 0.02, 6)  # snapped-off stile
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
    rbox(b, "black", (6.9, 0.95, 4.38), (7.5, 1.47, 4.7), 0.05, 3)  # old monitor: rounded case, deep tapered back, curved glass
    rbox(b, "black", (6.98, 1.02, 4.62), (7.42, 1.4, 4.9), 0.08, 3)
    rbox(b, "screen", (6.98, 1.03, 4.355), (7.42, 1.39, 4.39), 0.03, 3, puff=0.0)
    for k in range(2): cyl(b, "brass", (7.36 - k * 0.06, 0.99, 4.37), 0.012, 0.02, 8, axis="z")
    mn, mx = bx(room, "Console_Lab")
    rbox(b, "steel", mn, mx, 0.035, 3)
    molding_rect(b, "steel", ((mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2 - 0.1, mx[2]), mx[0] - mn[0] - 0.16, mx[1] - mn[1] - 0.4, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.04, 0.02))
    for k in range(10):  # dials, lamps and toggle switches
        xk = mn[0] + 0.25 + k * 0.33
        if k % 3 == 0:
            cyl(b, "black", (xk, mx[1] - 0.2, mx[2] + 0.01), 0.07, 0.02, 16, axis="z"); cyl(b, "dial", (xk, mx[1] - 0.2, mx[2] + 0.02), 0.058, 0.004, 16, axis="z")
            tube(b, "black", [(xk, mx[1] - 0.2, mx[2] + 0.025), (xk + 0.035, mx[1] - 0.17, mx[2] + 0.025)], 0.004, 3)
        elif k % 3 == 1:
            lathe_axis(b, ["rune", "plate_glow"][k % 2], (xk, mx[1] - 0.2, mx[2]), [(0.035, 0), (0.035, 0.012), (0.03, 0.03), (0.0, 0.035)], 10, "z")
        else:
            cyl(b, "iron", (xk, mx[1] - 0.2, mx[2] + 0.008), 0.025, 0.016, 8, axis="z")
            tube(b, "steel", [(xk, mx[1] - 0.2, mx[2] + 0.01), (xk, mx[1] - 0.15, mx[2] + 0.06)], 0.006, 3); sphere(b, "black", (xk, mx[1] - 0.15, mx[2] + 0.06), 0.012, (1, 1, 1), 6, 4)
    rbox(b, "black", ((mn[0] + mx[0]) / 2 - 0.85, mx[1] + 0.1, mn[2] + 0.04), ((mn[0] + mx[0]) / 2 + 0.85, mx[1] + 0.9, mn[2] + 0.12), 0.04, 3)
    rbox(b, "screen", ((mn[0] + mx[0]) / 2 - 0.78, mx[1] + 0.16, mn[2] + 0.11), ((mn[0] + mx[0]) / 2 + 0.78, mx[1] + 0.84, mn[2] + 0.13), 0.03, 2)
    for k in range(5):  # pipes along the walls + cables
        cyl(b, "iron" if k % 2 else "brass", (0, 3.9 + k * 0.17, -4.85), 0.06, room["size"][0] - 0.4, 10, axis="x")
    for k in range(3): cyl(b, "black", (-3.5 + k * 2.5, 0.03, -0.5 + k * 0.6), 0.04, 3.0, 6, axis="x")
    for x in (-5.5, 0.0, 5.5):
        rbox(b, "iron", (x - 0.12, H - 0.22, -room["size"][1] / 2), (x + 0.12, H - 0.08, room["size"][1] / 2), 0.03, 2)
        cyl(b, "bulb", (x, H - 0.25, 0), 0.03, room["size"][1] - 1, 8, axis="z")
        for k in range(int(room["size"][1] / 1.2)):
            torus(b, "iron", (x, H - 0.24, -room["size"][1] / 2 + 0.8 + k * 1.2), 0.05, 0.006, "z", 8, 3)  # wire guard
        light(scene, "cold", (x, H - 0.6, 0), 4, 10, (0.6, 1.0, 0.8))

def fx_part(scene, name, pivot, build, **props):
    root = part(scene, name, pivot, build)
    for k, v in props.items(): root[k] = v
    return root

def piano_l(b):
    """Grand piano, keyboard toward +z, lid propped open."""
    curve = bez((0.6, 0, 0.0), (0.62, 0, -0.5), (0.2, 0, -1.0), (-0.3, 0, -1.25), 12)
    outline = [(-0.75, 0.55), (0.75, 0.55), (0.7, 0.3), (0.62, 0.05)] + [(p[0], p[2]) for p in curve[1:]] + [(-0.75, -1.25)]
    prism(b, "piano_black", outline, 0.62, 0.95, "xz", 0.012)
    lid = Batch()
    prism(lid, "piano_black", outline, 0.0, 0.02, "xz", 0.006)
    for mm, bm in lid.bms.items():
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(-0.75, 0, 0), matrix=Matrix.Rotation(0.55, 3, "Z"))
        bmesh.ops.translate(bm, vec=Vector((0, 0.97, 0)), verts=bm.verts)
        b.merge(mm, bm)
    lid.bms = {}
    cyl(b, "brass", (0.4, 0.95, -0.45), 0.01, 0.62, 6)
    B(b, "piano_black", (-0.75, 0.6, 0.55), (0.75, 0.82, 0.72), bevel=0.02, seg=3)
    for k in range(36):  # keys
        B(b, "ivory", c=(-0.7 + k * 0.039 + 0.019, 0.83, 0.66), s=(0.036, 0.022, 0.14), bevel=0.003, seg=1)
        if k % 7 not in (2, 6) and k < 35: B(b, "piano_black", c=(-0.7 + (k + 1) * 0.039, 0.85, 0.63), s=(0.02, 0.025, 0.09), bevel=0.003, seg=1)
    B(b, "piano_black", (-0.75, 0.82, 0.5), (0.75, 1.0, 0.56), bevel=0.01, seg=2)  # fallboard
    B(b, "paper", c=(0, 1.08, 0.5), s=(0.45, 0.28, 0.01), rot=(-0.3, 0, 0), bevel=0)
    for x, z in ((-0.6, 0.45), (0.55, 0.45), (-0.5, -1.1)):
        lathe(b, "piano_black", (x, 0, z), [(0.0, 0), (0.06, 0.0), (0.04, 0.05), (0.06, 0.15), (0.045, 0.4), (0.07, 0.55), (0.08, 0.62), (0.0, 0.62)], 12)
        sphere(b, "brass", (x, 0.02, z), 0.03, (1, 0.7, 1), 8, 4)
    rbox(b, "velvet", (-0.35, 0.4, 0.95), (0.35, 0.5, 1.25), 0.04, puff=0.02)  # bench
    for x in (-0.3, 0.3):
        for z in (0.98, 1.22): cabriole(b, "piano_black", x, z, 0.4, 0.6 if x > 0 else -0.6, 0.6 if z > 1.1 else -0.6, 0.02)

def rocking_horse_l(b):
    for s in (-1, 1):
        arc = [(s * 0.22, 0.08 + 0.2 * (1 - math.cos(a)), math.sin(a) * 0.55) for a in [-0.9 + 1.8 * i / 20 for i in range(21)]]
        tube(b, "wood_red", arc, 0.025, 6)
        for zz in (-0.35, 0.35):
            tube(b, "wood_mid", [(s * 0.22, 0.12, zz), (s * 0.12, 0.42, zz * 0.8), (s * 0.08, 0.55, zz * 0.7)], 0.03, 6)
    rbox(b, "wood_mid", (-0.13, 0.5, -0.4), (0.13, 0.72, 0.38), 0.11, cuts=8)  # body
    tube(b, "wood_mid", bez((0, 0.66, 0.3), (0, 0.85, 0.36), (0, 0.95, 0.4), (0, 0.98, 0.5), 10), 0.07, 8, scale=lambda f: 1.0 - 0.25 * f)
    rbox(b, "wood_mid", (-0.06, 0.88, 0.45), (0.06, 1.0, 0.68), 0.05, cuts=6)  # head
    for s in (-1, 1): lathe(b, "wood_mid", (s * 0.04, 1.0, 0.48), [(0.0, 0), (0.02, 0.0), (0.0, 0.07)], 6)
    for k in range(6):
        ribbon(b, "black", bez((0, 0.98 - k * 0.05, 0.44 - k * 0.04), (0, 0.98 - k * 0.05, 0.36 - k * 0.04), (0.02, 0.85 - k * 0.05, 0.33 - k * 0.04), (0.03, 0.78 - k * 0.05, 0.32 - k * 0.04), 6), 0.02, up=(1, 0, 0))
    ribbon(b, "black", bez((0, 0.66, -0.4), (0, 0.7, -0.55), (0, 0.5, -0.6), (0, 0.35, -0.62), 10), 0.05, up=(1, 0, 0))
    rbox(b, "velvet", (-0.15, 0.7, -0.15), (0.15, 0.76, 0.12), 0.03)  # saddle

def dress_form(b, x, z):
    lathe(b, "wood_dark", (x, 0, z), [(0.0, 0), (0.22, 0), (0.2, 0.03), (0.04, 0.06), (0.02, 0.1), (0.02, 0.9), (0.04, 0.95), (0.0, 0.97)], 12)
    lathe(b, "paper", (x, 0.95, z), [(0.0, 0), (0.17, 0.0), (0.2, 0.08), (0.15, 0.25), (0.13, 0.32), (0.17, 0.45), (0.19, 0.55), (0.16, 0.66), (0.06, 0.72), (0.04, 0.8), (0.05, 0.84), (0.0, 0.85)], 20, scale=(1, 0.72))

def bell(b, x, y, z):
    """Bell hanging down from (x, y, z): crown at the top, lip at the bottom."""
    prof_ = [(0.0, 0.0), (0.12, 0.0), (0.16, -0.02), (0.2, -0.1), (0.23, -0.25), (0.28, -0.4), (0.38, -0.52), (0.42, -0.56), (0.4, -0.58), (0.36, -0.56)]
    lathe(b, "bronze", (x, y, z), prof_, 32)

def deco_dining(b, scene, room):
    mn, mx = bx(room, "Table")
    table(b, mn, (mx[0], mx[1] - 0.02, mx[2]), "wood_dark")
    rbox(b, "cloth_white", (mn[0] - 0.05, mx[1] - 0.03, mn[2] - 0.05), (mx[0] + 0.05, mx[1] + 0.005, mx[2] + 0.05), 0.02, cuts=4)
    for zz, n in ((mx[2] + 0.05, 1), (mn[2] - 0.05, -1)):
        drape(b, "cloth_white", mn[0], mx[0], 0.45, mx[1], zz, "x", n, 10, 0.025)
    for xx, n in ((mx[0] + 0.05, 1), (mn[0] - 0.05, -1)):
        drape(b, "cloth_white", mn[2], mx[2], 0.45, mx[1], xx, "z", n, 6, 0.025)
    y = mx[1] + 0.005
    for x in (-3.0, -1.5, 0.0, 1.5, 2.5):
        for s in (-1, 1):
            z = s * 0.75
            cyl(b, "marble", (x, y, z), 0.13, 0.012, 24); torus(b, "brass", (x, y + 0.012, z), 0.12, 0.006, "y", 24, 4)
            lathe(b, "glass", (x + 0.2, y, z - s * 0.12), [(0.0, 0), (0.04, 0.0), (0.035, 0.01), (0.006, 0.02), (0.006, 0.1), (0.03, 0.12), (0.045, 0.18), (0.04, 0.22)], 12)
            B(b, "steel", c=(x - 0.2, y + 0.003, z), s=(0.02, 0.006, 0.18), bevel=0.002, seg=1)
    for x in (-2.3, 0.7):  # candelabras
        lathe(b, "brass", (x, y, 0), [(0.0, 0), (0.12, 0), (0.1, 0.03), (0.05, 0.06), (0.03, 0.2), (0.05, 0.24), (0.025, 0.3), (0.025, 0.42), (0.0, 0.44)], 16)
        for a in (0, math.pi):
            tube(b, "brass", bez((x, y + 0.4, 0), (x + math.cos(a) * 0.1, y + 0.34, 0), (x + math.cos(a) * 0.2, y + 0.38, 0), (x + math.cos(a) * 0.22, y + 0.5, 0), 10), 0.012, 5)
            candle(b, x + math.cos(a) * 0.22, y + 0.5, 0, 0.2, 0.025)
        candle(b, x, y + 0.44, 0, 0.24, 0.028)
    lathe(b, "steel", (1.9, y, 0), [(0.0, 0), (0.09, 0), (0.15, 0.06), (0.18, 0.13), (0.14, 0.2), (0.15, 0.22), (0.05, 0.26), (0.03, 0.3), (0.0, 0.31)], 20)
    for k in range(7): sphere(b, ["wood_red", "hazard", "leaf_light"][k % 3], (-0.6 + math.cos(k) * 0.08, y + 0.05 + (k % 2) * 0.05, math.sin(k) * 0.08), 0.045, (1, 1, 1), 10, 8)
    for x in (-3.0, -1.5, 0.0, 1.5):
        local(b, (x, 0, 1.7), math.pi, lambda t: chair_l(t, "velvet"))
        local(b, (x, 0, -1.7), 0.0, lambda t: chair_l(t, "velvet"))
    local(b, (3.6, 0, 0), -math.pi / 2, lambda t: armchair_l(t, 0.7, 0.65, "velvet", wing=False))
    mn, mx = bx(room, "Sideboard")
    rbox(b, "wood_dark", (mn[0], 0.18, mn[2]), (mx[0], mx[1] - 0.05, mx[2]), 0.025, 3)
    rbox(b, "marble_dark", (mn[0] - 0.04, mx[1] - 0.05, mn[2]), (mx[0] + 0.04, mx[1], mx[2] + 0.04), 0.02, 3)
    molding_line(b, "wood_dark", (mn[0], 0.18, mx[2]), (mx[0], 0.18, mx[2]), (0, 0, 1), prof(P_BASE, 0.025, 0.06))
    for k in range(4):
        cxk = mn[0] + (k + 0.5) * (mx[0] - mn[0]) / 4
        molding_rect(b, "wood_dark", (cxk, 0.55, mx[2]), (mx[0] - mn[0]) / 4 - 0.1, 0.55, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.06, 0.03))
        sphere(b, "brass", (cxk + 0.12 * (1 if k % 2 else -1), 0.6, mx[2] + 0.03), 0.018, (1, 1, 1), 8, 6)
    for x in (mn[0] + 0.1, mx[0] - 0.1): cabriole(b, "wood_dark", x, mx[2] - 0.08, 0.2, 0.5 if x > (mn[0] + mx[0]) / 2 else -0.5, 0.7, 0.03)
    candlestick(b, mn[0] + 0.4, mx[1], (mn[2] + mx[2]) / 2); candlestick(b, mx[0] - 0.4, mx[1], (mn[2] + mx[2]) / 2)
    portrait(b, -1.0, 2.9, -4.98, 1.6, 1.1)
    mn, mx = bx(room, "Cabinet")
    rbox(b, "wood_dark", mn, mx, 0.025, 3)
    for k in range(2):
        cxk = mn[0] + (k + 0.5) * (mx[0] - mn[0]) / 2
        molding_rect(b, "wood_dark", (cxk, 1.45, mx[2]), (mx[0] - mn[0]) / 2 - 0.08, 1.2, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_FRAME, 0.07, 0.03))
        B(b, "glass", c=(cxk, 1.45, mx[2] + 0.005), s=((mx[0] - mn[0]) / 2 - 0.2, 1.06, 0.005), bevel=0)
        molding_rect(b, "wood_dark", (cxk, 0.42, mx[2]), (mx[0] - mn[0]) / 2 - 0.08, 0.6, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.06, 0.03))
    for r_ in range(3):
        for k in range(4):
            cyl(b, "marble", (mn[0] + 0.18 + k * 0.28, 1.0 + r_ * 0.4, mx[2] - 0.15), 0.11, 0.012, 24, axis="z")
    molding_line(b, "trim", (mn[0] - 0.05, mx[1], mx[2]), (mx[0] + 0.05, mx[1], mx[2]), (0, 0, 1), prof(P_CROWN, 0.1, 0.18))
    for sid in ("Shaft_A", "Shaft_B"):
        mn, mx = bx(room, sid)
        B(b, "wood_dark", mn, mx, bevel=0.01, seg=2)
        zf = mx[2] if sid == "Shaft_B" else mn[2]
        molding_line(b, "trim", (mn[0], mx[1], zf), (mx[0], mx[1], zf), (0, 0, 1 if sid == "Shaft_B" else -1), prof(P_CROWN, 0.06, 0.1))
    B(b, "rug", c=(-1, 0.012, 0), s=(10, 0.02, 4.4), bevel=0)
    chandelier(b, scene, (-3.0, 4.2, 0), 8, 0.7); chandelier(b, scene, (1.5, 4.2, 0), 8, 0.7)
    portrait(b, -7.85, 2.9, -1.5, 0.9, 1.2, nx=1, nz=0); portrait(b, -7.85, 2.9, 2.2, 0.9, 1.2, nx=1, nz=0)
    sconce(b, scene, -7.98, 2.4, 0.4, 1, 0)
    light(scene, "fill", (0, 3.5, 3), 3, 16, (0.5, 0.55, 0.9))

def deco_conservatory(b, scene, room):
    mn, mx = bx(room, "Planter")
    rbox(b, "stone", mn, (mx[0], mx[1] - 0.12, mx[2]), 0.03, 4, noise=0.004)
    rbox(b, "stone", (mn[0] - 0.08, mx[1] - 0.12, mn[2]), (mx[0] + 0.08, mx[1] - 0.04, mx[2] + 0.08), 0.035, 4, noise=0.003)
    molding_line(b, "stone", (mn[0], 0, mx[2]), (mx[0], 0, mx[2]), (0, 0, 1), prof(P_BASE, 0.05, 0.14))
    B(b, "soil", (mn[0] + 0.05, mx[1] - 0.05, mn[2]), (mx[0] - 0.05, mx[1] - 0.01, mx[2] - 0.05), bevel=0)
    molding_rect(b, "stone", ((mn[0] + mx[0]) / 2, 0.95, mx[2]), mx[0] - mn[0] - 0.3, 1.4, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.08, 0.04))
    for x, z in ((mn[0] + 0.25, mn[2] + 0.25), (mx[0] - 0.25, mn[2] + 0.25)):
        fern(b, x, mx[1], z, 0.45, 9, int(x * 10))
    ivy(b, mn[0] + 0.1, mx[0] - 0.1, mx[1] - 0.05, mx[2] + 0.06, 7, 3)
    for sid, seed in (("Bed_A", 1), ("Bed_B", 2)):
        mn, mx = bx(room, sid)
        rbox(b, "brick", mn, mx, 0.03, 3)
        band(b, "stone", ((mn[0] + mx[0]) / 2, mx[1] - 0.03, (mn[2] + mx[2]) / 2), (mx[0] - mn[0]) / 2, (mx[2] - mn[2]) / 2, 0.03, "xz", 0.07, 0.03)
        B(b, "soil", (mn[0] + 0.08, mx[1] - 0.04, mn[2] + 0.08), (mx[0] - 0.08, mx[1] + 0.01, mx[2] - 0.08), bevel=0)
        k = 0
        x = mn[0] + 0.45
        while x < mx[0] - 0.3:
            z = mn[2] + 0.45
            while z < mx[2] - 0.3:
                if k % 3 == 1:
                    for j in range(5):  # roses
                        a = j * 1.3
                        tube(b, "leaf", [(x, mx[1], z), (x + math.cos(a) * 0.08, mx[1] + 0.25 + j * 0.04, z + math.sin(a) * 0.08)], 0.008, 3)
                        sphere(b, "flower", (x + math.cos(a) * 0.08, mx[1] + 0.27 + j * 0.04, z + math.sin(a) * 0.08), 0.045, (1, 0.8, 1), 10, 6)
                else:
                    fern(b, x, mx[1], z, 0.5, 8, seed * 10 + k)
                k += 1; z += 0.7
            x += 0.7
    mn, mx = bx(room, "Fountain")
    c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2)
    lathe(b, "stone", c, [(0.0, 0), (0.95, 0), (1.0, 0.05), (1.0, 0.5), (1.05, 0.55), (1.05, 0.6), (0.92, 0.6), (0.9, 0.12), (0.0, 0.12)], 32)
    lathe(b, "water", (c[0], 0.48, c[2]), [(0.0, 0), (0.9, 0), (0.9, 0.005), (0.0, 0.005)], 32)
    lathe(b, "stone", c, [(0.0, 0), (0.18, 0.12), (0.12, 0.4), (0.1, 0.8), (0.16, 0.95), (0.5, 1.05), (0.52, 1.12), (0.42, 1.12), (0.1, 1.15), (0.08, 1.45), (0.14, 1.5), (0.06, 1.65), (0.0, 1.7)], 28)
    lathe(b, "water", (c[0], 1.08, c[2]), [(0.0, 0), (0.44, 0), (0.44, 0.005), (0.0, 0.005)], 28)
    for k in range(10):  # water spilling from the upper bowl
        a = 2 * math.pi * k / 10
        ribbon(b, "water", bez((c[0] + math.cos(a) * 0.5, 1.1, c[2] + math.sin(a) * 0.5), (c[0] + math.cos(a) * 0.6, 1.05, c[2] + math.sin(a) * 0.6),
                                (c[0] + math.cos(a) * 0.68, 0.8, c[2] + math.sin(a) * 0.68), (c[0] + math.cos(a) * 0.7, 0.5, c[2] + math.sin(a) * 0.7), 8), 0.05, shape=lambda f: 1.0)
    for x, z, h, sd in ((-7.2, 4.2, 2.6, 1), (6.8, -4.2, 3.0, 2), (-4.4, -4.5, 2.3, 3), (7.2, -0.5, 2.2, 4)):
        pot(b, x, 0, z, 0.32, 0.5); palm(b, x, z, h, 0.45, sd)
    for x, z in ((-0.2, -4.4), (2.4, -4.5), (-7.3, 0.2)):
        pot(b, x, 0, z, 0.22, 0.35); fern(b, x, 0.33, z, 0.55, 10, int(x * 7))
    for x in (-7.0, -4.0, -0.2, 2.8, 5.6):  # iron hanging lanterns
        cyl(b, "iron", (x, 3.7, 0.5), 0.006, 1.3, 4)
        lathe(b, "iron", (x, 3.35, 0.5), [(0.0, 0), (0.08, 0.02), (0.1, 0.05), (0.08, 0.3), (0.12, 0.33), (0.02, 0.4), (0.0, 0.42)], 6, smooth=False)
        sphere(b, "bulb", (x, 3.5, 0.5), 0.04, (1, 1.4, 1), 8, 6)
    light(scene, "warm", (-4.0, 3.3, 0.5), 3, 6); light(scene, "warm", (2.8, 3.3, 0.5), 3, 6)
    for z in (-3.8, 0.0, 3.8): cyl(b, "iron", (-7.93, 0, z), 0.05, H, 10)
    light(scene, "fill", (0, 3.5, 3), 3.5, 16, (0.45, 0.55, 0.95))

def deco_attic(b, scene, room):
    w, d = room["size"]
    z = -d / 2 + 0.12
    for s in (-1, 1):  # A-frame rafters against the gable wall
        x0, y0, x1, y1 = s * (w / 2), 1.5, 0, H - 0.05
        L = math.hypot(x1 - x0, y1 - y0); ang = math.atan2(y1 - y0, x1 - x0)
        cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
        plank(b, "wood_mid", (cxm - L / 2, cym - 0.11, z - 0.1), (cxm + L / 2, cym + 0.11, z + 0.1), 110 + s, 0.015, 0.03, rot=(0, 0, ang))
        for k in range(1, 4):  # purlins poking out of the wall
            t = k / 4; px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t - 0.15
            plank(b, "wood_mid", (px - 0.08, py - 0.08, -d / 2 + 0.05), (px + 0.08, py + 0.08, -d / 2 + 1.15), 120 + k * 3 + s, 0.01, 0.025)
            stud(b, "iron", (px, py, -d / 2 + 1.151), (0, 0, 1), 0.02)
    plank(b, "wood_mid", (-2.0, 3.3, z - 0.1), (2.0, 3.5, z + 0.1), 130, 0.012, 0.03)  # collar
    for xx in (-1.6, 1.6):
        for yy in (3.34, 3.46): stud(b, "iron", (xx, yy, z + 0.101), (0, 0, 1), 0.016)
    mn, mx = bx(room, "Wardrobe")
    rbox(b, "wood_red", mn, (mx[0], mx[1] - 0.06, mx[2]), 0.025, 3)
    rbox(b, "wood_red", (mn[0] - 0.04, mx[1] - 0.08, mn[2]), (mx[0] + 0.04, mx[1], mx[2] + 0.04), 0.025, 3)
    molding_line(b, "wood_red", (mn[0] - 0.04, mx[1] - 0.08, mx[2] + 0.04), (mx[0] + 0.04, mx[1] - 0.08, mx[2] + 0.04), (0, 0, 1), prof(P_CROWN, 0.05, 0.1))
    for k in range(2):
        cxk = mn[0] + (k + 0.5) * (mx[0] - mn[0]) / 2
        molding_rect(b, "wood_red", (cxk, 1.3, mx[2]), (mx[0] - mn[0]) / 2 - 0.12, 1.1, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.07, 0.035))
        molding_rect(b, "wood_red", (cxk, 0.42, mx[2]), (mx[0] - mn[0]) / 2 - 0.12, 0.45, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_PANEL, 0.06, 0.03))
        sphere(b, "brass", (cxk + (0.32 if k == 0 else -0.32), 1.1, mx[2] + 0.03), 0.02, (1, 1, 1), 8, 6)
    B(b, "trim", (mn[0], 0, mn[2]), (mx[0], 0.12, mx[2] + 0.03), bevel=0.01, seg=2)
    mn, mx = bx(room, "Crates")
    for i, (a, c_) in enumerate((((mn[0], 0, mn[2]), (mn[0] + 1.1, 0.75, mx[2])), ((mn[0] + 1.1, 0, mn[2] + 0.1), (mx[0], 0.65, mx[2] - 0.1)), ((mn[0] + 0.2, 0.75, mn[2] + 0.15), (mn[0] + 0.95, 1.2, mx[2] - 0.15)))):
        slat_box(b, a, c_, seed=30 + i, brace=i != 1)
    sheet_blob(b, (mn[0] + 1.1, 0.65, mn[2] + 0.2), (mx[0], 1.15, mx[2] - 0.2), seed=11)
    local(b, (-6.0, 0, 1.0), math.pi / 2, rocking_horse_l)
    dress_form(b, -3.4, -3.9)
    local(b, (2.6, 0, -3.6), 0.6, lambda t: chair_l(t, "velvet_green"))
    for k in range(4):
        B(b, ["book_a", "book_c", "book_b", "book_d"][k], c=(2.0, 0.03 + k * 0.06, -2.6), s=(0.32, 0.06, 0.24), rot=(0, k * 0.3, 0), bevel=0.02, seg=3)
        B(b, "paper", c=(2.0, 0.03 + k * 0.06, -2.6), s=(0.3, 0.048, 0.235), rot=(0, k * 0.3, 0), bevel=0)
    for x, zz in ((-2.2, 0.6), (3.2, 1.2)):
        cyl(b, "black", (x, 3.6, zz), 0.006, 1.4, 4)
        sphere(b, "bulb", (x, 3.55, zz), 0.06, (1, 1.3, 1), 10, 8)
        light(scene, "bulb", (x, 3.4, zz), 9, 9)
    B(b, "rug", c=(-1.5, 0.012, 0.6), s=(4, 0.02, 2.6), bevel=0)
    light(scene, "warm", (0, 2.6, -3.0), 4, 6)
    light(scene, "fill", (0, 3.5, 3), 6, 16, (0.5, 0.55, 0.9))

def deco_ballroom(b, scene, room):
    for sid in ("Stage_L", "Stage_R"):
        mn, mx = bx(room, sid)
        rbox(b, "wood_dark", mn, (mx[0], mx[1] - 0.1, mx[2]), 0.025, 3)
        B(b, "floor_wood", (mn[0] - 0.02, mx[1] - 0.1, mn[2]), (mx[0] + 0.02, mx[1], mx[2] + 0.06), bevel=0.015, seg=2)
        tube(b, "brass", [(mn[0] - 0.02, mx[1] - 0.05, mx[2] + 0.07), (mx[0] + 0.02, mx[1] - 0.05, mx[2] + 0.07)], 0.02, 6)
        for k in range(2):
            cxk = mn[0] + (k + 0.5) * (mx[0] - mn[0]) / 2
            molding_rect(b, "brass", (cxk, 1.15, mx[2]), (mx[0] - mn[0]) / 2 - 0.2, 1.7, (1, 0, 0), (0, 1, 0), (0, 0, 1), prof(P_FRAME, 0.1, 0.05))
        for k in range(5):
            xk = mn[0] + 0.3 + k * (mx[0] - mn[0] - 0.6) / 4
            lathe(b, "brass", (xk, mx[1], mx[2] - 0.05), [(0.0, 0), (0.05, 0), (0.03, 0.04), (0.04, 0.06), (0.0, 0.06)], 10)
            sphere(b, "bulb", (xk, mx[1] + 0.08, mx[2] - 0.05), 0.025, (1, 1, 1), 8, 6)
        drape(b, "velvet", mn[0], mx[0], mx[1], H - 0.1, mn[2] + 0.15, "x", 1, 7, 0.12, tie=(mx[1] + 1.0, 0 if sid == "Stage_L" else 1))
    light(scene, "warm", (0, 3.0, -2.2), 4, 6)
    for sid in ("Column_A", "Column_B"):
        mn, mx = bx(room, sid); c = ((mn[0] + mx[0]) / 2, 0, (mn[2] + mx[2]) / 2); r = (mx[0] - mn[0]) / 2
        lathe(b, "marble", c, [(0.0, 0), (r * 1.35, 0), (r * 1.35, 0.15), (r * 1.2, 0.2), (r * 1.25, 0.28), (r * 1.05, 0.34), (r, 0.4)], 24)
        bm = bmesh.new(); seg = 64; rings = []  # fluted shaft
        for j in range(25):
            yy = 0.4 + (H - 1.1) * j / 24
            taper = 1 - 0.08 * j / 24
            rings.append([bm.verts.new((c[0] + math.cos(a) * rr, yy, c[2] + math.sin(a) * rr)) for a, rr in
                          ((2 * math.pi * k / seg, r * taper * (1 - 0.06 * max(0.0, math.cos(2 * math.pi * k / seg * 16)) ** 2)) for k in range(seg))])
        for j in range(24):
            for k in range(seg): bm.faces.new((rings[j][k], rings[j][(k + 1) % seg], rings[j + 1][(k + 1) % seg], rings[j + 1][k]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces); b.add("marble", bm, True)
        lathe(b, "brass", (c[0], H - 0.7, c[2]), [(r * 0.92, 0), (r * 1.0, 0.05), (r * 1.4, 0.25), (r * 1.6, 0.4), (r * 1.6, 0.5), (r * 1.2, 0.55), (r * 1.5, 0.62), (r * 1.5, 0.7)], 24)
    local(b, (-7.5, 0, -3.7), 0.35, piano_l)
    lathe(b, "marble", (0, 0, 1.4), [(0.0, 0.004), (2.6, 0.004), (2.6, 0.012), (0.0, 0.012)], 48)
    for rr in (2.6, 1.9, 0.6): torus(b, "brass", (0, 0.012, 1.4), rr, 0.02, "y", 48, 4)
    for k in range(16):
        a = 2 * math.pi * k / 16
        B(b, "marble_dark", c=(math.cos(a) * 1.25, 0.013, 1.4 + math.sin(a) * 1.25), s=(1.2, 0.004, 0.12), rot=(0, -a, 0), bevel=0)
    chandelier(b, scene, (0, 4.0, 1.4), 12, 1.1)
    chandelier(b, scene, (-6.0, 4.2, 1.2), 8, 0.7); chandelier(b, scene, (6.0, 4.2, 1.2), 8, 0.7)
    for zz in (-2.6, 2.0):  # tall gilt mirrors on the left wall
        molding_rect(b, "brass", (-8.98, 2.5, zz), 1.6, 3.2, (0, 0, 1), (0, 1, 0), (1, 0, 0), prof(P_FRAME, 0.16, 0.1))
        B(b, "marble_dark", c=(-8.97, 2.5, zz), s=(0.02, 2.9, 1.3), bevel=0)
    for zz in (-2.0, -0.6, 0.8, 2.2, 3.6):
        local(b, (8.5, 0, zz), -math.pi / 2, lambda t: chair_l(t, "velvet"))
    light(scene, "fill", (0, 3.5, 3), 3, 18, (0.5, 0.55, 0.9))

def deco_clocktower(b, scene, room):
    cx, cy, cz = -2.2, 2.9, -4.97
    R = 1.55
    cyl(b, "dial", (cx, cy, cz + 0.02), R, 0.03, 48, axis="z")
    torus(b, "iron", (cx, cy, cz + 0.06), R + 0.04, 0.06, "z", 48, 8)
    torus(b, "iron", (cx, cy, cz + 0.06), R * 0.72, 0.02, "z", 48, 5)
    for k in range(12):
        a = k * math.pi / 6
        B(b, "iron", c=(cx + math.sin(a) * R * 0.86, cy + math.cos(a) * R * 0.86, cz + 0.06), s=(0.05 if k % 3 else 0.09, 0.22, 0.02), rot=(0, 0, -a), bevel=0.004)
        B(b, "iron", c=(cx + math.sin(a) * R * 0.36, cy + math.cos(a) * R * 0.36, cz + 0.05), s=(0.02, R * 0.72, 0.015), rot=(0, 0, -a), bevel=0)
    for k in range(60):
        a = k * math.pi / 30
        if k % 5: B(b, "iron", c=(cx + math.sin(a) * R * 0.97, cy + math.cos(a) * R * 0.97, cz + 0.05), s=(0.015, 0.05, 0.01), rot=(0, 0, -a), bevel=0)
    def hand(length, width):
        def build(t):
            prism(t, "iron", [(cx - width, cy - 0.2), (cx + width, cy - 0.2), (cx + width * 0.6, cy + length * 0.7), (cx + width * 1.8, cy + length * 0.78),
                               (cx, cy + length), (cx - width * 1.8, cy + length * 0.78), (cx - width * 0.6, cy + length * 0.7)], cz + 0.1, cz + 0.13, "xy", 0.004)
            cyl(t, "brass", (cx, cy, cz + 0.13), 0.08, 0.04, 16, axis="z")
        return build
    fx_part(scene, "FX_hand_h", (cx, cy, cz), hand(R * 0.55, 0.05), hand="h")
    fx_part(scene, "FX_hand_m", (cx, cy, cz), hand(R * 0.85, 0.035), hand="m")
    light(scene, "warm", (cx, cy, cz + 1.0), 4, 4, (1.0, 0.9, 0.7))
    gears = [(0.9, 4.0, -4.9, 0.5, 18, 0.4), (1.75, 3.3, -4.9, 0.32, 12, -0.62), (2.6, 4.2, -4.9, 0.42, 15, 0.48), (-5.4, 3.9, -4.9, 0.6, 22, -0.3)]
    mn, mx = bx(room, "Gear_Box")
    gears += [(-6.4, mx[1] + 0.38, mx[2] - 0.3, 0.35, 12, 0.9), (-5.6, mx[1] + 0.38, mx[2] - 0.3, 0.25, 9, -1.26)]
    for i, (gx, gy, gz, r, teeth, spin) in enumerate(gears):
        fx_part(scene, f"FX_gear_{i}", (gx, gy, gz), lambda t, gx=gx, gy=gy, gz=gz, r=r, teeth=teeth: gear(t, "brass" if teeth % 2 == 0 else "bronze", (gx, gy, gz), r, teeth, 0.07), spin=spin)
    rbox(b, "iron", mn, mx, 0.04, 3)
    for k in range(3): band(b, "brass", ((mn[0] + mx[0]) / 2, 0.3 + k * 0.4, (mn[2] + mx[2]) / 2), (mx[0] - mn[0]) / 2, (mx[2] - mn[2]) / 2, 0.04, "xz", 0.04, 0.01)
    for x in (mn[0] + 0.08, mx[0] - 0.08):
        for y in (mn[1] + 0.1, mx[1] - 0.1): stud(b, "iron", (x, y, mx[2] + 0.002), (0, 0, 1), 0.02)
    cyl(b, "glass", ((mn[0] + mx[0]) / 2, 1.0, mx[2] + 0.005), 0.18, 0.02, 20, axis="z"); torus(b, "brass", ((mn[0] + mx[0]) / 2, 1.0, mx[2] + 0.015), 0.18, 0.015, "z", 20, 4)
    gear(b, "bronze", ((mn[0] + mx[0]) / 2, 1.0, mx[2] - 0.03), 0.14, 10, 0.02)
    cyl(b, "iron", (-6.0, mx[1], mx[2] - 0.3), 0.05, 0.4, 8)
    for sid in ("Landing",):
        mn, mx = bx(room, sid)
        rbox(b, "stone", mn, (mx[0], mx[1] - 0.06, mx[2]), 0.03, 4, noise=0.004)
        rbox(b, "marble", (mn[0] - 0.02, mx[1] - 0.06, mn[2]), (mx[0], mx[1], mx[2] + 0.04), 0.02, 3)
    mn, mx = bx(room, "Landing")
    for k in range(9):
        x = mn[0] + 0.15 + k * (mx[0] - mn[0] - 0.3) / 8
        lathe(b, "wood_dark", (x, mx[1], mx[2] - 0.06), [(0.0, 0), (0.05, 0), (0.035, 0.06), (0.06, 0.25), (0.03, 0.5), (0.045, 0.6), (0.03, 0.75), (0.0, 0.75)], 10)
    tube(b, "wood_dark", [(mn[0] + 0.1, mx[1] + 0.8, mx[2] - 0.06), (mx[0] - 0.1, mx[1] + 0.8, mx[2] - 0.06)], 0.045, 8)
    def bell_part(t):
        bell(t, -4.6, 4.1, -0.8)
        plank(t, "wood_dark", (-5.1, 4.13, -0.87), (-4.1, 4.27, -0.73), 140, 0.008, 0.02)
        for xx in (-4.95, -4.25): band(t, "iron", (xx, 4.2, -0.8), 0.07, 0.07, 0.02, "yz", 0.04, 0.01)
        sphere(t, "bronze", (-4.6, 3.5, -0.8), 0.07, (1, 1, 1), 10, 6)
    fx_part(scene, "FX_bell", (-4.6, 4.2, -0.8), bell_part, swing=0.08)
    cyl(b, "iron", (-4.6, 4.27, -0.8), 0.03, H - 4.27, 6)
    tube(b, "sheet", bez((-4.2, 4.15, -0.8), (-4.0, 3.0, -0.6), (-4.1, 2.0, -0.5), (-4.05, 1.1, -0.5), 14), 0.018, 5)
    def pendulum(t):
        cyl(t, "brass", (-2.2, 0.5, -4.6), 0.015, 0.75, 6)
        cyl(t, "brass", (-2.2, 0.45, -4.6), 0.28, 0.04, 32, axis="z")
        torus(t, "brass", (-2.2, 0.45, -4.58), 0.28, 0.02, "z", 32, 5)
    fx_part(scene, "FX_pendulum", (-2.2, 1.25, -4.6), pendulum, swing=0.22)
    rbox(b, "wood_dark", (-3.0, 1.2, -4.98), (-1.4, 1.3, -4.4), 0.02, 2)
    for xx in (-2.9, -1.5): prism(b, "wood_dark", [(-4.98, 1.2), (-4.5, 1.2), (-4.98, 0.8)], xx - 0.03, xx + 0.03, "zy", 0.006)
    portrait(b, -6.85, 2.6, 1.2, 0.8, 1.0, nx=1, nz=0)
    B(b, "rug", c=(-2.4, 0.012, 2.2), s=(3.2, 0.02, 2.2), bevel=0)
    for x, z in ((-0.5, 1.0), (3.5, 2.5)):
        cyl(b, "black", (x, 3.7, z), 0.006, 1.3, 4)
        sphere(b, "bulb", (x, 3.62, z), 0.06, (1, 1.3, 1), 10, 8)
        light(scene, "bulb", (x, 3.5, z), 8, 9)
    light(scene, "warm", (1.8, 3.4, -3.6), 4, 5)
    light(scene, "warm", (-5.0, 3.0, -0.6), 3, 5)
    light(scene, "fill", (0, 3.5, 3), 6, 16, (0.5, 0.55, 0.9))

DECO = {"dining": deco_dining, "conservatory": deco_conservatory, "attic": deco_attic, "ballroom": deco_ballroom, "clocktower": deco_clocktower, "foyer": deco_foyer, "corridor": deco_corridor, "library": deco_library, "basement": deco_basement, "lab": deco_lab}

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
    for c in room.get("crates", []): build_crate(sc, room, c)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, room["id"] + ".gltf")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLTF_SEPARATE", use_active_scene=True,
                              export_keep_originals=True, export_extras=True, export_apply=True,
                              export_lights=False, export_cameras=False)
    return {"room": room["id"], "objects": len(sc.objects)}

def build_all(only=None):
    MATS.clear()
    return [build_room(r) for r in DATA["rooms"] if not only or r["id"] in only]

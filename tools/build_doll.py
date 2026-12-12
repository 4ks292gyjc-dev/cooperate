# Sculpts the player doll in Blender and exports public/assets/doll.glb.
# Run: GAME_ROOT=<game> blender -b --factory-startup --python tools/build_doll.py
# Same proportions and joints as the placeholder in src/characters.ts (head top at 1.19 before the game's 0.84 scale), so the
# game swings the nodes Leg_L/Leg_R (hip), Arm_L/Arm_R (shoulder) and shows Hat on half the players.
# Materials are named doll_<role>; the game swaps each for the player's own colour (coat, skin, hair, accent, dark, eye, shine).
import bpy, bmesh, os, math
from mathutils import Vector

ROOT = os.environ.get("GAME_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = {"__name__": "mansion_build"}; exec(open(os.path.join(ROOT, "tools", "build_mansion.py")).read(), g)
Batch, lathe, tube, sphere, torus, bez, pw, TO_BL = g["Batch"], g["lathe"], g["tube"], g["sphere"], g["torus"], g["bez"], g["pw"], g["TO_BL"]

COLORS = {"coat": (0.13, 0.12, 0.17), "skin": (0.85, 0.62, 0.48), "hair": (0.1, 0.06, 0.04), "accent": (0.9, 0.35, 0.25),
          "dark": (0.03, 0.025, 0.035), "eye": (0.01, 0.01, 0.012), "shine": (1, 1, 1)}
MATS = {}
def dmat(role):
    if role not in MATS:
        m = bpy.data.materials.new("doll_" + role); m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*COLORS[role], 1)
        MATS[role] = m
    return MATS[role]

def flex_lathe(b, m, center, profile, seg, rmul):
    """Lathe whose radius also depends on the angle: rmul(angle, f) with f = 0..1 up the profile (coat folds, flattened chest)."""
    seg = int(seg * g["DETAIL"])
    bm = bmesh.new(); rings = []
    for i, (r, y) in enumerate(profile):
        f = i / (len(profile) - 1)
        rings.append([bm.verts.new((center[0] + math.cos(a) * r * rmul(a, f)[0], center[1] + y, center[2] + math.sin(a) * r * rmul(a, f)[1]))
                      for a in [2 * math.pi * k / seg for k in range(seg)]])
    for i in range(len(rings) - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    for ring in (rings[0], rings[-1]):
        if len({tuple(round(c, 6) for c in v.co) for v in ring}) > 2: bm.faces.new(ring)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.normal_update()
    b.add(m, bm, True)

def subsurf(b, m, bm, levels=2):
    """Catmull-Clark smooth a coarse cage (boots, mittens)."""
    me = bpy.data.meshes.new("_cage"); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new("_cage", me); bpy.context.scene.collection.objects.link(ob)
    md = ob.modifiers.new("s", "SUBSURF"); md.levels = levels
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    nb = bmesh.new(); nb.from_mesh(ev.to_mesh()); ev.to_mesh_clear()
    bpy.data.objects.remove(ob); bpy.data.meshes.remove(me)
    b.add(m, nb, True)

def cage_box(c, s):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    bmesh.ops.scale(bm, vec=Vector(s), verts=bm.verts); bmesh.ops.translate(bm, vec=Vector(c), verts=bm.verts)
    return bm

# ---------------------------------------------------------------- parts (each in its node's local frame, pivot at origin)
def torso(b):
    # coat: flared skirt with soft folds, narrow waist, rounded shoulders, slightly flattened front to back
    prof = [(0.0, 0.24), (0.245, 0.24), (0.25, 0.255), (0.235, 0.3), (0.21, 0.38), (0.185, 0.45), (0.172, 0.5), (0.178, 0.56), (0.18, 0.6),
            (0.168, 0.635), (0.14, 0.66), (0.1, 0.675), (0.0, 0.68)]
    def folds(a, f):
        k = max(0.0, 1 - f * 2.4)  # folds fade out above the hips
        return (1 + 0.05 * k * math.sin(a * 7 + 0.4), 0.86 * (1 + 0.05 * k * math.sin(a * 7 + 0.4)))
    flex_lathe(b, "coat", (0, 0, 0), prof, 18, folds)
    # front opening edge and hem trim
    tube(b, "coat", [(0.0, 0.25, 0.215), (0.0, 0.4, 0.175), (0.0, 0.52, 0.148), (0.0, 0.62, 0.14)], 0.012, 4)
    for yy, zz in ((0.36, 0.188), (0.45, 0.165), (0.54, 0.155)):  # buttons
        sphere(b, "accent", (0.035, yy, zz), 0.02, (1, 1, 0.55), 8, 6)
    for s in (-1, 1):  # pocket flaps
        g["rbox"](b, "coat", (s * 0.15 - 0.055, 0.34, 0.1), (s * 0.15 + 0.055, 0.37, 0.19), 0.01, 2)
    # upturned collar
    lathe(b, "coat", (0, 0.625, 0), [(0.13, 0), (0.125, 0.03), (0.14, 0.07), (0.15, 0.085)], 14)
    # knitted scarf: lumpy loop round the neck, a knot, one tail down the back with fringe
    n = 28
    loop = [(math.cos(2 * math.pi * k / n) * 0.125, 0.69 + 0.012 * math.sin(4 * math.pi * k / n), math.sin(2 * math.pi * k / n) * 0.11) for k in range(n)]
    tube(b, "accent", loop, 0.052, 7, scale=lambda f: 1 + 0.07 * math.sin(f * 2 * math.pi * 9), closed=True)
    sphere(b, "accent", (0.07, 0.66, 0.11), 0.06, (1, 0.9, 0.85), 10, 8)
    tail = bez((0.09, 0.67, -0.1), (0.12, 0.6, -0.17), (0.1, 0.5, -0.2), (0.11, 0.4, -0.2), 12)
    g["sweep"](b, "accent", tail, [(math.cos(a) * 0.05, math.sin(a) * 0.02) for a in [2 * math.pi * k / 10 for k in range(10)]], scale=lambda f: 1 - 0.15 * f, up=(0, 0, 1))
    for k in range(5):
        x = 0.075 + k * 0.018
        tube(b, "accent", [(x, 0.405, -0.2), (x + 0.004, 0.37, -0.2 - 0.004 * (k % 2))], 0.006, 3)

def leg(b):
    tube(b, "dark", [(0, 0.0, 0), (0, -0.12, 0.005), (0, -0.22, 0)], 0.062, 7, scale=lambda f: 1 - 0.18 * f)
    torus(b, "dark", (0, -0.2, 0), 0.056, 0.012, "y", 12, 3)  # boot cuff
    bm = cage_box((0, -0.275, 0.025), (0.12, 0.09, 0.2))
    for v in bm.verts:
        if v.co.z > 0.07: v.co.y -= 0.012; v.co.x *= 0.9      # toe dips and narrows
        if v.co.y > -0.25: v.co.x *= 0.85; v.co.z = v.co.z * 0.7 - 0.005  # ankle tucks in
    subsurf(b, "dark", bm, 2)
    g["rbox"](b, "eye", (-0.058, -0.325, -0.075), (0.058, -0.305, 0.13), 0.01, 2)  # sole

def arm(s):
    def build(b):
        path = bez((0, 0.02, 0), (s * 0.03, -0.05, 0), (s * 0.04, -0.15, 0.01), (s * 0.03, -0.25, 0.02), 12)
        tube(b, "coat", path, 0.056, 7, scale=lambda f: pw(f, [(0, 1.05), (0.15, 0.95), (0.7, 1.0), (1, 1.22)]))
        sphere(b, "coat", (0, 0.015, 0), 0.062, (1, 1, 1), 10, 8)  # shoulder cap
        torus(b, "dark", (s * 0.03, -0.25, 0.02), 0.062, 0.01, "y", 12, 3)  # cuff
        bm = cage_box((s * 0.03, -0.3, 0.025), (0.08, 0.1, 0.07))  # mitten
        for v in bm.verts:
            if v.co.y < -0.32: v.co.x *= 0.85; v.co.z *= 0.9
        subsurf(b, "skin", bm, 2)
        sphere(b, "skin", (s * 0.03 - s * 0.0, -0.285, 0.06), 0.02, (0.8, 1.3, 0.8), 8, 6)  # thumb
    return build

def head(b):
    # slightly wide, soft-jawed head; nose and ears just suggested
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=28, radius=0.25)
    for v in bm.verts:
        y = v.co.z  # uvsphere is z-up here; treat z as height before mapping
        k = max(0.0, -y / 0.25)
        v.co.x *= 1.04 + 0.04 * k; v.co.y *= 0.98 + 0.03 * k; v.co.z *= 0.95
    for v in bm.verts: v.co = Vector((v.co.x, v.co.z, -v.co.y))  # z-up -> y-up, face toward +z
    b.add("skin", bm, True)
    sphere(b, "skin", (0, -0.035, 0.24), 0.022, (1.1, 0.9, 0.8), 8, 6)
    for s in (-1, 1):
        sphere(b, "skin", (s * 0.255, -0.01, 0.0), 0.045, (0.45, 0.9, 0.8), 8, 6)
        sphere(b, "eye", (s * 0.09, -0.015, 0.228), 0.034, (1, 1.15, 0.5), 10, 8)
        sphere(b, "shine", (s * 0.09 + 0.011, -0.002, 0.244), 0.009, (1, 1, 0.5), 6, 4)
        tube(b, "hair", bez((s * 0.05, 0.05, 0.236), (s * 0.08, 0.065, 0.24), (s * 0.11, 0.062, 0.232), (s * 0.13, 0.05, 0.22), 6), 0.007, 3)  # brows
    # hair: a cap that sits on the skull and falls lower at the back, then a fringe of tapered locks
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=24, radius=0.268)
    for v in bm.verts:
        h, x, z = v.co.z, v.co.x, -v.co.y  # height, side, front
        front = max(0.0, z / 0.268)
        cut = -0.06 - 0.12 * max(0.0, -z / 0.268) + 0.13 * front  # nape low, hairline high at the front
        t = min(1.0, max(0.0, (h - cut + 0.03) / 0.05)); t = t * t * (3 - 2 * t)
        k = 0.86 + 0.14 * t  # below the hairline the cap sinks under the skin, so its edge reads as a soft line
        v.co = Vector((x * 1.03 * k, h * k + 0.012, z * k - 0.012))
    b.add("hair", bm, True)
    for k in range(7):
        a = -0.9 + k * 1.8 / 6
        x0, z0 = math.sin(a) * 0.2, math.cos(a) * 0.2
        lock = bez((x0 * 0.6, 0.24, z0 * 0.3), (x0 * 1.05, 0.22, z0 * 1.1), (x0 * 1.15, 0.13, z0 * 1.22), (x0 * 1.1 + math.sin(a) * 0.02, 0.06 + 0.02 * abs(math.sin(k * 1.7)), z0 * 1.18), 10)
        tube(b, "hair", lock, 0.058, 6, scale=lambda f: pw(f, [(0, 0.9), (0.45, 1.0), (1, 0.25)]))
    for s in (-1, 1):  # side locks over the ears
        tube(b, "hair", bez((s * 0.22, 0.12, 0.05), (s * 0.27, 0.05, 0.06), (s * 0.27, -0.05, 0.05), (s * 0.24, -0.11, 0.07), 10), 0.04, 6,
             scale=lambda f: pw(f, [(0, 1.0), (1, 0.2)]))

def hat(b):
    # low bowler: brim curls up at the sides, rounded crown, band in the player colour
    n = int(28 * g["DETAIL"]); bm = bmesh.new(); rings = []
    prof = [(0.17, 0.0), (0.24, -0.004), (0.285, 0.0), (0.3, 0.012), (0.292, 0.024), (0.27, 0.016), (0.2, 0.012), (0.17, 0.012)]
    for r, y in prof:
        rings.append([bm.verts.new((math.cos(a) * r, y + (0.025 * abs(math.cos(a)) ** 2 if r > 0.25 else 0), math.sin(a) * r * 0.96)) for a in [2 * math.pi * k / n for k in range(n)]])
    for i in range(len(rings)):
        r0, r1 = rings[i], rings[(i + 1) % len(rings)]
        for k in range(n): bm.faces.new((r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.normal_update()
    b.add("dark", bm, True)
    lathe(b, "dark", (0, 0.005, 0), [(0.2, 0), (0.205, 0.04), (0.195, 0.07), (0.17, 0.095), (0.12, 0.115), (0.06, 0.122), (0.0, 0.124)], 24)
    lathe(b, "accent", (0, 0.008, 0), [(0.204, 0), (0.209, 0.004), (0.209, 0.034), (0.204, 0.038)], 24)

# ---------------------------------------------------------------- assemble and export
def node(scene, name, at, build, parent=None):
    ob = bpy.data.objects.new(name, None); scene.collection.objects.link(ob)
    ob.location = (at[0], -at[2], at[1])
    if parent: ob.parent = parent; ob.location = Vector(ob.location) - parent.matrix_world.translation
    bpy.context.view_layer.update()
    if build:
        b = Batch(); build(b)
        for m, bm in b.bms.items():
            bmesh.ops.transform(bm, matrix=TO_BL, verts=bm.verts)
            me = bpy.data.meshes.new(f"{name}_{m}"); bm.to_mesh(me); bm.free()
            me.materials.append(dmat(m))
            mo = bpy.data.objects.new(f"{name}_{m}", me); scene.collection.objects.link(mo); mo.parent = ob
        b.bms = {}
    return ob

sc = bpy.data.scenes.new("Doll"); bpy.context.window.scene = sc
root = node(sc, "Doll", (0, 0, 0), torso)
for s, nm in ((-1, "L"), (1, "R")):
    node(sc, f"Leg_{nm}", (s * 0.09, 0.32, 0), leg, root)
    node(sc, f"Arm_{nm}", (s * 0.2, 0.6, 0), arm(s), root)
hd = node(sc, "Head", (0, 0.9, 0), head, root)
node(sc, "Hat", (0, 1.06, 0), hat, hd)
out = os.path.join(ROOT, "public", "assets", "doll.glb")
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_active_scene=True, export_apply=True, export_lights=False, export_cameras=False)
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in sc.objects if o.type == "MESH")
print("DOLL", out, "tris", tris)

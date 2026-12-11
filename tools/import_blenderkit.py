# Run inside Blender after downloading the BlenderKit materials (1K) with the add-on.
# Pulls their colour / normal / roughness maps out of the downloaded .blend files and writes them over
# public/assets/tex/<name>_{c,n,r}.jpg, the same files tools/textures.py makes as procedural fallbacks.
import bpy, glob, os
import numpy as np

ROOT = os.environ.get("GAME_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEX = os.path.join(ROOT, "public", "assets", "tex")
BK = os.path.expanduser("~/blenderkit_data/materials")

# downloaded folder prefix -> game texture name(s) and colour multiplier
PICKS = {
    "old-painted-parq": [("wood_floor", (1, 1, 1))],
    "fine-grained-woo": [("dark_wood", (0.55, 0.42, 0.33))],   # darkened: furniture tints it brighter per material
    "old-bricks": [("stone_brick", (0.9, 0.85, 0.82))],
    "medieval-blocks-": [("flagstone", (0.8, 0.8, 0.82))],
    "white-bathroom-t": [("lab_tile", (0.78, 0.86, 0.84))],
    "concrete-wall-00": [("lab_wall", (0.7, 0.78, 0.76))],
    "classic-damask-w": [("paper_violet", (0.5, 0.4, 0.68)), ("paper_green", (0.4, 0.56, 0.45)), ("paper_red", (0.68, 0.33, 0.33))],
}

def find_img(mat, *words):
    for n in mat.node_tree.nodes:
        if n.type == 'TEX_IMAGE' and n.image and any(w in n.image.name.lower() for w in words):
            return n.image
    return None

def px(img, size=1024):
    im = img.copy(); im.scale(size, size)
    a = np.array(im.pixels[:], dtype=np.float32).reshape(size, size, 4)
    bpy.data.images.remove(im)
    return a

def save(arr, name):
    h, w = arr.shape[:2]
    im = bpy.data.images.new(name, w, h)
    im.pixels.foreach_set(np.clip(arr, 0, 1).astype(np.float32).ravel())
    im.filepath_raw = os.path.join(TEX, name + ".jpg"); im.file_format = 'JPEG'
    im.save(); bpy.data.images.remove(im)

def run():
    done = []
    for f in glob.glob(BK + "/*/*_1K_*.blend"):
        key = os.path.basename(os.path.dirname(f)).split("_")[0]
        if key not in PICKS: continue
        with bpy.data.libraries.load(f) as (src, dst):
            dst.materials = list(src.materials)
        mat = next(m for m in dst.materials if m and m.node_tree)
        col = find_img(mat, "diffuse", "basecolor", "base_color", "_col", "_diff")
        nor = find_img(mat, "normal", "_nor")
        rough = find_img(mat, "rough")
        ao = find_img(mat, "_ao")
        c = px(col)
        if ao is not None: c[..., :3] *= px(ao)[..., :1]
        n, r = px(nor), px(rough)
        for name, tint in PICKS[key]:
            cc = c.copy(); cc[..., :3] *= np.array(tint, dtype=np.float32)
            save(cc, f"{name}_c"); save(n, f"{name}_n"); save(r, f"{name}_r")
            done.append(name)
        for m in dst.materials: bpy.data.materials.remove(m)
    return done


# Tileable procedural textures (color / normal / roughness) painted with numpy, saved as JPG.
# Placeholder until photo-scanned materials (Poliigon / BlenderKit) replace them: same file names, same slots.
# Run inside Blender (needs bpy for saving images). Output: public/assets/tex/<name>_{c,n,r}.jpg
import numpy as np, bpy, os

def rng(seed): return np.random.default_rng(seed)

def vnoise(n, cells, seed, cy=None):
    """Periodic value noise, n x n, smooth, tileable. cells may differ per axis (cy) for streaks."""
    cy = cy or cells
    g = rng(seed).random((cy, cells))
    ys = np.arange(n) * cy / n; xs = np.arange(n) * cells / n
    y0 = np.floor(ys).astype(int); x0 = np.floor(xs).astype(int)
    fy = ys - y0; fx = xs - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    y1 = (y0 + 1) % cy; x1 = (x0 + 1) % cells
    a = g[np.ix_(y0, x0)]; b = g[np.ix_(y0, x1)]; c = g[np.ix_(y1, x0)]; d = g[np.ix_(y1, x1)]
    fx = fx[None, :]; fy = fy[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy

def fbm(n, cells, seed, octaves=5, cy=None):
    out = np.zeros((n, n)); amp = 1; tot = 0
    for o in range(octaves):
        out += amp * vnoise(n, cells * 2 ** o, seed + o * 17, (cy or cells) * 2 ** o); tot += amp; amp *= 0.5
    return out / tot

def normal_from_height(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    nz = np.ones_like(h)
    l = np.sqrt(dx * dx + dy * dy + nz * nz)
    return np.stack([(-dx / l) * 0.5 + 0.5, (dy / l) * 0.5 + 0.5, (nz / l) * 0.5 + 0.5], -1)

def lerp3(a, b, t): return np.asarray(a)[None, None, :] * (1 - t[..., None]) + np.asarray(b)[None, None, :] * t[..., None]

def srgb(c): return np.clip(c, 0, 1)

def save(name, arr, out_dir):
    arr = np.clip(arr, 0, 1)
    if arr.ndim == 2: arr = np.stack([arr] * 3, -1)
    h, w, _ = arr.shape
    img = bpy.data.images.get(name) or bpy.data.images.new(name, w, h, alpha=False)
    if img.size[0] != w or img.size[1] != h: img.scale(w, h)
    rgba = np.concatenate([arr[::-1], np.ones((h, w, 1))], -1).astype(np.float32)  # Blender rows go bottom-up
    img.pixels.foreach_set(rgba.ravel())
    path = os.path.join(out_dir, name + ".jpg")
    img.filepath_raw = path; img.file_format = "JPEG"
    img.save()
    return path

# ---------------------------------------------------------------- materials
def wood_floor(n=1024):
    planks = 6; ph = n // planks
    col = np.zeros((n, n, 3)); hgt = np.zeros((n, n)); rough = np.zeros((n, n))
    grain = fbm(n, 3, 11, 5, cy=48)
    fine = fbm(n, 64, 12, 3)
    r = rng(5)
    for i in range(planks):
        y0, y1 = i * ph, (i + 1) * ph
        cut = r.integers(0, n)          # one butt joint per row, staggered
        for seg, (a, b) in enumerate([(0, cut), (cut, n)]):
            if b <= a: continue
            tone = r.uniform(-0.08, 0.08); warm = r.uniform(-0.03, 0.03)
            g = grain[y0:y1, a:b]
            base = lerp3((0.30 + tone, 0.17 + tone * 0.8 + warm, 0.09 + tone * 0.5), (0.18 + tone, 0.09 + tone * 0.6, 0.05), g)
            col[y0:y1, a:b] = base
            hgt[y0:y1, a:b] = 0.6 + g * 0.2
            rough[y0:y1, a:b] = 0.55 + g * 0.25
        col[y0:y0 + 3, :] *= 0.35; hgt[y0:y0 + 3, :] = 0.0     # plank seams
        col[y0:y1, max(cut - 2, 0):cut + 1] *= 0.4; hgt[y0:y1, max(cut - 2, 0):cut + 1] = 0.1
    wear = fbm(n, 4, 21, 4)
    col *= (0.85 + wear * 0.25)[..., None]
    col *= (0.95 + fine * 0.1)[..., None]
    return srgb(col), normal_from_height(hgt + fine * 0.05, 6), np.clip(rough + wear * 0.1, 0, 1)

def dark_wood(n=1024):
    grain = fbm(n, 2, 31, 6, cy=40)
    col = lerp3((0.22, 0.11, 0.06), (0.10, 0.05, 0.03), grain)
    pores = fbm(n, 128, 32, 2)
    col *= (0.9 + pores * 0.15)[..., None]
    return srgb(col), normal_from_height(grain * 0.3 + pores * 0.05, 4), 0.45 + grain * 0.3

def wallpaper(n, base, ink, seed, stripes=True):
    y, x = np.mgrid[0:n, 0:n] / n
    u = x * 2 * np.pi * 4; v = y * 2 * np.pi * 3
    # damask-like motif: symmetric lobes from interfering cosines
    m = np.cos(u) * 0.5 + np.cos(v + np.cos(u) * 1.4) * 0.5
    m += 0.35 * np.cos(2 * u) * np.cos(2 * v)
    motif = np.clip((m - 0.55) * 4, 0, 1)
    if stripes:
        s = (np.abs(((x * 8) % 1) - 0.5) < 0.04).astype(float)
        motif = np.maximum(motif, s * 0.8)
    col = lerp3(base, ink, motif * 0.55)
    # aging: water stains, darker toward the bottom, faint grime
    stain = fbm(n, 3, seed, 5)
    col *= (0.82 + stain * 0.3)[..., None]
    col *= (1.0 - np.clip((y - 0.55), 0, 1) * 0.25)[..., None]
    paper = fbm(n, 96, seed + 1, 2)
    return srgb(col), normal_from_height(motif * 0.4 + paper * 0.15, 2.5), 0.85 - motif * 0.15

def stone_brick(n=1024):
    rows = 8; bh = n // rows; bw = n // 4
    col = np.zeros((n, n, 3)); hgt = np.zeros((n, n))
    r = rng(41); grit = fbm(n, 16, 42, 4); big = fbm(n, 3, 43, 4)
    for i in range(rows):
        off = (bw // 2) * (i % 2)
        for j in range(5):
            a = j * bw - off; b = a + bw
            tone = r.uniform(-0.06, 0.06)
            ys = slice(i * bh, (i + 1) * bh)
            for xa, xb in [(max(a, 0), min(b, n)), (n + a, n) if a < 0 else (0, 0)]:
                if xb <= xa: continue
                col[ys, xa:xb] = (0.36 + tone, 0.33 + tone, 0.30 + tone)
                hgt[ys, xa:xb] = 0.8
            # mortar
            ax = a % n
            col[ys, max(ax - 4, 0):ax + 4] = (0.20, 0.19, 0.17); hgt[ys, max(ax - 4, 0):ax + 4] = 0.1
        col[i * bh:i * bh + 6] = (0.20, 0.19, 0.17); hgt[i * bh:i * bh + 6] = 0.1
    col *= (0.75 + grit * 0.35 + big * 0.15)[..., None]
    damp = np.clip(fbm(n, 2, 44, 3) - 0.45, 0, 1) * 1.2
    col = col * (1 - damp[..., None] * 0.35) + damp[..., None] * np.array([0.02, 0.05, 0.03])
    return srgb(col), normal_from_height(hgt + grit * 0.25, 5), np.clip(0.9 - damp * 0.5, 0, 1)

def flagstone(n=1024):
    col = np.zeros((n, n, 3)); hgt = np.full((n, n), 0.7)
    r = rng(51); grit = fbm(n, 24, 52, 4)
    cells = 4; c = n // cells
    for i in range(cells):
        for j in range(cells):
            tone = r.uniform(-0.07, 0.07)
            col[i * c:(i + 1) * c, j * c:(j + 1) * c] = (0.30 + tone, 0.29 + tone, 0.27 + tone)
    for k in range(cells):
        col[k * c:k * c + 8] *= 0.35; hgt[k * c:k * c + 8] = 0
        col[:, k * c:k * c + 8] *= 0.35; hgt[:, k * c:k * c + 8] = 0
    col *= (0.7 + grit * 0.45)[..., None]
    wet = np.clip(fbm(n, 3, 53, 4) - 0.55, 0, 1) * 2
    return srgb(col * (1 - wet[..., None] * 0.3)), normal_from_height(hgt + grit * 0.3, 5), np.clip(0.85 - wet * 0.7, 0.1, 1)

def lab_tile(n=1024):
    t = 8; c = n // t
    y, x = np.mgrid[0:n, 0:n]
    grout = ((x % c) < 6) | ((y % c) < 6)
    grime = fbm(n, 4, 61, 5)
    col = np.where(grout[..., None], np.array([0.25, 0.27, 0.25]), np.array([0.62, 0.68, 0.64]))
    col = col * (0.7 + grime[..., None] * 0.4)
    chk = (((x // c) + (y // c)) % 2 == 0)
    col[chk] *= 0.93
    hgt = np.where(grout, 0.0, 0.8) + grime * 0.05
    return srgb(col), normal_from_height(hgt, 4), np.where(grout, 0.9, 0.25 + grime * 0.3)

def lab_wall(n=1024):
    y, x = np.mgrid[0:n, 0:n] / n
    panel = ((np.abs((x * 4) % 1 - 0.5) > 0.485) | (np.abs((y * 2) % 1 - 0.5) > 0.49)).astype(float)
    grime = fbm(n, 3, 71, 5)
    col = lerp3((0.30, 0.38, 0.34), (0.16, 0.20, 0.18), panel)
    col *= (0.75 + grime * 0.4)[..., None]
    rivets = ((np.abs((x * 16) % 1 - 0.5) < 0.04) & (np.abs((y * 4) % 1 - 0.5) > 0.46)).astype(float)
    return srgb(col), normal_from_height(-panel * 0.5 + rivets * 0.6 + grime * 0.05, 4), 0.55 + grime * 0.3

def rug(n=1024):
    y, x = np.mgrid[0:n, 0:n] / n
    d = np.maximum(np.abs(x - 0.5), np.abs(y - 0.5))
    border = ((d > 0.40) & (d < 0.47)).astype(float)
    edge = (d > 0.475).astype(float)
    rad = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2)
    medal = np.clip(1 - np.abs(rad - 0.16) * 40, 0, 1) + np.clip(1 - rad * 9, 0, 1)
    ang = np.arctan2(y - 0.5, x - 0.5)
    petals = np.clip(np.cos(ang * 8) * 0.5 + 0.5 - np.abs(rad - 0.25) * 8, 0, 1)
    orn = np.clip(np.cos(x * 2 * np.pi * 24) * np.cos(y * 2 * np.pi * 24), 0, 1) * border
    col = np.ones((n, n, 3)) * np.array([0.32, 0.05, 0.07])
    col = lerp3((0.32, 0.05, 0.07), (0.55, 0.38, 0.16), np.clip(medal + petals * 0.8 + orn, 0, 1))
    col = col * (1 - border[..., None] * 0.35) + border[..., None] * np.array([0.04, 0.05, 0.12])
    col = col * (1 - edge[..., None]) + edge[..., None] * np.array([0.50, 0.40, 0.25])
    fibre = fbm(n, 128, 81, 2); wear = fbm(n, 3, 82, 4)
    col *= (0.8 + fibre * 0.25)[..., None] * (0.8 + wear * 0.3)[..., None]
    return srgb(col), normal_from_height(fibre * 0.4, 3), np.full((n, n), 0.95)

def ground(n=1024):
    """Night garden ground: patchy dark grass, bare earth, fallen leaves."""
    patch = fbm(n, 4, 301, 5); fine = fbm(n, 96, 302, 3); blades = fbm(n, 256, 303, 2)
    earth = np.clip((patch - 0.52) * 6, 0, 1)
    col = lerp3((0.12, 0.15, 0.085), (0.19, 0.145, 0.10), earth)
    col = col * (0.55 + 0.9 * fine[..., None]) * (0.75 + 0.5 * blades[..., None])
    r = rng(304); leaves = np.zeros((n, n)); k = r.integers(0, n, size=(2500, 2)); leaves[k[:, 0], k[:, 1]] = 1
    leaves = np.maximum(leaves, np.roll(leaves, 1, 0)); leaves = np.maximum(leaves, np.roll(leaves, 1, 1))
    col = col * (1 - leaves[..., None] * 0.6) + leaves[..., None] * np.array([0.42, 0.26, 0.12]) * 0.6
    hgt = fine * 0.6 + blades * 0.4 - earth * 0.3
    return srgb(col), normal_from_height(hgt, 3.0), np.clip(0.85 + fine * 0.1, 0, 1)

def sky(w=2048, h=1024):
    """Painted backdrop seen through windows: just after sunset (blue hour)."""
    y, x = np.mgrid[0:h, 0:w]; v = y / h; u = x / w
    t = np.clip(v, 0, 1)
    col = lerp3((0.04, 0.05, 0.14), (0.16, 0.18, 0.40), np.clip(t * 1.3, 0, 1))
    col = col * 1 + np.clip((t - 0.55) * 2.2, 0, 1)[..., None] ** 2 * (np.array([0.55, 0.32, 0.38]) - col)
    col = col + np.clip((t - 0.78) * 4.5, 0, 1)[..., None] ** 2 * (np.array([0.85, 0.52, 0.32]) - col) * 0.8
    r = rng(91)
    stars = np.zeros((h, w)); k = r.integers(0, [h // 2, w], size=(700, 2)); stars[k[:, 0], k[:, 1]] = r.random(700)
    col += (stars * (1 - t) ** 2)[..., None] * 0.9
    # moon with a soft halo
    mx, my, mr = 0.72 * w, 0.22 * h, 34
    dd = np.sqrt((x - mx) ** 2 + (y - my) ** 2)
    col += np.clip(1 - dd / (mr * 6), 0, 1)[..., None] ** 2 * np.array([0.25, 0.28, 0.40])
    disc = np.clip((mr - dd) / 2, 0, 1)
    crater = fbm(256, 6, 92, 3); cs = crater[(y % 256), (x % 256)]
    col = col * (1 - disc[..., None]) + disc[..., None] * (np.array([0.95, 0.93, 0.85]) * (0.85 + cs[..., None] * 0.2))
    # hills and a ragged tree line in silhouette
    hill = 0.80 + 0.04 * np.sin(u * 2 * np.pi * 2 + 1) + 0.02 * np.sin(u * 2 * np.pi * 7)
    trees = fbm(w, 40, 93, 4)[0] * 0.09 + (fbm(w, 160, 94, 2)[0] > 0.6) * 0.03
    line = hill - trees[None, :]
    sil = np.clip((v - line) * h / 2, 0, 1)
    col = col * (1 - sil[..., None]) + sil[..., None] * np.array([0.015, 0.017, 0.03])
    # mist band along the tree line
    mist = np.exp(-((v - hill + 0.03) * 22) ** 2) * (0.5 + fbm(w, 8, 95, 3)[0][None, :] * 0.5)
    col += mist[..., None] * np.array([0.10, 0.10, 0.16])
    return srgb(col)

def build_all(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    made = []
    def put(name, ret):
        c, nrm, r = ret
        made.append(save(name + "_c", c, out_dir)); made.append(save(name + "_n", nrm, out_dir)); made.append(save(name + "_r", r, out_dir))
    put("wood_floor", wood_floor())
    put("dark_wood", dark_wood())
    put("paper_violet", wallpaper(1024, (0.34, 0.30, 0.40), (0.55, 0.47, 0.36), 101))
    put("paper_green", wallpaper(1024, (0.18, 0.26, 0.22), (0.45, 0.42, 0.28), 111, stripes=False))
    put("paper_red", wallpaper(1024, (0.36, 0.12, 0.13), (0.55, 0.40, 0.25), 121))
    put("stone_brick", stone_brick())
    put("flagstone", flagstone())
    put("lab_tile", lab_tile())
    put("lab_wall", lab_wall())
    put("rug", rug())
    put("ground", ground())
    made.append(save("sky_c", sky(), out_dir))
    return made

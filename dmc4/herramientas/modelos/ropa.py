# ropa.py: subdivisión + relieve para la ropa de Nero (mallas de material Lbody y piernas/faldones).
# Soporta stride 20 (UV en +16) y stride 28 (UV en +20, índices de hueso en +16 y pesos en el resto).
# Uso: ropa.py <salida_dir>
import os, sys, struct, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mt_mod import Mod
import armas as A

ARC = 'uPlayerNero.arc'
MODEL = 'model\\game\\pl020\\pl020'
NM = 'model\\game\\pl020\\pl020_01_NM'
# Grupos de material que son ropa: 0x0000 (Lbody), 0x0001, piernas 0x1000/0x1002 (izq) y 0x3000 (der).
# NO se tocan 0x2000 (cabeza, cuernos, torso, brazos) para no deformar la piel.
GRUPOS_ROPA = {0x0000, 0x0001, 0x1000, 0x1002, 0x3000}
SIGMA = 5.0
FUERZA = 0.005  # clothing: ~1 cm sobre un personaje de ~190 unidades (las armas usan 0.0012)
BORDE = 6

def uvo(m):
    return 20 if m['stride'] == 28 else 16

def uv_de(m):
    o = uvo(m)
    return np.nan_to_num(m['vb'][:, o:o + 4].copy().view('<f2').astype(np.float64))

def subdivide(mod, m):
    vb = m['vb']; P = mod.pos(m); o = uvo(m)
    N = vb[:, 8:11].view(np.int8).astype(np.float64) / 127.0
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    T = vb[:, 12:16].view(np.int8).astype(np.float64)
    UV = uv_de(m)
    key = np.round(P / (mod.scale * 1e-5)).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True); weld = weld.ravel()
    copias = {}
    for a, b, c in m['tris']:
        for u, v in ((a, b), (b, c), (c, a)):
            wu, wv = weld[u], weld[v]
            k2 = (wu, wv) if wu < wv else (wv, wu)
            pair = (N[u], N[v]) if wu < wv else (N[v], N[u])
            copias.setdefault(k2, []).append(pair)
    def curva(p0, p1, n0, n1):
        d = p1 - p0; w01, w10 = np.dot(d, n0), np.dot(-d, n1)
        b1 = (2 * p0 + p1 - w01 * n0) / 3; b2 = (2 * p1 + p0 - w10 * n1) / 3
        return (p0 + 3 * b1 + 3 * b2 + p1) / 8
    edges = {}; new_rows = []; base = len(vb)
    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key in edges: return edges[key]
        p0, p1, n0, n1 = P[a], P[b], N[a], N[b]
        wa, wb = weld[a], weld[b]
        lo, hi = (a, b) if wa < wb else (b, a)
        lin = (p0 + p1) / 2; pm = lin; best = -1.0
        for c0, c1 in copias.get((min(wa, wb), max(wa, wb)), [(N[lo], N[hi])]):
            if np.dot(c0, c1) < 0.6: continue
            q = curva(P[lo], P[hi], c0, c1); dd = np.linalg.norm(q - lin)
            if dd > best: best, pm = dd, q
        nm = n0 + n1; nm /= np.linalg.norm(nm) + 1e-9
        # Pesos de hueso: se copian del vértice más cercano a la posición del punto medio (no se mezclan).
        cerca = a if np.linalg.norm(P[a] - pm) <= np.linalg.norm(P[b] - pm) else b
        row = vb[cerca].copy()
        q = np.clip(np.round((pm - mod.bmin) / mod.scale * 32767), -32768, 32767).astype('<i2')
        row[0:6] = q.view(np.uint8)
        row[8:11] = np.clip(np.round(nm * 127), -127, 127).astype(np.int8).view(np.uint8)
        t = (T[a] + T[b]) / 2; row[12:16] = np.clip(np.round(t), -127, 127).astype(np.int8).view(np.uint8)
        row[o:o + 4] = ((UV[a] + UV[b]) / 2).astype('<f2').view(np.uint8)
        idx = base + len(new_rows); new_rows.append(row); edges[key] = idx
        return idx
    tris = []
    for a, b, c in m['tris']:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        tris += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    m['vb'] = np.vstack([vb] + new_rows) if new_rows else vb
    m['tris'] = np.array(tris, np.int64)

def mascara(mallas, W, H):
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
    for m in mallas:
        UV = uv_de(m)
        for t in m['tris']:
            d.polygon([((UV[i, 0] % 1) * W, (UV[i, 1] % 1) * H) for i in t], fill=255)
    for _ in range(BORDE // 2): im = im.filter(ImageFilter.MinFilter(5))
    im = im.filter(ImageFilter.GaussianBlur(BORDE / 2))
    return np.asarray(im, float) / 255

def desplazar(mod, m, h, fuerza):
    vb = m['vb']; P = mod.pos(m); H, W = h.shape
    N = vb[:, 8:11].view(np.int8).astype(float) / 127; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    UV = uv_de(m)
    x = np.clip(UV[:, 0] % 1 * (W - 1), 0, W - 1); y = np.clip(UV[:, 1] % 1 * (H - 1), 0, H - 1)
    x0, y0 = x.astype(int), y.astype(int); x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1); fx, fy = x - x0, y - y0
    hv = h[y0, x0] * (1 - fx) * (1 - fy) + h[y0, x1] * fx * (1 - fy) + h[y1, x0] * (1 - fx) * fy + h[y1, x1] * fx * fy
    q = np.clip(np.round((P + N * (hv * fuerza)[:, None] - mod.bmin) / mod.scale * 32767), -32768, 32767).astype('<i2')
    vb[:, 0:6] = q.view(np.uint8).reshape(-1, 6)

def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    ents = A.leer_arc(os.path.join(A.RESP, ARC))
    x = [d for p, t, d in ents if p == MODEL and t == A.MOD][0]
    nm_img, fmt = A.tex_a_imagen([d for p, t, d in ents if p == NM and t == A.TEX][0])
    print('NM formato', hex(fmt), nm_img.size)
    h = A.alturas(nm_img)
    mod = Mod(x)
    sel = [m for m in mod.meshes if m['stride'] in (20, 28) and struct.unpack_from('<H', m['raw'], 4)[0] in GRUPOS_ROPA]
    print('mallas de ropa:', len(sel), 'vertices', sum(m['nv'] for m in sel))
    info = []
    ids = {id(m) for m in sel}
    for i, m in enumerate(mod.meshes):
        if id(m) not in ids: continue
        tri0 = len(m['tris']); h_m = h * mascara([m], h.shape[1], h.shape[0])
        for _ in range(2): subdivide(mod, m)
        if len(m['vb']) > 65000: raise SystemExit('demasiados vertices en malla %d' % i)
        desplazar(mod, m, h_m, FUERZA * mod.scale)
        info.append(dict(malla=i, tris_antes=tri0, tris_despues=len(m['tris']), vertices=len(m['vb'])))
        print('malla', i, tri0, '->', len(m['tris']), flush=True)
    nuevo = mod.write(); Mod(nuevo)  # comprobación: releer
    open(os.path.join(out, 'pl020.mod'), 'wb').write(nuevo)
    json.dump(info, open(os.path.join(out, 'informe_ropa.json'), 'w'), indent=1)
    print('mod nuevo', len(nuevo), 'bytes; mallas', len(info))

if __name__ == '__main__':
    main()

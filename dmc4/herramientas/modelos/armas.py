# armas.py: relieve real (subdivisión + desplazamiento desde el mapa de normales) para todas las armas rígidas.
# Uso: armas.py <salida_dir> [filtro]
import os, sys, struct, zlib, io, glob, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mt_mod import Mod, subdivide_pn, to_obj

G = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/player/')
RESP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'respaldo_arc')
ARCS = ['uPlayerNero.arc', 'uPlayerDante.arc', 'uPlayerLady.arc', 'uPlayerTrish.arc', 'uPlayerVergil.arc']
TEX, MOD = 0x241F5DEB, 0x58A15856
RIGIDO = 0xa8fab019
SIGMA = 5.0      # px: tamaño máximo del relieve que se conserva
FUERZA = 0.0012  # fracción del tamaño del modelo
# Pistolas/escopetas: solo más polígonos (subdivisión lineal, sin curvar ni relieve). Casquillos: redondeo sí.
ARMAS_FUEGO = ('wp000\\wp000', 'wp003\\wp003', 'wp004\\wp004', 'wp010\\wp010', 'wp047\\wp047', 'wp048\\wp048',
               'wp051\\wp051', 'wp052\\wp052', 'wp053\\wp053', 'wp054\\wp054', 'wp055\\wp055')
BORDE = 6        # px: sin relieve cerca de los bordes de cada isla de textura

def leer_arc(path):
    d = open(path, 'rb').read(); n = struct.unpack('<H', d[6:8])[0]; out = []
    for i in range(n):
        e = d[8 + 80 * i: 88 + 80 * i]; p = e[:64].split(b'\0')[0].decode('latin1'); t, cs, ds, off = struct.unpack('<IIII', e[64:80])
        raw = d[off:off + cs]; out.append((p, t, zlib.decompress(raw) if cs != (ds & 0x1FFFFFFF) else raw))
    return out

def tex_a_imagen(x):
    b, c = struct.unpack('<II', x[8:16]); w = (b >> 6) & 0x1FFF; h = (b >> 19) & 0x1FFF; fmt = (c >> 8) & 0xFF
    fcc, bs = {0x13: (b'DXT1', 8), 0x17: (b'DXT5', 16), 0x1F: (b'ATI2', 16)}.get(fmt, (None, 0))
    if not fcc: return None, fmt
    off0 = struct.unpack('<I', x[16:20])[0]; size = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * bs
    hdr = struct.pack('<4sIIIIIII44sII4sIIIIIIIIII', b'DDS ', 124, 0x1007 | 0x80000, h, w, size, 0, 1, b'\0' * 44, 32, 4, fcc, 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
    im = Image.open(io.BytesIO(hdr + x[off0:off0 + size])); im.load(); return im, fmt

def alturas(nm_img):
    im = np.asarray(nm_img.convert('RGB'), float) / 127.5 - 1
    nx, ny = im[..., 0], im[..., 1]; nz = np.sqrt(np.clip(1 - nx**2 - ny**2, 0.05, 1))
    p, q = -nx / nz, -ny / nz; H, W = p.shape
    WX, WY = np.meshgrid(np.fft.fftfreq(W) * 2 * np.pi, np.fft.fftfreq(H) * 2 * np.pi); den = WX**2 + WY**2; den[0, 0] = 1
    Z = (-1j * WX * np.fft.fft2(p) - 1j * WY * np.fft.fft2(q)) / den; Z[0, 0] = 0
    Z *= 1 - np.exp(-(WX**2 + WY**2) * SIGMA**2 / 2)  # paso alto: solo detalle fino
    h = np.real(np.fft.ifft2(Z)); h -= np.median(h); h /= (np.percentile(np.abs(h), 99) + 1e-9)
    return np.clip(h, -1.5, 1.5)

def mascara_islas(mallas, W, H):
    """1 dentro de las islas de UV, bajando a 0 en sus bordes (BORDE px)."""
    im = Image.new('L', (W, H), 0); d = ImageDraw.Draw(im)
    for m in mallas:
        UV = m['vb'][:, 16:20].copy().view('<f2').astype(float)
        for t in m['tris']:
            pts = [((UV[i, 0] % 1) * W, (UV[i, 1] % 1) * H) for i in t]
            d.polygon(pts, fill=255)
    for _ in range(BORDE // 2): im = im.filter(ImageFilter.MinFilter(5))
    im = im.filter(ImageFilter.GaussianBlur(BORDE / 2))
    return np.asarray(im, float) / 255

def desplazar(mod, m, h, fuerza):
    vb = m['vb']; P = mod.pos(m); H, W = h.shape
    N = vb[:, 8:11].view(np.int8).astype(float) / 127; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    UV = vb[:, 16:20].copy().view('<f2').astype(float)
    x = np.clip(UV[:, 0] % 1 * (W - 1), 0, W - 1); y = np.clip(UV[:, 1] % 1 * (H - 1), 0, H - 1)
    x0, y0 = x.astype(int), y.astype(int); x1, y1 = np.minimum(x0 + 1, W - 1), np.minimum(y0 + 1, H - 1); fx, fy = x - x0, y - y0
    hv = h[y0, x0] * (1 - fx) * (1 - fy) + h[y0, x1] * fx * (1 - fy) + h[y1, x0] * (1 - fx) * fy + h[y1, x1] * fx * fy
    q = np.clip(np.round((P + N * (hv * fuerza)[:, None] - mod.bmin) / mod.scale * 32767), -32768, 32767).astype('<i2')
    vb[:, 0:6] = q.view(np.uint8).reshape(-1, 6)

def main():
    out = sys.argv[1]; filtro = sys.argv[2] if len(sys.argv) > 2 else ''
    os.makedirs(out, exist_ok=True); informe = []
    for arc in ARCS:
        src = os.path.join(RESP, arc) if os.path.exists(os.path.join(RESP, arc)) else G + arc
        ents = leer_arc(src); texs = {p: x for p, t, x in ents if t == TEX}
        for p, t, x in ents:
            if t != MOD or not p.startswith('model\\game\\wp') or filtro not in p: continue
            carpeta = p.rsplit('\\', 1)[0] + '\\'
            nms = [k for k in texs if k.startswith(carpeta) and k.endswith('_NM')]
            bms = [k for k in texs if k.startswith(carpeta) and k.endswith('_BM')]
            mod = Mod(x)
            rig = [m for m in mod.meshes if m['fmt'] == RIGIDO]
            if len(nms) != 1 or not rig:
                informe.append(dict(modelo=p, arc=arc, estado='saltado', motivo='NM=%d mallas_rigidas=%d' % (len(nms), len(rig)))); continue
            nm_img, fmt = tex_a_imagen(texs[nms[0]])
            if nm_img is None: informe.append(dict(modelo=p, arc=arc, estado='saltado', motivo='formato NM %x' % fmt)); continue
            h = alturas(nm_img); h *= mascara_islas(rig, h.shape[1], h.shape[0])
            tri0 = sum(len(m['tris']) for m in rig)
            lv = 3 if tri0 < 2500 else 2
            nombre = p.replace('\\', '__')
            to_obj(mod, os.path.join(out, nombre + '_orig.obj'))
            fuego = p.endswith(ARMAS_FUEGO)
            for _ in range(lv):
                for m in rig: subdivide_pn(mod, m, curvar=not fuego)
            if max(len(m['vb']) for m in rig) > 65000: informe.append(dict(modelo=p, arc=arc, estado='saltado', motivo='demasiados vértices')); continue
            if not fuego:
                for m in rig: desplazar(mod, m, h, FUERZA * mod.scale)
            nuevo = mod.write(); Mod(nuevo)
            open(os.path.join(out, nombre + '.mod'), 'wb').write(nuevo)
            to_obj(mod, os.path.join(out, nombre + '.obj'))
            if bms:
                im, _ = tex_a_imagen(texs[bms[0]])
                if im: im.convert('RGB').save(os.path.join(out, nombre + '_BM.png'))
            tri1 = sum(len(m['tris']) for m in rig)
            informe.append(dict(modelo=p, arc=arc, estado='ok', modo='solo poligonos' if fuego else 'relieve', tri_antes=tri0, tri_despues=tri1, niveles=lv, nm=nms[0]))
            print('ok', p, tri0, '->', tri1, flush=True)
    json.dump(informe, open(os.path.join(out, 'informe.json'), 'w'), indent=1, ensure_ascii=False)
    print('hechas', sum(1 for r in informe if r['estado'] == 'ok'), 'saltadas', sum(1 for r in informe if r['estado'] != 'ok'))

if __name__ == '__main__':
    main()

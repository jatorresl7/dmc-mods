# generar_ra.py <arc> <nombre_base> <salida_dir> [--png]
# Genera la textura de material extra (.ra) de una textura del juego, p. ej. nombre_base = st300-t-w00
# (usa st300-t-w00_BM y, si existe, st300-t-w00_NM del mismo .arc).
#   R = rugosidad, G = AO, B = altura, A = 255 (hay datos).
# Altura: integración del mapa de normales (Frankot y Chellappa 1988, por FFT). AO: cuánto está cada punto por debajo
# de su entorno a dos escalas. Sin mapa de normales, la altura sale de la luminancia del color.
# Salida: <salida_dir>/<huella>.ra con huella = FNV-1a 64 del mip0 del _BM (la misma que calcula el addon).
# Formato .ra: 'RA01', ancho, alto, mips (uint32 LE) y la cadena de mips en RGBA8.
import struct, zlib, sys, os, ctypes, subprocess
import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
AO_MIN = 0.35          # lo más oscuro que puede quedar el AO
RUG_PIEDRA, RUG_MUSGO = 0.60, 0.95

def fnv(b):
    so = os.path.join(AQUI, 'libfnv.so')
    if not os.path.exists(so):
        subprocess.check_call(['gcc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(AQUI, '..', 'texturas', 'fnv.c')])
    lib = ctypes.CDLL(so); lib.fnv.restype = ctypes.c_uint64; lib.fnv.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    return lib.fnv(b, len(b))

def leer_arc(arc, nombre):
    d = open(arc, 'rb').read(); _, n = struct.unpack('<HH', d[4:8])
    for i in range(n):
        e = d[8 + 80 * i:8 + 80 * (i + 1)]
        p = e[:64].split(b'\0')[0].decode('latin1'); t, cs, ds, off = struct.unpack('<IIII', e[64:80])
        if t == 0x241F5DEB and p.split('\\')[-1] == nombre:
            return zlib.decompress(d[off:off + cs]) if cs != (ds & 0x1FFFFFFF) else d[off:off + cs]
    return None

def cabecera(tex):
    b, c = struct.unpack('<II', tex[8:16])
    return (b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF, (c >> 8) & 0xFF, struct.unpack('<I', tex[16:20])[0]

def bloques_bits(blocks, first, n):
    bits = np.zeros(len(blocks), dtype=np.uint64)
    for k in range(n): bits |= blocks[:, first + k].astype(np.uint64) << np.uint64(8 * k)
    return bits

def bc4(blocks, signo):
    if signo:
        a0 = np.maximum(blocks[:, 0].view(np.int8).astype(np.float32), -127); a1 = np.maximum(blocks[:, 1].view(np.int8).astype(np.float32), -127)
        lo, hi, esc = -127, 127, 127.0
    else:
        a0 = blocks[:, 0].astype(np.float32); a1 = blocks[:, 1].astype(np.float32); lo, hi, esc = 0, 255, 255.0
    bits = bloques_bits(blocks, 2, 6)
    idx = np.stack([((bits >> np.uint64(3 * i)) & np.uint64(7)).astype(np.int32) for i in range(16)], 1)
    pal = np.zeros((len(blocks), 8), np.float32); pal[:, 0] = a0; pal[:, 1] = a1; m = a0 > a1
    for i in range(6): pal[:, 2 + i] = np.where(m, ((6 - i) * a0 + (i + 1) * a1) / 7, 0)
    for i in range(4): pal[:, 2 + i] = np.where(~m, ((4 - i) * a0 + (i + 1) * a1) / 5, pal[:, 2 + i])
    pal[:, 6] = np.where(~m, lo, pal[:, 6]); pal[:, 7] = np.where(~m, hi, pal[:, 7])
    return np.take_along_axis(pal, idx, 1) / esc

def dxt1(blocks):
    c0 = blocks[:, 0].astype(np.int32) | (blocks[:, 1].astype(np.int32) << 8); c1 = blocks[:, 2].astype(np.int32) | (blocks[:, 3].astype(np.int32) << 8)
    def rgb(c): return np.stack([((c >> 11) & 31) * 255 / 31, ((c >> 5) & 63) * 255 / 63, (c & 31) * 255 / 31], 1)
    p0, p1 = rgb(c0), rgb(c1); m = (c0 > c1)[:, None]
    pal = np.stack([p0, p1, np.where(m, (2 * p0 + p1) / 3, (p0 + p1) / 2), np.where(m, (p0 + 2 * p1) / 3, 0)], 1)
    bits = bloques_bits(blocks, 4, 4)
    idx = np.stack([((bits >> np.uint64(2 * i)) & np.uint64(3)).astype(np.int64) for i in range(16)], 1)
    return np.take_along_axis(pal, idx[:, :, None].repeat(3, 2), 1) / 255.0

def a_imagen(v, w, h):
    bw, bh = w // 4, h // 4
    return v.reshape(bh, bw, 4, 4, *v.shape[2:]).transpose(0, 2, 1, 3, *range(4, v.ndim + 2)).reshape(h, w, *v.shape[2:])

def desenfoque(x, s):
    k = np.fft.fftfreq(x.shape[0])[:, None] ** 2 + np.fft.fftfreq(x.shape[1])[None, :] ** 2
    return np.real(np.fft.ifft2(np.fft.fft2(x) * np.exp(-2 * (np.pi ** 2) * (s ** 2) * k)))

def integrar(p, q):
    # Frankot-Chellappa: altura cuyo gradiente se parece más a (p, q), en el dominio de Fourier (textura que se repite)
    h, w = p.shape
    u = np.fft.fftfreq(w)[None, :] * 2 * np.pi; v = np.fft.fftfreq(h)[:, None] * 2 * np.pi
    d = u ** 2 + v ** 2; d[0, 0] = 1
    Z = (-1j * u * np.fft.fft2(p) - 1j * v * np.fft.fft2(q)) / d; Z[0, 0] = 0
    return np.real(np.fft.ifft2(Z))

def norm(x): return (x - x.mean()) / (x.std() + 1e-6)

def main():
    arc, base, out = sys.argv[1], sys.argv[2], sys.argv[3]
    bm = leer_arc(arc, base + '_BM')
    if bm is None: sys.exit('no hay ' + base + '_BM en ' + arc)
    w, h, fmt, off = cabecera(bm)
    if fmt != 0x13: sys.exit('formato de _BM no soportado aún: %02x' % fmt)
    n0 = (w // 4) * (h // 4) * 8
    huella = fnv(bm[off:off + n0])
    alb = a_imagen(dxt1(np.frombuffer(bm[off:off + n0], np.uint8).reshape(-1, 8)), w, h)
    lum = alb @ np.array([0.2126, 0.7152, 0.0722])

    nm = leer_arc(arc, base + '_NM'); fuente = 'luminancia'
    if nm is not None and cabecera(nm)[2] == 0x1f:
        nw, nh, _, noff = cabecera(nm)
        blk = np.frombuffer(nm[noff:noff + (nw // 4) * (nh // 4) * 16], np.uint8).reshape(-1, 16)
        x = (a_imagen(bc4(blk[:, :8], True), nw, nh) - 0.498) * 2; y = (a_imagen(bc4(blk[:, 8:], True), nw, nh) - 0.498) * 2
        z = np.sqrt(np.clip(1 - x * x - y * y, 1e-3, 1))
        alt = integrar(-x / z, -y / z)
        alt2 = integrar(-x / z, y / z)
        # el signo de y depende del motor (fNormalMapFlip): se elige el que hace que lo hundido sea lo oscuro del color
        lum_n = np.array(Image.fromarray((lum * 255).astype(np.uint8)).resize((nw, nh), Image.BILINEAR)) / 255.0
        if np.corrcoef(norm(alt2).ravel(), lum_n.ravel())[0, 1] > np.corrcoef(norm(alt).ravel(), lum_n.ravel())[0, 1]: alt = alt2
        alt = np.array(Image.fromarray(norm(alt).astype(np.float32)).resize((w, h), Image.BICUBIC)); fuente = 'normales'
    else:
        alt = norm(desenfoque(lum, 1.5))
    alt = norm(alt)

    # AO: cuánto está cada punto por debajo de su entorno, a dos escalas
    cav = 0.6 * np.clip(desenfoque(alt, w / 128) - alt, 0, None) + 0.4 * np.clip(desenfoque(alt, w / 32) - alt, 0, None)
    ao = 1 - (1 - AO_MIN) * np.clip(cav / (np.percentile(cav, 99) + 1e-6), 0, 1)

    verde = np.clip((alb[..., 1] - np.maximum(alb[..., 0], alb[..., 2])) * 6, 0, 1)
    rug = np.clip(RUG_PIEDRA + (RUG_MUSGO - RUG_PIEDRA) * verde + (1 - ao) * 0.3, 0, 1)
    hb = np.clip(alt * 0.18 + 0.5, 0, 1)

    rgba = np.dstack([rug, ao, hb, np.ones_like(ao)])
    os.makedirs(out, exist_ok=True)
    mips = []; im = rgba.astype(np.float32)
    while True:
        mips.append((np.clip(im, 0, 1) * 255 + 0.5).astype(np.uint8))
        if im.shape[0] == 1 and im.shape[1] == 1: break
        hh, ww = max(1, im.shape[0] // 2), max(1, im.shape[1] // 2)
        im = im[:hh * 2, :ww * 2].reshape(hh, im.shape[0] // hh, ww, im.shape[1] // ww, 4).mean((1, 3)) if im.shape[0] > 1 and im.shape[1] > 1 else \
             np.array([np.array(Image.fromarray(im[..., c]).resize((ww, hh), Image.BOX)) for c in range(4)]).transpose(1, 2, 0)
    ruta = os.path.join(out, '%016x.ra' % huella)
    with open(ruta, 'wb') as f:
        f.write(b'RA01' + struct.pack('<III', w, h, len(mips)))
        for m in mips: f.write(m.tobytes())
    print('%s -> %s  (%dx%d, %d mips, altura de %s, AO medio %.2f, rugosidad media %.2f)' % (base, ruta, w, h, len(mips), fuente, ao.mean(), rug.mean()))
    if '--png' in sys.argv:
        Image.fromarray(mips[0]).save(os.path.join(out, base + '_RA.png'))
        Image.fromarray(mips[0][..., 1]).save(os.path.join(out, base + '_AO.png'))

if __name__ == '__main__':
    main()

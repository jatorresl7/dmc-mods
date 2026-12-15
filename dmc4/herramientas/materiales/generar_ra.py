# generar_ra.py <arc> <textura|--todas> <salida_dir> [--png]
# Genera la textura de material extra (.ra) de una textura de color del juego, p. ej. st300-t-w00_BM
# (y usa st300-t-w00_NM del mismo .arc si existe). --todas: todas las _BM/_NUKI del .arc salvo cielos y horizontes.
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
TAM_MAX = 1024         # el AO y la rugosidad son de baja frecuencia: basta con 1024
EXCLUIR = ('sky', 'enkei', 'kumori', 'rain', 'drip', 'komorebi')
import re
EFECTO = re.compile(r'^(ec|ee|es)\d')   # texturas de efectos: ningún shader adaptado las usa
RUG_PIEDRA, RUG_MUSGO = 0.60, 0.95

def fnv(b):
    so = os.path.join(AQUI, 'libfnv.so')
    if not os.path.exists(so):
        subprocess.check_call(['gcc', '-O2', '-shared', '-fPIC', '-o', so, os.path.join(AQUI, '..', 'texturas', 'fnv.c')])
    lib = ctypes.CDLL(so); lib.fnv.restype = ctypes.c_uint64; lib.fnv.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    return lib.fnv(b, len(b))

def leer_arc(arc):
    d = open(arc, 'rb').read(); _, n = struct.unpack('<HH', d[4:8]); out = {}
    for i in range(n):
        e = d[8 + 80 * i:8 + 80 * (i + 1)]
        p = e[:64].split(b'\0')[0].decode('latin1'); t, cs, ds, off = struct.unpack('<IIII', e[64:80])
        if t == 0x241F5DEB:
            out[p.split('\\')[-1]] = zlib.decompress(d[off:off + cs]) if cs != (ds & 0x1FFFFFFF) else d[off:off + cs]
    return out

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

def desenfoque_xy(x, sx, sy):
    ky = np.fft.fftfreq(x.shape[0])[:, None] ** 2; kx = np.fft.fftfreq(x.shape[1])[None, :] ** 2
    return np.real(np.fft.ifft2(np.fft.fft2(x) * np.exp(-2 * (np.pi ** 2) * (sx * sx * kx + sy * sy * ky))))

def desenfoque_diag(x, sa, sb):
    """Desenfoque anisótropo a 45°: sa a lo largo de la diagonal, sb a través."""
    ky = np.fft.fftfreq(x.shape[0])[:, None]; kx = np.fft.fftfreq(x.shape[1])[None, :]
    a = (kx + ky) / np.sqrt(2); b = (kx - ky) / np.sqrt(2)
    return np.real(np.fft.ifft2(np.fft.fft2(x) * np.exp(-2 * (np.pi ** 2) * (sa * sa * a * a + sb * sb * b * b))))

def juntas(lum, w):
    """Juntas de ladrillos, bloques y baldosas a partir del color. Una junta es una línea FINA (2-5 px) y LARGA,
    horizontal o vertical. Se usa la segunda derivada a través de la línea (fuerte en lo fino, débil en el cuerpo ancho
    de la pieza), sumada a lo largo de la línea. La polaridad (junta clara u oscura) es la que da líneas más fuertes.
    La fuerza compara horizontal/vertical con diagonal: en piedra o hierba salen parecidas y la fuerza cae a 0.
    Devuelve (máscara 0..1, fuerza 0..1)."""
    f = desenfoque(lum, 0.8)
    d2y = np.roll(f, 1, 0) + np.roll(f, -1, 0) - 2 * f
    d2x = np.roll(f, 1, 1) + np.roll(f, -1, 1) - 2 * f
    d2a = np.roll(np.roll(f, 1, 0), 1, 1) + np.roll(np.roll(f, -1, 0), -1, 1) - 2 * f
    d2b = np.roll(np.roll(f, 1, 0), -1, 1) + np.roll(np.roll(f, -1, 0), 1, 1) - 2 * f
    largo, fino = max(4.0, w / 90), 0.6
    largo_v = max(3.0, w / 170)   # las juntas verticales son tramos cortos (alto de un ladrillo)
    mejor = None
    for sg in (-1, 1):      # -1: junta más clara que la pieza (cemento, nieve); +1: más oscura
        hv = np.maximum(np.clip(desenfoque_xy(sg * d2y, largo, fino), 0, None), np.clip(desenfoque_xy(sg * d2x, fino, largo_v), 0, None))
        dg = np.maximum(np.clip(desenfoque_diag(sg * d2b, largo, fino), 0, None), np.clip(desenfoque_diag(sg * d2a, largo, fino), 0, None))
        p_hv = np.percentile(hv, 99)
        if mejor is None or p_hv > mejor[0]: mejor = (p_hv, hv, np.percentile(dg, 99))
    p_hv, hv, p_dg = mejor
    orden = p_hv / (p_dg + 1e-6)
    m = np.clip(hv / (p_hv + 1e-6), 0, 1)
    m = np.clip((m - 0.2) / 0.8, 0, 1)
    fuerza = float(np.clip((orden - 1.15) / 0.5, 0, 1))
    return m, fuerza

def integrar(p, q):
    # Frankot-Chellappa: altura cuyo gradiente se parece más a (p, q), en el dominio de Fourier (textura que se repite)
    h, w = p.shape
    u = np.fft.fftfreq(w)[None, :] * 2 * np.pi; v = np.fft.fftfreq(h)[:, None] * 2 * np.pi
    d = u ** 2 + v ** 2; d[0, 0] = 1
    Z = (-1j * u * np.fft.fft2(p) - 1j * v * np.fft.fft2(q)) / d; Z[0, 0] = 0
    return np.real(np.fft.ifft2(Z))

def norm(x): return (x - x.mean()) / (x.std() + 1e-6)

def albedo(texs, nombre):
    """Color (h, w, 3) en 0..1 y huella de una _BM/_NUKI DXT1/DXT5 del .arc; None si el formato no es ese."""
    bm = texs[nombre]; w, h, fmt, off = cabecera(bm)
    if fmt not in (0x13, 0x17): return None, None
    bs = 8 if fmt == 0x13 else 16; n0 = max(1, w // 4) * max(1, h // 4) * bs
    blk = np.frombuffer(bm[off:off + n0], np.uint8).reshape(-1, bs)
    return a_imagen(dxt1(blk if bs == 8 else np.ascontiguousarray(blk[:, 8:])), w, h), fnv(bm[off:off + n0])

def generar(texs, nombre, out, png=False, nm_xy=None, rehacer=False, motor='deepbump', rug_ext=None):
    """nm_xy: (x, y) del mapa de normales en -1..1 venido de fuera (DeepBump) para texturas sin _NM."""
    bm = texs.get(nombre)
    if bm is None: print('no está', nombre); return
    base = nombre.rsplit('_', 1)[0]
    w, h, fmt, off = cabecera(bm)
    if fmt not in (0x13, 0x17): print('%s: formato %02x no soportado' % (nombre, fmt)); return
    bs = 8 if fmt == 0x13 else 16
    n0 = max(1, w // 4) * max(1, h // 4) * bs
    huella = fnv(bm[off:off + n0])
    if os.path.exists(os.path.join(out, '%016x.ra' % huella)) and '--rehacer' not in sys.argv and not rehacer: return 'ya'
    blk = np.frombuffer(bm[off:off + n0], np.uint8).reshape(-1, bs)
    alb = a_imagen(dxt1(blk if bs == 8 else np.ascontiguousarray(blk[:, 8:])), w, h)
    lum = alb @ np.array([0.2126, 0.7152, 0.0722])

    nm = texs.get(base + '_NM'); fuente = 'luminancia'
    if nm_xy is not None:
        x, y = nm_xy; nh, nw = x.shape; fuente = motor
    if nm_xy is None and nm is not None and cabecera(nm)[2] == 0x1f:
        nw, nh, _, noff = cabecera(nm)
        blk = np.frombuffer(nm[noff:noff + (nw // 4) * (nh // 4) * 16], np.uint8).reshape(-1, 16)
        x = (a_imagen(bc4(blk[:, :8], True), nw, nh) - 0.498) * 2; y = (a_imagen(bc4(blk[:, 8:], True), nw, nh) - 0.498) * 2
    if nm_xy is not None or (nm is not None and cabecera(nm)[2] == 0x1f):
        z = np.sqrt(np.clip(1 - x * x - y * y, 1e-3, 1))
        # Signo del eje vertical del mapa de normales (convención DirectX/OpenGL): el correcto es el que deja un campo de
        # pendientes integrable (rotacional mínimo). Antes se elegía por "lo hundido es lo oscuro del color", que falla
        # cuando las juntas tienen nieve o cemento claro: invertía el relieve (oscurecía el ladrillo y no la junta).
        p_ = -x / z; mejor = None
        for sy in (1, -1):
            q_ = -sy * y / z
            rot = np.abs(np.gradient(p_, axis=0) - np.gradient(q_, axis=1)).mean()
            if mejor is None or rot < mejor[0]: mejor = (rot, q_)
        q_ = mejor[1]
        alt = integrar(p_, q_)
        lap = np.gradient(p_, axis=1) + np.gradient(q_, axis=0)   # laplaciano de la altura: > 0 en los surcos (mínimos)
        alt = np.array(Image.fromarray(norm(alt).astype(np.float32)).resize((w, h), Image.BICUBIC)); fuente = 'normales' if fuente == 'luminancia' else fuente
        div = np.array(Image.fromarray(desenfoque(lap, 0.7).astype(np.float32)).resize((w, h), Image.BILINEAR))
    else:
        alt = norm(desenfoque(lum, 1.5)); div = None
    if fuente in ('deepbump', 'chord'):
        # DeepBump deja ondulaciones grandes en la altura integrada (deriva, no relieve): se quita lo de más de ~1/12
        # del ancho y queda el detalle (hojas, juntas, grietas)
        # CHORD además deja bandas diagonales de ~1/4 del ancho (vistas en st304-t-g00): se corta en 1/24
        alt = alt - desenfoque(alt, w / (24 if fuente == 'chord' else 12))
    alt = norm(alt)

    # AO: cuánto está cada punto por debajo de su entorno, a dos escalas
    # cavidades a tres escalas (fina: juntas de cemento y grietas de 2-6 px; media; grande). Cada escala se normaliza
    # por separado: si se normalizan juntas, la deriva grande de la altura integrada ahoga las juntas finas.
    def escala(sg):
        c = np.clip(desenfoque(alt, sg) - alt, 0, None)
        return np.clip(c / (np.percentile(c, 99) + 1e-6), 0, 1)
    cav = 0.5 * escala(max(1.0, w / 300)) + 0.3 * escala(w / 100) + 0.2 * escala(w / 32)
    # solo las cavidades de verdad (por encima del percentil 55): si no, media textura se oscurece y baja el brillo general
    c55, c99 = np.percentile(cav, 55), np.percentile(cav, 99.5)
    ao_min = 0.8 if any(x in nombre.lower() for x in ('skin', 'hair', 'face')) else AO_MIN   # piel y pelo: DLSS 5 ya los trabaja
    ao = 1 - (1 - ao_min) * np.clip((cav - c55) / (c99 - c55 + 1e-6), 0, 1) ** 1.2
    mj, fj = juntas(lum, w)
    if div is not None:
        # surcos finos (juntas de cemento, bordes de cada ladrillo) directamente de la curvatura del mapa de normales:
        # no acumula deriva como la altura integrada. El signo (surco o arista) se elige para que coincida con la altura.
        cv = np.clip(div, 0, None)   # solo surcos (laplaciano positivo): juntas de cemento, grietas; cv = np.clip(cv / (np.percentile(cv, 98) + 1e-6), 0, 1)
        ao = ao * (1 - (1 - max(ao_min, 0.45)) * (1 - 0.7 * fj) * cv ** 0.8)   # con juntas claras, menos grano

    # juntas sacadas del color: surcos en la altura y oscuro en el AO (el mapa de normales del juego a menudo no las trae)
    if fj > 0:
        alt = alt - 3.0 * fj * desenfoque(mj, 0.8)
        ao = ao * (1 - 0.65 * fj * desenfoque(mj, 0.6))
    verde = np.clip((alb[..., 1] - np.maximum(alb[..., 0], alb[..., 2])) * 6, 0, 1)
    rug = np.clip(RUG_PIEDRA + (RUG_MUSGO - RUG_PIEDRA) * verde + (1 - ao) * 0.3, 0, 1)
    if rug_ext is not None:   # rugosidad estimada por la red (CHORD), en lugar de la regla piedra/musgo
        rug = np.array(Image.fromarray(rug_ext.astype(np.float32)).resize((w, h), Image.BILINEAR)).clip(0, 1)
    hb = np.clip(alt * 0.18 + 0.5, 0, 1)

    rgba = np.dstack([rug, ao, hb, np.ones_like(ao)]).astype(np.float32)
    while rgba.shape[0] > TAM_MAX or rgba.shape[1] > TAM_MAX:
        rgba = rgba.reshape(rgba.shape[0] // 2, 2, rgba.shape[1] // 2, 2, 4).mean((1, 3))
    w, h = rgba.shape[1], rgba.shape[0]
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
    print('%s -> %016x.ra  (%dx%d, %d mips, altura de %s, juntas %.2f, AO medio %.2f, rugosidad media %.2f)' % (nombre, huella, w, h, len(mips), fuente, fj, ao.mean(), rug.mean()))
    if png:
        Image.fromarray(mips[0]).save(os.path.join(out, base + '_RA.png'))
        Image.fromarray(mips[0][..., 1]).save(os.path.join(out, base + '_AO.png'))

def main():
    arc, cual, out = sys.argv[1], sys.argv[2], sys.argv[3]
    texs = leer_arc(arc)
    if cual == '--todas':
        nombres = [n for n in sorted(texs) if n.rsplit('_', 1)[-1] in ('BM', 'NUKI') and not any(x in n for x in EXCLUIR) and not EFECTO.match(n)]
    else:
        nombres = [cual]
    for n in nombres: generar(texs, n, out, '--png' in sys.argv)

if __name__ == '__main__':
    main()

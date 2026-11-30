# Efectos de DMC4 SE: subir x2 las texturas de efecto SIN que salgan recortadas.
#
# Por qué se recortaban: cada textura de efecto 'effect\tex\X_BM' tiene un 'effect\ean\X' (animación) que guarda,
# para cada cuadro del atlas, su rectángulo en PÍXELES (u16 x, y, w, h) además de las coordenadas normalizadas
# (f32 u0, v0, u1, v1). El juego usa los píxeles: si la textura se duplica y esos números no, ve un cuarto.
# Capcom ya hizo esto en 842 cuadros (p. ej. ec032_02, ec032_23): duplicó solo los rectángulos por cuadro y dejó
# igual la cabecera de cada pista (tamaño en pantalla sw/sh, pivote px/py y origen rx/ry). Aquí se hace lo mismo.
#
# Formato del ean: 'EAN\0', versión, tamaño; u32 n en +12; n registros de 32 B desde +16:
#   u32 off, u32 nf, u32 px, u32 py, u32 rx, u32 ry, u16 cols, u16 frames, u16 sw, u16 sh
# y en 16+off, 'frames' cuadros de 24 B: u16 x, y, w, h; f32 u0, v0, u1, v1.
#
# Uso:
#   efectos.py comprobar            valida el formato en todos los ean de enemigos (sin tocar nada)
#   efectos.py arc <ruta.arc> ...   (pendiente de probar en el juego) escala efectos + ean de esos .arc
import os, struct, sys, glob, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

EAN = 0x4e397417


def cuadros(x):
    """Lista de (pos, (x, y, w, h, u0, v0, u1, v1)) de todos los cuadros de un ean."""
    n = struct.unpack_from('<I', x, 12)[0]; out = []
    for i in range(n):
        off, nf, px, py, rx, ry, cols, frames, sw, sh = struct.unpack_from('<IIIIIIHHHH', x, 16 + 32 * i)
        for k in range(frames):
            pos = 16 + off + 24 * k
            out.append((pos, struct.unpack_from('<HHHHffff', x, pos)))
    return out


def ean_x2(x, f=2):
    """Devuelve el ean con los rectángulos de cada cuadro multiplicados por f. Lo demás, intacto."""
    b = bytearray(x)
    for pos, (cx, cy, cw, ch, *_) in cuadros(x):
        if max(cx + cw, cy + ch) * f > 0xFFFF: raise ValueError('rectángulo fuera de rango')
        struct.pack_into('<HHHH', b, pos, cx * f, cy * f, cw * f, ch * f)
    return bytes(b)


def pareja(ruta_ean):
    return ruta_ean.replace('\\ean\\', '\\tex\\') + '_BM'


def cuadra(x, W, H, tol=0.01):
    for _, (cx, cy, cw, ch, u0, v0, u1, v1) in cuadros(x):
        if cx + cw > W or cy + ch > H: return False
        if abs(u0 - cx / W) > tol or abs(v0 - cy / H) > tol or abs(u1 - (cx + cw) / W) > tol or abs(v1 - (cy + ch) / H) > tol:
            return False
    return True


def comprobar(patron):
    from collections import Counter
    st = Counter()
    for f in sorted(glob.glob(patron)):
        ents = A.leer_arc(f); tex = {}
        for p, t, x in ents:
            if t == A.TEX and len(x) >= 16:
                b = struct.unpack_from('<I', x, 8)[0]; tex[p] = ((b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF)
        for p, t, x in ents:
            if t != EAN: continue
            if pareja(p) not in tex: st['sin textura pareja'] += 1; continue
            W, H = tex[pareja(p)]
            if not cuadra(x, W, H): st['no cuadra antes'] += 1; continue
            y = ean_x2(x)
            ok = cuadra(y, 2 * W, 2 * H) and len(y) == len(x) and y[:16] == x[:16]
            st['ok tras x2' if ok else 'FALLA tras x2'] += 1
    print(dict(st))


def subir_arc(arc):
    """Escala x2 los efectos de un .arc del juego y corrige sus ean. Respaldo previo en respaldo_pre_efectos/."""
    import shutil, subprocess
    C = os.path.expanduser('~/captures/dmc4/')
    PY = os.environ.get('DMC4_PY', sys.executable)
    ESC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'escalar.py')
    EMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'empaquetar.py')
    MODELO = C + 'texturas/modelos/4xNomos8kSC.pth'
    nombre = os.path.basename(arc)
    trabajo = C + 'efectos/' + nombre + '/'; ia = trabajo + 'ia/'
    os.makedirs(ia, exist_ok=True)
    ents = A.leer_arc(arc)
    tex = {p: x for p, t, x in ents if t == A.TEX and len(x) >= 16}
    eans = {pareja(p): (p, x) for p, t, x in ents if t == EAN}
    pngs, bins, saltadas = [], 0, 0
    for p, x in tex.items():
        if not p.startswith('effect') or not p.endswith('_BM'): continue
        if ((struct.unpack_from('<I', x, 12)[0] >> 8) & 0xFF) not in (0x13, 0x17): continue
        b = struct.unpack_from('<I', x, 8)[0]; W, H = (b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF
        if max(W, H) > 1024: continue
        if p in eans:
            pe, xe = eans[p]
            if not cuadra(xe, W, H): saltadas += 1; continue
            open(ia + pe.replace('\\', '__') + '.bin', 'wb').write(ean_x2(xe)); bins += 1
        elif not p.startswith('effect\\mod\\'):
            saltadas += 1; continue  # textura de efecto sin ean conocido: no se arriesga
        im, _ = A.tex_a_imagen(x)
        f = trabajo + p.replace('\\', '__') + '.png'; im.convert('RGBA').save(f); pngs.append(f)
    print(nombre, len(pngs), 'texturas,', bins, 'ean corregidos,', saltadas, 'saltadas')
    if not pngs: return
    subprocess.run([PY, ESC, MODELO, ia] + pngs, check=True, env=dict(os.environ, SUF='ia'))
    for f in pngs:
        b = os.path.basename(f); os.replace(ia + b.replace('.png', '_ia.png'), ia + b)
    r = C + 'respaldo_pre_efectos/' + nombre
    os.makedirs(os.path.dirname(r), exist_ok=True)
    if not os.path.exists(r): shutil.copy2(arc, r + '.tmp'); os.replace(r + '.tmp', r)
    tmp = os.path.dirname(arc) + '/.tmp_' + nombre
    subprocess.run([PY, EMP, arc, tmp, ia], check=True)
    A.leer_arc(tmp); os.replace(tmp, arc)
    print('instalado', nombre, os.path.getsize(r), '->', os.path.getsize(arc), '| volver atrás: copiar', r)


if __name__ == '__main__':
    if sys.argv[1:2] == ['comprobar']:
        comprobar(sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser('~/captures/dmc4/enemigos/respaldo_enemy/em*.arc'))
    elif sys.argv[1:2] == ['arc'] and len(sys.argv) > 2:
        for a in sys.argv[2:]: subir_arc(a)
    else:
        print(open(__file__).read().split('import')[0])

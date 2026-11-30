# Sube x2 (Nomos) las texturas base (BM) de 512 y 1024 px de los enemigos y las reempaqueta.
# Origen: respaldo_enemy/ (originales). Destino: rom/enemy/ del juego (solo se reemplazan esas texturas).
# Uso: pipeline.py  [arc ...]   (sin argumentos: todos los em*.arc)
import glob, os, struct, subprocess, sys, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
from PIL import Image

BASE = os.path.expanduser('~/captures/dmc4/enemigos/')
RESP = BASE + 'respaldo_enemy/'
GAME = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/enemy/')
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = os.path.expanduser('~/captures/dmc4/texturas/tools/escalar.py')
MODELO = os.path.expanduser('~/captures/dmc4/texturas/modelos/4xNomos8kSC.pth')

def procesar(arc):
    nombre = os.path.basename(arc)
    ents = A.leer_arc(RESP + nombre)
    ent_dir = BASE + 'entrada/' + nombre + '/'; ia_dir = BASE + 'ia/' + nombre + '/'
    os.makedirs(ent_dir, exist_ok=True); os.makedirs(ia_dir, exist_ok=True)
    pngs = []
    for p, t, x in ents:
        if t != A.TEX or not p.endswith('_BM') or len(x) < 16: continue
        b, c = struct.unpack('<II', x[8:16]); w = (b >> 6) & 0x1FFF; h = (b >> 19) & 0x1FFF
        if max(w, h) not in (512, 1024): continue
        im, fmt = A.tex_a_imagen(x)
        if im is None or fmt not in (0x13, 0x17): continue
        f = ent_dir + p.replace('\\', '__') + '.png'
        im.convert('RGBA').save(f); pngs.append(f)
    if not pngs:
        print(nombre, 'sin texturas', flush=True); return 0
    subprocess.run([PY, ESC, MODELO, ia_dir] + pngs, check=True, env=dict(os.environ, SUF='ia'))
    # escalar deja '<nombre>_ia.png'; el empaquetado espera '<nombre>.png'
    for f in pngs:
        b = os.path.basename(f)
        src = ia_dir + b.replace('.png', '_ia.png'); dst = ia_dir + b
        os.replace(src, dst)
    print(nombre, 'listo:', len(pngs), 'texturas', flush=True)
    return len(pngs)

def empaquetar(arc):
    nombre = os.path.basename(arc)
    tmp = GAME + '.tmp_' + nombre
    subprocess.run([PY, os.path.expanduser('~/captures/dmc4/texturas/tools/empaquetar.py'),
                    RESP + nombre, tmp, BASE + 'ia/' + nombre], check=True)
    os.replace(tmp, GAME + nombre)

if __name__ == '__main__':
    arcs = sys.argv[1:] or sorted(os.path.basename(f) for f in glob.glob(RESP + 'em*.arc'))
    total = 0
    for a in arcs:
        total += procesar(RESP + os.path.basename(a))
    print('total texturas procesadas', total, flush=True)
    for a in arcs:
        empaquetar(RESP + os.path.basename(a))
        print('empaquetado', os.path.basename(a), flush=True)
    print('FIN', flush=True)

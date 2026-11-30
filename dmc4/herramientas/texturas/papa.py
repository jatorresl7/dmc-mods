# Sube x2 (Nomos) la cara y la piel del personaje anciano (pl002) en em029.arc y reempaqueta.
# Parte del em029 ACTUAL (respaldo_pre_papa) para conservar lo ya hecho y los efectos devueltos.
import os, subprocess, sys, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)
BASE = os.path.expanduser('~/captures/dmc4/enemigos/')
ARC = 'em029.arc'
GAME = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/enemy/')
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = os.path.expanduser('~/captures/dmc4/texturas/tools/escalar.py')
EMP = os.path.expanduser('~/captures/dmc4/texturas/tools/empaquetar.py')
MODELO = os.path.expanduser('~/captures/dmc4/texturas/modelos/4xNomos8kSC.pth')
OBJETIVOS = ('pl002_face_BM', 'pl002_alb_BM')
ent_dir = BASE + 'papa_entrada/'; ia_dir = BASE + 'papa_ia/'
os.makedirs(ent_dir, exist_ok=True); os.makedirs(ia_dir, exist_ok=True)
ents = A.leer_arc(BASE + 'respaldo_pre_papa/' + ARC)
pngs = []
for p, t, x in ents:
    if t == A.TEX and p.split('\\')[-1] in OBJETIVOS:
        im, fmt = A.tex_a_imagen(x)
        f = ent_dir + p.replace('\\', '__') + '.png'
        im.convert('RGBA').save(f); pngs.append(f); print('extraida', p, im.size, flush=True)
subprocess.run([PY, ESC, MODELO, ia_dir] + pngs, check=True, env=dict(os.environ, SUF='ia'))
for f in pngs:
    b = os.path.basename(f)
    os.replace(ia_dir + b.replace('.png', '_ia.png'), ia_dir + b)
tmp = GAME + '.tmp_' + ARC
subprocess.run([PY, EMP, BASE + 'respaldo_pre_papa/' + ARC, tmp, ia_dir], check=True)
os.replace(tmp, GAME + ARC)
print('listo', flush=True)

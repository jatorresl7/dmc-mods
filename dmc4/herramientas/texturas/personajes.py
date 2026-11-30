# Sube x2 (Nomos) las texturas principales de cuerpo de los personajes y las reempaqueta.
# Extrae de los originales (modelos/respaldo_arc) y reempaqueta sobre el .arc ACTUAL del juego,
# para conservar el abrigo nuevo de Nero y las armas ya mejoradas.
import os, subprocess, sys, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

BASE = os.path.expanduser('~/captures/dmc4/personajes/')
ORIG = os.path.expanduser('~/captures/dmc4/modelos/respaldo_arc/')
GAME = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/player/')
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = os.path.expanduser('~/captures/dmc4/texturas/tools/escalar.py')
EMP = os.path.expanduser('~/captures/dmc4/texturas/tools/empaquetar.py')
MODELO = os.path.expanduser('~/captures/dmc4/texturas/modelos/4xNomos8kSC.pth')

# (archivo, nombre de la textura sin ruta) -> se extraen y suben todas las entradas con ese nombre
SELECCION = {
    'uPlayerNero.arc': ['pl020_01_BM'],
    'uPlayerTrish.arc': ['pl000_majinArm_BM', 'pl000_accessory_BM', 'pl000_coatLining_BM'],
}

def procesar(arc, nombres):
    ents = A.leer_arc(ORIG + arc)
    ent_dir = BASE + 'entrada/' + arc + '/'; ia_dir = BASE + 'ia/' + arc + '/'
    os.makedirs(ent_dir, exist_ok=True); os.makedirs(ia_dir, exist_ok=True)
    pngs = []
    for p, t, x in ents:
        if t != A.TEX or p.split('\\')[-1] not in nombres: continue
        im, fmt = A.tex_a_imagen(x)
        if im is None or fmt not in (0x13, 0x17): print('omitida', p, hex(fmt), flush=True); continue
        f = ent_dir + p.replace('\\', '__') + '.png'
        im.convert('RGBA').save(f); pngs.append(f)
    print(arc, 'extraidas', len(pngs), flush=True)
    if not pngs: return
    subprocess.run([PY, ESC, MODELO, ia_dir] + pngs, check=True, env=dict(os.environ, SUF='ia'))
    for f in pngs:
        b = os.path.basename(f)
        os.replace(ia_dir + b.replace('.png', '_ia.png'), ia_dir + b)
    tmp = GAME + '.tmp_' + arc
    subprocess.run([PY, EMP, GAME + arc, tmp, ia_dir], check=True)
    os.replace(tmp, GAME + arc)
    print(arc, 'reempaquetado', flush=True)

if __name__ == '__main__':
    for arc, nombres in SELECCION.items():
        procesar(arc, nombres)
    print('FIN', flush=True)

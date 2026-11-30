# Sube x2 (Nomos) las texturas de color (BM) de 512 y 1024 px de los escenarios, de forma desatendida.
# - Espera a que el juego esté CERRADO antes de empezar.
# - Freno por temperatura: si la CPU pasa de 85 °C, espera hasta bajar de 75 °C.
# - Pausa breve entre lotes de texturas para no calentar de golpe.
# - Copia de seguridad de cada archivo original en respaldo_room/ antes de tocarlo.
# - Salta st000 (Ópera), que ya está hecha. Salta texturas de efectos y de sangre/luces (con transparencia).
# - Reempaqueta sobre el original y reemplaza el archivo solo al terminar (si falla, el original queda intacto).
import glob, os, re, shutil, struct, subprocess, sys, time, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

BASE = os.path.expanduser('~/captures/dmc4/escenarios/')
GAME = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/room/')
RESP = BASE + 'respaldo_room/'
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = os.path.expanduser('~/captures/dmc4/texturas/tools/escalar.py')
EMP = os.path.expanduser('~/captures/dmc4/texturas/tools/empaquetar.py')
MODELO = os.path.expanduser('~/captures/dmc4/texturas/modelos/4xNomos8kSC.pth')
LOG = open(BASE + 'noche.log', 'a', buffering=1)
TEX = 0x241F5DEB
SALTAR = ('blood', 'eff', 'glow', 'light', 'fire', 'smoke', 'mask', 'flare', 'shadow', 'sprite')

def log(*a):
    LOG.write(time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')

def juego_abierto():
    r = subprocess.run(['pgrep', '-f', 'DevilMayCry4SpecialEdition.exe'], capture_output=True)
    return r.returncode == 0

def temp_cpu():
    r = subprocess.run(['sensors'], capture_output=True, text=True).stdout
    m = re.search(r'Tctl:\s*\+?([\d.]+)', r)
    return float(m.group(1)) if m else 0.0

def temp_gpu():
    r = subprocess.run(['nvidia-smi', '--query-gpu=temperature.gpu', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout
    try: return float(r.strip().splitlines()[0])
    except Exception: return 0.0

def esperar_frio(limite_alto=85.0, limite_bajo=75.0, gpu_alto=78.0, gpu_bajo=70.0):
    if temp_gpu() >= 92.0 or temp_cpu() >= 95.0:
        log('CORTE DE EMERGENCIA (CPU %.1f, GPU %.1f): paro el proceso' % (temp_cpu(), temp_gpu()))
        sys.exit(2)
    if temp_cpu() >= limite_alto or temp_gpu() >= gpu_alto:
        log('temperatura alta (CPU %.1f, GPU %.1f), espero' % (temp_cpu(), temp_gpu()))
        while temp_cpu() > limite_bajo or temp_gpu() > gpu_bajo:
            time.sleep(60)
        log('temperatura bajó, sigo')

def esperar_cierre_juego():
    if juego_abierto(): log('esperando a que cierres el juego')
    while juego_abierto(): time.sleep(30)
    log('juego cerrado, empiezo')

def candidatas(ents):
    out = []
    for p, t, x in ents:
        if t != TEX or not p.endswith('_BM') or len(x) < 16: continue
        if any(k in p.lower() for k in SALTAR): continue  # ruta completa: incluye effect\\...
        b, c = struct.unpack('<II', x[8:16]); w = (b >> 6) & 0x1FFF; h = (b >> 19) & 0x1FFF
        if max(w, h) not in (512, 1024): continue
        if ((c >> 8) & 0xFF) not in (0x13, 0x17): continue
        out.append((p, x))
    return out

def procesar(arc):
    nombre = os.path.basename(arc)
    orig = RESP + nombre
    ents = A.leer_arc(orig)
    cand = candidatas(ents)
    if not cand:
        log(nombre, 'sin candidatas'); return
    ent_dir = BASE + 'entrada/' + nombre + '/'; ia_dir = BASE + 'ia/' + nombre + '/'
    os.makedirs(ent_dir, exist_ok=True); os.makedirs(ia_dir, exist_ok=True)
    pngs = []
    for p, x in cand:
        im, fmt = A.tex_a_imagen(x)
        if im is None: continue
        f = ent_dir + p.replace('\\', '__') + '.png'
        im.convert('RGBA').save(f); pngs.append(f)
    log(nombre, 'texturas a subir:', len(pngs))
    for i in range(0, len(pngs), 8):
        lote = pngs[i:i + 8]
        esperar_frio()
        if juego_abierto(): log('se abrió el juego, paro'); sys.exit(0)
        t0 = time.time()
        subprocess.run([PY, ESC, MODELO, ia_dir] + lote, check=True, env=dict(os.environ, SUF='ia'))
        trabajo = time.time() - t0
        for f in lote:
            b = os.path.basename(f)
            os.replace(ia_dir + b.replace('.png', '_ia.png'), ia_dir + b)
        time.sleep(5.0)  # pausa corta: la GPU trabaja seguido, a la potencia que tenga puesta (nvidia-smi -pl)
    tmp = GAME + '.tmp_' + nombre
    subprocess.run([PY, EMP, orig, tmp, ia_dir], check=True)
    os.replace(tmp, GAME + nombre)
    log(nombre, 'listo y reempaquetado')

if __name__ == '__main__':
    os.makedirs(RESP, exist_ok=True)
    esperar_cierre_juego()
    arcs = sorted(glob.glob(GAME + '*.arc'))
    for a in arcs:
        nombre = os.path.basename(a)
        if nombre == 'st000.arc': continue
        if not os.path.exists(RESP + nombre):
            shutil.copy2(a, RESP + nombre)  # respaldo del original antes de tocar nada
    for a in arcs:
        nombre = os.path.basename(a)
        if nombre == 'st000.arc': continue
        try:
            procesar(RESP + nombre)
        except SystemExit:
            raise
        except Exception as e:
            log(nombre, 'ERROR', e)
    log('FIN')

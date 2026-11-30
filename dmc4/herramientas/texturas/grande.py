# Sube x2 (Nomos) las texturas de color (BM) que en el ORIGINAL miden 2048 px (-> 4096) en
# enemigos, jugadores y trajes (costume). No toca: lo ya subido, las de 4096, efectos, sangre, normales.
# - Base del reempaquetado: el archivo ACTUAL del juego (conserva todo lo subido antes).
# - Respaldo de cada archivo actual en respaldo_pre_2048/ antes de tocarlo (no sobrescribe respaldos).
# - Freno por temperatura y parada si se abre el juego.
# Uso: grande.py [--dry]
import glob, os, re, shutil, struct, subprocess, sys, time, importlib.util
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

C = os.path.expanduser('~/captures/dmc4/')
ROM = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/')
BASE = C + 'grande/'
RESP = C + 'respaldo_pre_2048/'
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = C + 'texturas/tools/escalar.py'
EMP = C + 'texturas/tools/empaquetar.py'
MODELO = C + 'texturas/modelos/4xNomos8kSC.pth'
SALTAR = ('blood', 'eff', 'glow', 'light', 'fire', 'smoke', 'mask', 'flare', 'shadow', 'sprite')
LOTE = 3

def originales():
    """(archivo del juego, archivo original para medir tamaños)."""
    out = []
    for g in sorted(glob.glob(ROM + 'enemy/em*.arc')):
        out.append((g, C + 'enemigos/respaldo_enemy/' + os.path.basename(g)))
    for g in sorted(glob.glob(ROM + 'player/uPlayer*.arc')):
        o = C + 'modelos/respaldo_arc/' + os.path.basename(g)
        out.append((g, o if os.path.exists(o) else g))
    for g in sorted(glob.glob(ROM + 'player/costume/*.arc')):
        out.append((g, g))  # trajes sin tocar hasta ahora
    return out

os.makedirs(BASE, exist_ok=True)
LOG = open(BASE + 'grande.log', 'a', buffering=1)
def log(*a):
    s = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a); LOG.write(s + '\n'); print(s, flush=True)

def juego_abierto():
    return subprocess.run(['pgrep', '-f', 'DevilMayCry4SpecialEdition.exe'], capture_output=True).returncode == 0
def temp_cpu():
    m = re.search(r'Tctl:\s*\+?([\d.]+)', subprocess.run(['sensors'], capture_output=True, text=True).stdout)
    return float(m.group(1)) if m else 0.0
def temp_gpu():
    r = subprocess.run(['nvidia-smi', '--query-gpu=temperature.gpu', '--format=csv,noheader,nounits'], capture_output=True, text=True).stdout
    try: return float(r.strip().splitlines()[0])
    except Exception: return 0.0
def frenar():
    while True:
        if juego_abierto(): log('JUEGO ABIERTO: paro'); sys.exit(2)
        g, c = temp_gpu(), temp_cpu()
        if g >= 92 or c >= 95: log('EMERGENCIA temperatura', g, c); sys.exit(3)
        if g < 78 and c < 85: return
        log('enfriando gpu', g, 'cpu', c); time.sleep(60)

def dims(x):
    b = struct.unpack_from('<I', x, 8)[0]; return (b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF

def candidatas(game, orig):
    o = {p: dims(x) for p, t, x in A.leer_arc(orig) if t == A.TEX and len(x) >= 16}
    sel = []
    for p, t, x in A.leer_arc(game):
        if t != A.TEX or len(x) < 16 or not p.endswith('_BM'): continue
        low = p.lower()
        if low.startswith('effect') or any(s in low for s in SALTAR): continue
        d = dims(x)
        if p not in o or o[p] != d or max(d) != 2048: continue
        im, fmt = A.tex_a_imagen(x)
        if im is None or fmt not in (0x13, 0x17): continue
        sel.append((p, im))
    return sel

def respaldar(game):
    r = RESP + os.path.relpath(game, ROM)
    os.makedirs(os.path.dirname(r), exist_ok=True)
    if os.path.exists(r):
        try: A.leer_arc(r); return r
        except Exception: log('respaldo dañado, se rehace', r)
    shutil.copy2(game, r + '.tmp'); os.replace(r + '.tmp', r)
    return r

def uno(args):
    game, orig, dry = args
    try:
        return procesar(game, orig, dry)
    except SystemExit as e:
        return -int(e.code or 1)
    except Exception as e:
        log('ERROR', game, repr(e)); return 0

def main(dry, workers=3):
    if juego_abierto(): log('el juego está abierto; ciérralo primero'); sys.exit(2)
    from multiprocessing import Pool
    with Pool(workers) as pool:
        res = pool.map(uno, [(g, o, dry) for g, o in originales()], chunksize=1)
    log('total', sum(r for r in res if r > 0), 'FIN' if not dry else '(prueba)')

def procesar(game, orig, dry):
    if True:
        nombre = os.path.relpath(game, ROM).replace('/', '__')
        sel = candidatas(game, orig)
        if not sel: return 0
        log(nombre, len(sel), 'texturas')
        if dry: return len(sel)
        ent = BASE + 'entrada/' + nombre + '/'; ia = BASE + 'ia/' + nombre + '/'
        os.makedirs(ent, exist_ok=True); os.makedirs(ia, exist_ok=True)
        pngs = []
        for p, im in sel:
            f = ent + p.replace('\\', '__') + '.png'; im.convert('RGBA').save(f); pngs.append(f)
        for i in range(0, len(pngs), LOTE):
            lote = [f for f in pngs[i:i+LOTE] if not os.path.exists(ia + os.path.basename(f))]
            if not lote: continue
            frenar()
            subprocess.run([PY, ESC, MODELO, ia] + lote, check=True, env=dict(os.environ, SUF='ia'))
            for f in lote:
                b = os.path.basename(f); os.replace(ia + b.replace('.png', '_ia.png'), ia + b)
        r = respaldar(game)
        if juego_abierto(): log('JUEGO ABIERTO: paro antes de reempaquetar'); sys.exit(2)
        tmp = os.path.dirname(game) + '/.tmp_' + os.path.basename(game)
        subprocess.run([PY, EMP, game, tmp, ia], check=True, stdout=subprocess.DEVNULL)
        A.leer_arc(tmp)  # verifica que se lee
        os.replace(tmp, game)
        log('instalado', nombre, os.path.getsize(r), '->', os.path.getsize(game))
        return len(sel)

if __name__ == '__main__':
    main('--dry' in sys.argv)

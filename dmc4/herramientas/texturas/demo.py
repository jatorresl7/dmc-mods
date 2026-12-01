# Sube x2 (Nomos) las texturas de color de las CINEMÁTICAS (rom/demo/): 512->1024, 1024->2048, 2048->4096.
# Las texturas se repiten entre escenas: cada una se escala UNA vez (clave = hash de sus bytes) y se
# reutiliza en todos los .arc donde aparece. No toca efectos, sangre, luces, humo, sombras ni normales.
# - Respaldo de cada .arc original en respaldo_demo/ antes de tocarlo (atómico; no se sobrescribe).
# - Freno por temperatura, parada si se abre el juego, y se puede retomar (lo hecho no se repite).
# Uso: demo.py [--dry] [--gpu N] [--cpu N]
import glob, hashlib, os, re, shutil, struct, subprocess, sys, time, importlib.util
from multiprocessing import Pool
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
spec = importlib.util.spec_from_file_location('armas', os.path.expanduser('~/captures/dmc4/modelos/armas.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)

C = os.path.expanduser('~/captures/dmc4/')
DEMO = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/demo/')
BASE = C + 'demo/'
RESP = C + 'respaldo_demo/'
PY = os.environ.get('DMC4_PY', sys.executable)
ESC = C + 'texturas/tools/escalar.py'
EMP = C + 'texturas/tools/empaquetar.py'
MODELO = C + 'texturas/modelos/4xNomos8kSC.pth'
SALTAR = ('blood', 'eff', 'glow', 'light', 'fire', 'smoke', 'mask', 'flare', 'shadow', 'sprite')
TAM = (512, 1024, 2048)
LOTE = 6

os.makedirs(BASE + 'entrada', exist_ok=True); os.makedirs(BASE + 'ia', exist_ok=True); os.makedirs(RESP, exist_ok=True)
LOG = open(BASE + 'demo.log', 'a', buffering=1)
def log(*a):
    s = time.strftime('%H:%M:%S ') + ' '.join(str(x) for x in a); LOG.write(s + '\n'); print(s, flush=True)

def en_marcha(pat):
    r = subprocess.run(['pgrep', '-f', pat], capture_output=True, text=True).stdout.split()
    out = []
    for p in r:
        try: comm = open(f'/proc/{p}/comm').read().strip()
        except OSError: continue
        if int(p) != os.getpid() and comm not in ('zsh', 'bash', 'sh', 'fish', 'timeout', 'pgrep'): out.append(p)
    return out
def juego_abierto(): return bool(en_marcha('DevilMayCry4SpecialEdition.exe'))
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
        log('enfriando gpu', g, 'cpu', c); time.sleep(45)

def original(arc):
    """Bytes de referencia: el respaldo si existe (el .arc del juego puede estar ya modificado)."""
    r = RESP + os.path.basename(arc)
    return r if os.path.exists(r) else arc

def candidatas(arc):
    sel = []
    for p, t, x in A.leer_arc(original(arc)):
        if t != A.TEX or len(x) < 16 or not p.endswith('_BM'): continue
        low = p.lower()
        if low.startswith('effect') or any(s in low for s in SALTAR): continue
        b = struct.unpack_from('<I', x, 8)[0]
        if max((b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF) not in TAM: continue
        if ((struct.unpack_from('<I', x, 12)[0] >> 8) & 0xFF) not in (0x13, 0x17): continue
        sel.append((p, hashlib.sha1(x).hexdigest(), x))
    return sel

def escalar_lote(claves):
    try:
        frenar()
    except SystemExit:
        return -1
    pngs = [BASE + 'entrada/' + k + '.png' for k in claves]
    try:
        subprocess.run([PY, ESC, MODELO, BASE + 'ia/'] + pngs, check=True, env=dict(os.environ, SUF='ia'),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        log('fallo al escalar un lote (¿VRAM?); se reintenta la próxima vez:', claves[0])
    n = 0
    for k in claves:
        if os.path.exists(BASE + 'ia/' + k + '_ia.png'):
            os.replace(BASE + 'ia/' + k + '_ia.png', BASE + 'ia/' + k + '.png'); n += 1
    return n

def empaquetar(arc):
    try:
        sel = candidatas(arc)
        if not sel: return 0
        if juego_abierto(): return -2
        r = RESP + os.path.basename(arc)
        if not os.path.exists(r):
            shutil.copy2(arc, r + '.tmp'); os.replace(r + '.tmp', r)
        d = BASE + 'paq/' + os.path.basename(arc) + '/'
        os.makedirs(d, exist_ok=True)
        for p, k, _ in sel:
            dst = d + p.replace('\\', '__') + '.png'
            if not os.path.exists(dst): os.link(BASE + 'ia/' + k + '.png', dst)
        tmp = DEMO + '.tmp_' + os.path.basename(arc)
        subprocess.run([PY, EMP, r, tmp, d], check=True, stdout=subprocess.DEVNULL)
        A.leer_arc(tmp)
        os.replace(tmp, arc)
        shutil.rmtree(d, ignore_errors=True)
        log('instalado', os.path.basename(arc), os.path.getsize(r), '->', os.path.getsize(arc))
        return len(sel)
    except Exception as e:
        log('ERROR', os.path.basename(arc), repr(e)[:200]); return 0

def main():
    dry = '--dry' in sys.argv
    ngpu = int(sys.argv[sys.argv.index('--gpu') + 1]) if '--gpu' in sys.argv else 2
    ncpu = int(sys.argv[sys.argv.index('--cpu') + 1]) if '--cpu' in sys.argv else 4
    if juego_abierto(): log('el juego está abierto; ciérralo primero'); sys.exit(2)
    arcs = sorted(glob.glob(DEMO + '*.arc'))
    unicas = {}; pend = []
    for a in arcs:
        for p, k, x in candidatas(a):
            if k in unicas: continue
            b = struct.unpack_from('<I', x, 8)[0]; unicas[k] = max((b >> 6) & 0x1FFF, (b >> 19) & 0x1FFF)
            if not os.path.exists(BASE + 'ia/' + k + '.png'):
                if not dry:
                    im, _ = A.tex_a_imagen(x); im.convert('RGBA').save(BASE + 'entrada/' + k + '.png')
                pend.append(k)
    log('texturas únicas', len(unicas), 'por escalar', len(pend))
    if dry: return
    pend.sort(key=lambda k: unicas[k])  # primero las pequeñas: avanza rápido y se ve progreso
    lotes = [pend[i:i + LOTE] for i in range(0, len(pend), LOTE)]
    hechas = 0
    with Pool(ngpu) as pool:
        for n in pool.imap_unordered(escalar_lote, lotes):
            if n < 0:
                log('parado (juego abierto o temperatura); lo hecho se conserva'); pool.terminate(); sys.exit(2)
            hechas += n
            if hechas % 60 < n: log('escaladas', hechas, 'de', len(pend))
    log('escalado terminado; empaqueto', len(arcs), 'archivos')
    with Pool(ncpu) as pool:
        res = pool.map(empaquetar, arcs, chunksize=1)
    if -2 in res: log('JUEGO ABIERTO durante el empaquetado: algunos archivos quedan para la próxima vez')
    log('FIN', sum(r for r in res if r > 0), 'texturas instaladas')

if __name__ == '__main__':
    main()

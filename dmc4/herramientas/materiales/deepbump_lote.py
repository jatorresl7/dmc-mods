# deepbump_lote.py: rehace los materiales (.ra) de las texturas que NO tienen mapa de normales (_NM). Antes su altura
# y su AO salían del brillo del color (óxido, manchas y arañazos quedaban como "sombras aleatorias"); ahora el mapa de
# normales lo estima DeepBump (red neuronal, github.com/HugoTini/DeepBump, GPLv3) y el resto del cálculo es el mismo
# que para las texturas con _NM (integración Frankot-Chellappa, AO por cavidades, juntas).
#   <venv>/bin/python deepbump_lote.py <rom> [--chord] [--prueba NOMBRE_BM] [--no-aplicar]
# --chord: usa CHORD (Ubisoft, GPU, mejor en casi todo según la prueba del 2026-12-02) en lugar de DeepBump (CPU).
# Se lanza con deepbump_lote.sh. Reanudable: lo ya hecho en materiales_deepbump/ no se repite.
# Al final (salvo --no-aplicar) mueve los .ra viejos a materiales_color_off/ y pone los nuevos en materiales/.
# Deshacer: mover de vuelta materiales_color_off/*.ra a materiales/.
import os, sys, re, time, shutil
import numpy as np
from PIL import Image
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import generar_ra as g
H = os.path.expanduser('~')
DB = H + '/captures/dmc4/herramientas_ext/DeepBump'
sys.path.insert(0, DB)
MOTOR = 'chord' if '--chord' in sys.argv else 'deepbump'
if MOTOR == 'deepbump':
    import onnxruntime as ort
    import utils_inference as ui
    ort.disable_telemetry_events()
DUAL = H + '/captures/dmc4/dual'
MAT, NUEVO, VIEJO = DUAL + '/materiales', DUAL + '/materiales_' + MOTOR, DUAL + '/materiales_color_off'
LOG = DUAL + '/materiales_lote.log'
# telas lisas (estandartes, ropa, capas) y piel/pelo: la red les inventa relieve; el usuario prefirió el material actual
CONSERVAR = ('nuno', 'cloth', 'clothes', 'flag', 'hata', 'mant', 'cape', 'skin', 'hair', 'face')
TAM_RED = 1024   # el .ra sale como mucho a 1024 (generar_ra.TAM_MAX): no hace falta pasar más a la red

_ses = None
_chord = None
def chord(alb):
    """CHORD (Ubisoft La Forge, SIGGRAPH Asia 2025): normal (x, y en -1..1) y rugosidad (0..1) a 1024 px."""
    global _chord
    import torch
    from torchvision.transforms import v2
    if _chord is None:
        CH = H + '/captures/dmc4/herramientas_ext/chord'; sys.path.insert(0, CH)
        from omegaconf import OmegaConf
        from huggingface_hub import hf_hub_download
        from chord import ChordModel
        from chord.io import load_torch_file
        m = ChordModel(OmegaConf.load(CH + '/config/chord.yaml'))
        m.load_state_dict(load_torch_file(hf_hub_download('Ubisoft/ubisoft-laforge-chord', 'chord_v1.safetensors')))
        _chord = m.eval().to('cuda')
    h, w = alb.shape[:2]
    x = torch.from_numpy(np.ascontiguousarray(alb.transpose(2, 0, 1))).float().to('cuda')
    x = v2.Resize(size=(1024, 1024), antialias=True)(x).unsqueeze(0)
    with torch.no_grad(), torch.autocast(device_type='cuda'):
        o = _chord(x)
    t = min(TAM_RED, max(h, w)); hh, ww = max(1, h * t // max(h, w)), max(1, w * t // max(h, w))
    n = v2.Resize(size=(hh, ww), antialias=True)(o['normal'].float())[0].clamp(0, 1).cpu().numpy()
    r = o['roughness'].float(); r = r.reshape(-1, 1, r.shape[-2], r.shape[-1])[:1]   # (1, 1, H, W) venga como venga
    r = v2.Resize(size=(hh, ww), antialias=True)(r)[0, 0].clamp(0, 1).cpu().numpy()
    return ((n[0] - 0.5) * 2, (n[1] - 0.5) * 2), r

def normales(alb):
    """Mapa de normales (x, y en -1..1) estimado por DeepBump a partir del color (h, w, 3) en 0..1."""
    global _ses
    if _ses is None:
        so = ort.SessionOptions(); so.intra_op_num_threads = os.cpu_count()
        _ses = ort.InferenceSession(DB + '/deepbump256.onnx', so, providers=['CPUExecutionProvider'])
    h, w = alb.shape[:2]
    while max(h, w) > TAM_RED: h, w = max(1, h // 2), max(1, w // 2)
    if (h, w) != alb.shape[:2]:
        alb = np.array(Image.fromarray((alb * 255).astype(np.uint8)).resize((w, h), Image.BOX)) / 255.0
    img = alb.mean(2, keepdims=True).transpose(2, 0, 1).astype(np.float32)   # gris, C,H,W (como module_color_to_normals)
    t, st = 256, 256 - 256 // 6   # tesela 256, solape SMALL
    if h < t or w < t:   # la red trabaja en teselas de 256: las texturas pequeñas se repiten (son de mosaico)
        img = np.tile(img, (1, -(-t // h), -(-t // w)))
    tiles, pad = ui.tiles_split(img, (t, t), (st, st))
    pred = ui.tiles_merge(ui.tiles_infer(tiles, _ses), (st, st), (3, img.shape[1], img.shape[2]), pad)
    pred = ui.normalize(pred)[:, :h, :w]
    return (pred[0] - 0.5) * 2, (pred[1] - 0.5) * 2

def objetivo():
    """Huellas cuyo .ra salió del color (según el registro del lote)."""
    r = re.compile(r'-> ([0-9a-f]{16})\.ra .*altura de luminancia')
    return {m.group(1) for l in open(LOG, errors='ignore') for m in [r.search(l)] if m}

def main():
    rom = sys.argv[1]
    prueba = sys.argv[sys.argv.index('--prueba') + 1] if '--prueba' in sys.argv else None
    os.makedirs(NUEVO, exist_ok=True)
    # Objetivo: TODA textura de color sin _NM utilizable, mirándolo en el propio .arc. (Antes se sacaba del registro
    # materiales_lote.log y se saltaban las generadas en pasadas anteriores, p. ej. todo st304.)
    hechas = {f[:16] for f in os.listdir(NUEVO) if f.endswith('.ra')}
    arcs = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(rom, followlinks=True) for f in fs if f.lower().endswith('.arc'))
    t0 = time.time(); n = err = 0
    for a in arcs:
        try: texs = g.leer_arc(a)
        except Exception as e: print('ERROR leyendo', a, e, flush=True); continue
        for nom in sorted(texs):
            if prueba and nom != prueba: continue
            if nom.rsplit('_', 1)[-1] not in ('BM', 'NUKI') or any(x in nom for x in g.EXCLUIR) or g.EFECTO.match(nom): continue
            if any(x in nom.lower() for x in CONSERVAR): continue
            try:
                nm = texs.get(nom.rsplit('_', 1)[0] + '_NM')
                if nm is not None and g.cabecera(nm)[2] == 0x1f and not prueba: continue   # tiene mapa de normales del juego
                alb, hu = g.albedo(texs, nom)
                if alb is None: continue
                hx = '%016x' % hu
                if hx in hechas and not prueba: continue
                if MOTOR == 'chord':
                    nxy, rug = chord(alb)
                    g.generar(texs, nom, NUEVO, png=bool(prueba), nm_xy=nxy, rehacer=True, motor='chord', rug_ext=rug)
                else:
                    g.generar(texs, nom, NUEVO, png=bool(prueba), nm_xy=normales(alb), rehacer=True)
                hechas.add(hx); n += 1
                if n % 25 == 0: print('[%d] %.0f s' % (n, time.time() - t0), flush=True)
            except Exception as e:
                err += 1; print('ERROR', a, nom, e, flush=True)
        if prueba and n: break
    print('hechas %d, errores %d, %.0f s' % (n, err, time.time() - t0), flush=True)
    if prueba or '--no-aplicar' in sys.argv: return
    os.makedirs(VIEJO, exist_ok=True); m = 0
    for f in os.listdir(NUEVO):
        if not f.endswith('.ra'): continue
        if os.path.exists(MAT + '/' + f) and not os.path.exists(VIEJO + '/' + f): shutil.move(MAT + '/' + f, VIEJO + '/' + f)
        shutil.copy(NUEVO + '/' + f, MAT + '/' + f); m += 1
    print('aplicadas %d (las viejas en %s)' % (m, VIEJO), flush=True)

if __name__ == '__main__':
    main()

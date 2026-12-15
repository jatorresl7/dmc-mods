# auto.py: traduce y compila con #define MEJORA todos los shaders de material del juego que no tienen versión hecha a
# mano (instalar_vivo.sh), y los deja en ~/captures/dmc4/dual/vivo/<huella>.dxbc.
#   python3 auto.py [--solo-traducir]
# Fuentes de ensamblador: ~/captures/dmc4/dual/shaders (volcado del addon) y ~/captures/dmc4/shaders/volcado_asm (DXVK).
# El HLSL generado queda en ~/captures/dmc4/shaders/auto/<huella>.hlsl (compila con o sin MEJORA).
import glob, os, re, subprocess, sys, shutil, tempfile
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import traductor
H = os.path.expanduser('~')
FUENTES = [H + '/captures/dmc4/dual/shaders', H + '/captures/dmc4/shaders/volcado_asm']
SALIDA = H + '/captures/dmc4/shaders/auto'
VIVO = H + '/captures/dmc4/dual/vivo'
PROTON = H + '/.local/share/Steam/steamapps/common/Proton - Experimental/files/bin/wine'

def es_material(t):
    tex = re.findall(r'^// (t\w+)\s+texture', t, re.M)
    return 'tAlbedoMap' in tex and ('fSHCoef' in t or 'tLightMaskMap' in tex or 'fLightMapScale' in t)

def desensamblar_nuevos(env, tmp):
    """Desensambla los .dxbc del volcado del addon que aún no tienen .asm (disasm.exe recibe una carpeta)."""
    d = FUENTES[0]
    pend = [f for f in glob.glob(d + '/*.dxbc') if not os.path.exists(f[:-5] + '.asm')]
    if not pend: return 0
    c = tmp + '/dis'; os.makedirs(c, exist_ok=True)
    for f in pend: shutil.copy(f, c)
    shutil.copy(AQUI + '/disasm.exe', tmp)
    subprocess.run([PROTON, 'disasm.exe', 'Z:' + c.replace('/', '\\')], cwd=tmp, env=env, capture_output=True)
    n = 0
    for f in glob.glob(c + '/*.asm'):
        shutil.copy(f, d); n += 1
    return n

def main():
    a_mano = {l.split(':')[0] for l in open(AQUI + '/instalar_vivo.sh') if re.match(r'^[0-9a-f]{16}:', l)}
    os.makedirs(SALIDA, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='dmc4_auto_')
    shutil.copy(AQUI + '/compilar.exe', tmp)
    dll = H + '/.local/share/Steam/steamapps/common/Special Edition/d3dcompiler_47.dll'
    if os.path.exists(dll): shutil.copy(dll, tmp)
    env = dict(os.environ, WINEDEBUG='-all', WINEDLLOVERRIDES='d3dcompiler_47=n;mscoree,mshtml=')
    env.setdefault('WINEPREFIX', tmp + '/pfx')
    print('desensamblados nuevos:', desensamblar_nuevos(env, tmp))
    asm = {}
    for d in FUENTES:
        for f in glob.glob(d + '/*.asm'):
            asm.setdefault(os.path.basename(f)[:16], f)
    ok = sin_ganchos = err = nuevos = 0; fallos = []
    for h, f in sorted(asm.items()):
        t = open(f, errors='ignore').read()
        if h in a_mano or not es_material(t):
            continue
        try:
            hlsl, g, mejora = traductor.traducir(t, h)
        except Exception as e:
            err += 1; fallos.append((h, 'traducción: %s' % e)); continue
        open('%s/%s.hlsl' % (SALIDA, h), 'w').write(hlsl)
        if not mejora:
            sin_ganchos += 1; continue
        if os.path.exists('%s/%s.dxbc' % (VIVO, h)) and '--todo' not in sys.argv:
            ok += 1; continue
        if '--solo-traducir' in sys.argv:
            ok += 1; continue
        open(tmp + '/t.hlsl', 'w').write('#define MEJORA\n' + hlsl)
        r = subprocess.run([PROTON, 'compilar.exe', 't.hlsl', 't.dxbc', 'ps_4_0'], cwd=tmp, env=env, capture_output=True, text=True, errors='ignore')
        if os.path.exists(tmp + '/t.dxbc') and 'ok ' in r.stdout:
            shutil.copy(tmp + '/t.dxbc', '%s/%s.dxbc' % (VIVO, h)); os.remove(tmp + '/t.dxbc'); ok += 1; nuevos += 1
        else:
            err += 1; fallos.append((h, ' '.join(l for l in (r.stdout + r.stderr).splitlines() if 'error' in l)[:200]))
    if nuevos:   # el addon ve el cambio de fecha y recarga vivo/ solo (igual que F9)
        open(VIVO + '/.listo', 'w').write('%d\n' % nuevos)
    print('nuevos %d · instalados %d, sin ganchos (se quedan como Capcom) %d, errores %d' % (nuevos, ok, sin_ganchos, err))
    for h, e in fallos: print('  ERROR', h, e)
    shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    main()

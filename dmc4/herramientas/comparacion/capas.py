#!/usr/bin/env python3
"""Cambia DMC4 SE entre texturas ORIGINALES y texturas IA para hacer comparaciones.

  capas.py guardar-ia     copia el estado actual (IA) del juego a CAPAS/ia/ (hacer una vez, tras escalar)
  capas.py original       el juego usa los .arc originales (enlaces a los respaldos)
  capas.py ia             el juego usa los .arc mejorados (enlaces a CAPAS/ia/)
  capas.py estado         muestra qué capa está activa en cada carpeta
  capas.py dlss on|off    estado inicial de DLSS 5 al arrancar (ReShade.ini, [DLSS5] Enabled); en juego: F7

Con el juego CERRADO. Nunca escribe en los respaldos: solo crea enlaces que apuntan a ellos.
Rutas configurables con DMC4_CAPTURES y DMC4_GAME.
"""
import os, re, shutil, subprocess, sys

CAP = os.environ.get('DMC4_CAPTURES', os.path.expanduser('~/captures/dmc4')) + '/'
GAME = os.environ.get('DMC4_GAME', os.path.expanduser(
    '~/.local/share/Steam/steamapps/common/Special Edition')) + '/'
ROM = GAME + 'nativeDX10/rom/'
IA = CAP + 'capas/ia/'


def original_de(rel):
    """Ruta del .arc original (sin ninguna mejora) para un archivo de rom/, o None."""
    d, n = os.path.split(rel)
    cands = {
        'enemy': [CAP + 'enemigos/respaldo_enemy/' + n],
        'room': [CAP + 'texturas/respaldo_arc/' + n] if n == 'st000.arc' else [CAP + 'escenarios/respaldo_room/' + n],
        'player': [CAP + 'modelos/respaldo_arc/' + n, CAP + 'respaldo_pre_2048/player/' + n],
        'player/costume': [CAP + 'respaldo_pre_2048/player/costume/' + n],
        'demo': [CAP + 'respaldo_demo/' + n],
    }.get(d, [])
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def archivos():
    """Archivos de rom/ que tienen versión original y mejorada."""
    out = []
    for d in ('enemy', 'room', 'player', 'player/costume', 'demo'):
        for n in sorted(os.listdir(ROM + d)):
            rel = d + '/' + n
            if n.endswith('.arc') and original_de(rel):
                out.append(rel)
    return out


def en_marcha(pat):
    """PIDs cuyo comando contiene pat, sin contar shells (que solo lo mencionan) ni este proceso."""
    r = subprocess.run(['pgrep', '-f', pat], capture_output=True, text=True).stdout.split()
    pids = []
    for p in r:
        try: comm = open(f'/proc/{p}/comm').read().strip()
        except OSError: continue
        if int(p) != os.getpid() and comm not in ('zsh', 'bash', 'sh', 'fish', 'timeout', 'pgrep'):
            pids.append(p)
    return pids


def comprobar_cerrado():
    for pat in ('DevilMayCry4SpecialEdition.exe', 'texturas/grande.py', 'texturas/noche.py', 'demo.py'):
        if en_marcha(pat):
            sys.exit(f'Abierto o en marcha: {pat}. Ciérralo antes de cambiar de capa.')


def guardar_ia():
    comprobar_cerrado()
    n = 0
    for rel in archivos():
        src, dst = ROM + rel, IA + rel
        if os.path.islink(src):
            continue  # ya es un enlace: la versión IA ya está guardada
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel.startswith('demo/'):
            # las cinemáticas ocupan ~25 GB: se MUEVEN (mismo disco, instantáneo) y se deja un enlace
            os.replace(src, dst); os.symlink(dst, src); n += 1
            continue
        if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(src):
            continue
        shutil.copy2(src, dst + '.tmp'); os.replace(dst + '.tmp', dst); n += 1
    print(f'guardados {n} archivos en {IA}')


def poner(capa):
    comprobar_cerrado()
    faltan = [r for r in archivos() if not os.path.islink(ROM + r) and not os.path.isfile(IA + r)]
    if faltan:
        sys.exit(f'{len(faltan)} archivos mejorados aún no están guardados (p. ej. {faltan[0]}). '
                 'Ejecuta primero: capas.py guardar-ia')
    for rel in archivos():
        destino = original_de(rel) if capa == 'original' else IA + rel
        if not os.path.isfile(destino):
            print('falta', destino); continue
        tmp = ROM + rel + '.enlace'
        if os.path.lexists(tmp): os.remove(tmp)
        os.symlink(destino, tmp)
        os.replace(tmp, ROM + rel)
    print('capa activa:', capa)


def estado():
    from collections import Counter
    c = Counter()
    for rel in archivos():
        p = ROM + rel
        if not os.path.islink(p): k = 'archivo propio (sin capas)'
        elif os.readlink(p).startswith(IA): k = 'ia'
        else: k = 'original'
        c[(os.path.dirname(rel), k)] += 1
    for (d, k), n in sorted(c.items()):
        print(f'{d:16} {k:28} {n}')
    ini = GAME + 'ReShade.ini'
    if os.path.isfile(ini):
        m = re.search(r'\[DLSS5\][^\[]*?Enabled=(\d)', open(ini, encoding='utf-8', errors='replace').read())
        print('DLSS 5 al arrancar:', {'1': 'on', '0': 'off'}.get(m.group(1) if m else '', 'desconocido'))


def dlss(on):
    comprobar_cerrado()
    ini = GAME + 'ReShade.ini'
    t = open(ini, encoding='utf-8', errors='replace').read()
    t2, n = re.subn(r'(\[DLSS5\][^\[]*?Enabled=)\d', r'\g<1>' + ('1' if on else '0'), t)
    if not n: sys.exit('No encontré [DLSS5] Enabled en ReShade.ini')
    open(ini, 'w', encoding='utf-8').write(t2)
    print('DLSS 5 al arrancar:', 'on' if on else 'off')


if __name__ == '__main__':
    a = sys.argv[1:] or ['estado']
    if a[0] == 'guardar-ia': guardar_ia()
    elif a[0] in ('original', 'ia'): poner(a[0])
    elif a[0] == 'estado': estado()
    elif a[0] == 'dlss' and len(a) > 1 and a[1] in ('on', 'off'): dlss(a[1] == 'on')
    else: print(__doc__)

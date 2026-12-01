#!/usr/bin/env python3
"""Graba una escena del Story Theater con el juego en gamescope sin pantalla (headless.sh).

  grabar_hl.py <carpeta> <etiqueta> <seg1,seg2,...>

Requisito: Theater > Scene Select con la escena elegida en pantalla.
Pulsa Return (empieza), BackSpace a los 3 s (oculta la barra del Theater), captura con ReShade (Impr Pant)
en cada segundo indicado y sale con Escape. Guarda <carpeta>/<etiqueta>_<seg>.png a 1920x1080 sin tocar.
"""
import glob, os, shutil, subprocess, sys, time

GAME = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/')
ENV = dict(os.environ, DISPLAY=open(os.path.expanduser('~/captures/dmc4/headless/display')).read().strip())


def tecla(k, hold=0.15):
    subprocess.run(['xdotool', 'keydown', k], env=ENV); time.sleep(hold)
    subprocess.run(['xdotool', 'keyup', k], env=ENV)


def pngs():
    return set(glob.glob(GAME + '*.png'))


def main():
    carpeta, etiqueta = sys.argv[1], sys.argv[2]
    segs = sorted(float(s) for s in sys.argv[3].split(','))
    os.makedirs(carpeta, exist_ok=True)
    w = subprocess.run(['xdotool', 'search', '--name', 'DEVIL MAY CRY 4 Special Edition'], env=ENV,
                       capture_output=True, text=True).stdout.split()
    if w: subprocess.run(['xdotool', 'windowfocus', w[0]], env=ENV)
    previas = pngs()
    tecla('Return'); t0 = time.monotonic(); oculto = False
    orden = []
    for s in segs:
        if not oculto and s > 3.5:
            while time.monotonic() - t0 < 3: time.sleep(0.01)
            tecla('BackSpace'); oculto = True
        while time.monotonic() - t0 < s: time.sleep(0.005)
        tecla('Print', 0.1); orden.append(s)
    time.sleep(2); tecla('Escape')
    for _ in range(60):
        nuevas = sorted(pngs() - previas, key=os.path.getmtime)
        if len(nuevas) >= len(orden): break
        time.sleep(0.5)
    time.sleep(1)
    nuevas = sorted(pngs() - previas, key=os.path.getmtime)
    for s, f in zip(orden, nuevas):
        shutil.move(f, os.path.join(carpeta, f'{etiqueta}_{s:g}.png'))
    print('listo', etiqueta, len(nuevas), 'de', len(orden), 'capturas')


if __name__ == '__main__':
    main()

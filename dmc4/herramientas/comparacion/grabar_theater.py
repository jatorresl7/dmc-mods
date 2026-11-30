#!/usr/bin/env python3
"""Captura una cinemática del Story Theater en segundos fijos, para repetirla igual en cada capa.

  grabar_theater.py <carpeta> <etiqueta> <seg1,seg2,...> [--monitor X,Y,W,H]

Requisito: el juego está en el menú Story Theater con PLAY ALL seleccionado.
Pulsa ENTER (empieza la escena), BACKSPACE a los 3 s (oculta la barra del Theater),
captura en cada segundo indicado y sale con ESC al terminar.
Guarda <carpeta>/<etiqueta>_<seg>.png (solo el monitor del juego).
"""
import os, subprocess, sys, time

HERR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TECLAS = os.path.join(HERR, 'entrada', 'teclas.py')
FOCO = os.path.join(HERR, 'entrada', 'foco.sh')


def teclas(*k):
    subprocess.run([sys.executable, TECLAS, *k], check=True)


def main():
    carpeta, etiqueta = sys.argv[1], sys.argv[2]
    segs = [float(s) for s in sys.argv[3].split(',')]
    mon = (0, 0, 1920, 1080)
    if '--monitor' in sys.argv:
        mon = tuple(int(v) for v in sys.argv[sys.argv.index('--monitor') + 1].split(','))
    os.makedirs(carpeta, exist_ok=True)
    subprocess.run(['bash', FOCO], check=False)
    teclas('ENTER')
    t0 = time.monotonic()
    oculto = False
    crudos = []
    for s in sorted(segs):
        if not oculto and s > 3.5:
            while time.monotonic() - t0 < 3: time.sleep(0.02)
            teclas('BACKSPACE'); oculto = True
        while time.monotonic() - t0 < s: time.sleep(0.01)
        f = os.path.join(carpeta, f'.{etiqueta}_{s:g}.full.png')
        subprocess.Popen(['spectacle', '-b', '-n', '-f', '-o', f], stderr=subprocess.DEVNULL)
        crudos.append((s, f))
    time.sleep(3)
    teclas('ESC')
    from PIL import Image
    for s, f in crudos:
        for _ in range(50):
            if os.path.exists(f) and os.path.getsize(f) > 0: break
            time.sleep(0.2)
        try:
            x, y, w, h = mon
            Image.open(f).crop((x, y, x + w, y + h)).save(os.path.join(carpeta, f'{etiqueta}_{s:g}.png'))
            os.remove(f)
        except Exception as e:
            print('falló', s, e)
    print('listo', etiqueta, len(crudos), 'capturas')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""Graba una escena del Story Theater con el juego EN VIVO.
Return/BackSpace van por un teclado virtual (uinput): el juego no hace caso a xdotool.
F11 va por xdotool (DISPLAY :0), que ReShade sí recibe.

  grabar_vivo.py <etiqueta> <seg1,seg2,...> [duración]

Requisito: Theater > Scene Select con la escena elegida. Pulsa Return, BackSpace a los 3 s (oculta la barra)
y F11 en cada segundo: el addon dlss5_live guarda una ráfaga de parejas del MISMO fotograma
sin DLSS (_off) y con DLSS (_on) en DumpDir (~/captures/dmc4/dual). Al terminar mueve la ráfaga a dual/<etiqueta>/.
"""
import fcntl, glob, os, shutil, struct, subprocess, sys, time

DUAL = os.path.expanduser('~/captures/dmc4/dual/')
ENV = dict(os.environ, DISPLAY=':0')


UK = {'Return': 28, 'BackSpace': 14, 'Escape': 1}
_fd = None


def uinput():
    global _fd
    _fd = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(_fd, 0x40045564, 1)
    for c in UK.values(): fcntl.ioctl(_fd, 0x40045565, c)
    os.write(_fd, struct.pack('80sHHHHi', b'teclado-virtual', 3, 1, 1, 1, 0) + b'\0' * (4 * 64 * 4))
    fcntl.ioctl(_fd, 0x5501); time.sleep(1.0)


def ev(t, c, v):
    s = time.time(); os.write(_fd, struct.pack('qqHHi', int(s), int((s % 1) * 1e6), t, c, v))


def tecla(k, hold=0.08):
    if k in UK:
        ev(1, UK[k], 1); ev(0, 0, 0); time.sleep(hold); ev(1, UK[k], 0); ev(0, 0, 0)
        return
    subprocess.run(['xdotool', 'keydown', k], env=ENV); time.sleep(hold)
    subprocess.run(['xdotool', 'keyup', k], env=ENV)


def main():
    etiqueta = sys.argv[1]
    segs = sorted(float(s) for s in sys.argv[2].split(','))
    dur = float(sys.argv[3]) if len(sys.argv) > 3 else segs[-1] + 3
    subprocess.run(['bash', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'entrada', 'foco.sh')])
    uinput()
    previas = set(glob.glob(DUAL + '*.bmp'))
    tecla('Return'); t0 = time.monotonic(); oculto = False
    marcas = []
    for s in segs:
        if not oculto and s > 3.5:
            while time.monotonic() - t0 < 3: time.sleep(0.01)
            tecla('BackSpace'); oculto = True
        while time.monotonic() - t0 < s: time.sleep(0.005)
        tecla('F11'); marcas.append((s, time.time()))
    while time.monotonic() - t0 < dur: time.sleep(0.1)
    tecla('Escape'); time.sleep(3)
    nuevas = sorted(set(glob.glob(DUAL + '*.bmp')) - previas, key=os.path.getmtime)
    dst = DUAL + etiqueta + '/'; os.makedirs(dst, exist_ok=True)
    # cada archivo se asigna al segundo de la última F11 anterior a su escritura
    for f in nuevas:
        m = os.path.getmtime(f); s = max([x for x, t in marcas if t <= m + 0.05] or [segs[0]])
        shutil.move(f, dst + f's{s:05.1f}_' + os.path.basename(f))
    print('listo', etiqueta, len(nuevas), 'archivos en', dst)


if __name__ == '__main__':
    main()

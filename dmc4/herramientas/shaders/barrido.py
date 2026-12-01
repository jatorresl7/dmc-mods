#!/usr/bin/env python3
"""Decodifica el barrido por bits del addon (tecla Fin) y dibuja qué shader pinta cada píxel.
  barrido.py [carpeta=~/captures/dmc4/dual/barrido]
Entradas: fase_00 (normal), fase_01 (objetos negros), fase_02 (objetos blancos), fase_03.. (un bit cada una), ids.txt.
Salidas: mapa.png (cada shader de un color, con su número), cobertura.txt (porcentaje de pantalla por shader)."""
import os, sys, glob, colorsys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

d = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else '~/captures/dmc4/dual/barrido')
ids = dict(l.split() for l in open(os.path.join(d, 'ids.txt')))
f = lambda n: np.asarray(Image.open(os.path.join(d, f'fase_{n:02d}.bmp')).convert('RGB'), np.float32).mean(2)
normal = np.asarray(Image.open(os.path.join(d, 'fase_00.bmp')).convert('RGB'))
negro, blanco = f(1), f(2)
nb = len(glob.glob(os.path.join(d, 'fase_*.bmp'))) - 3
obj = (blanco - negro) > 20                      # píxeles que pinta algún shader de objeto
mid = (blanco + negro) / 2
idm = np.zeros(negro.shape, np.int32)
for b in range(nb):
    idm |= ((f(3 + b) > mid).astype(np.int32) << b)
idm[~obj] = 0
total = idm.size
cob = sorted(((int((idm == int(k)).sum()), k, v) for k, v in ids.items()), reverse=True)
with open(os.path.join(d, 'cobertura.txt'), 'w') as o:
    for n, k, v in cob:
        if n: o.write(f'{k:>3} {v} {100 * n / total:6.2f} %\n')
# mapa: cada shader con un color, mezclado con la imagen normal
pal = {int(k): tuple(int(255 * c) for c in colorsys.hsv_to_rgb((int(k) * 0.618) % 1, 0.85, 1)) for k in ids}
col = np.zeros(normal.shape, np.uint8)
for k, c in pal.items(): col[idm == k] = c
mapa = np.where(obj[..., None], (0.35 * normal + 0.65 * col), normal * 0.5).astype(np.uint8)
im = Image.fromarray(mapa); dr = ImageDraw.Draw(im)
try: fnt = ImageFont.truetype('/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', 26)
except Exception: fnt = None
for n, k, v in cob:
    if n < total * 0.003: continue
    ys, xs = np.nonzero(idm == int(k)); y, x = int(np.median(ys)), int(np.median(xs))
    dr.text((x, y), k, fill='white', font=fnt, stroke_width=3, stroke_fill='black')
im.save(os.path.join(d, 'mapa.png'))
print(open(os.path.join(d, 'cobertura.txt')).read())

#!/usr/bin/env python3
"""Junta las 4 versiones de un mismo fotograma: original / original+DLSS / IA / IA+DLSS.
  cuatro.py <dual/escena_original> <dual/escena_ia> <salida> s011.0 [s008.0 ...]
Para cada ráfaga de la grabación original busca, entre TODOS los fotogramas de la grabación IA, el más parecido
(imagen sin DLSS reducida a 192x108 en grises y suavizada: compara encuadre y pose, no detalle de textura).
Guarda <salida>/<escena>_<seg>_cuadro.png (2x2, cada uno a 1920x1080 sin escalar) y las 4 sueltas."""
import glob, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

def firma(f):
    im = Image.open(f).convert('L').resize((192, 108), Image.BILINEAR).filter(ImageFilter.GaussianBlur(1.5))
    a = np.asarray(im, np.float32); return (a - a.mean()) / (a.std() + 1e-3)

orig, ia, out = sys.argv[1:4]; os.makedirs(out, exist_ok=True)
esc = os.path.basename(orig.rstrip('/')).split('_')[0]
cand = sorted(glob.glob(os.path.join(ia, 's*_off.bmp'))); F = np.stack([firma(f) for f in cand])
try: fnt = ImageFont.truetype('/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', 44)
except Exception: fnt = None
for s in sys.argv[4:]:
    best = None
    for fo in sorted(glob.glob(os.path.join(orig, s + '_*_off.bmp'))):
        d = ((F - firma(fo)) ** 2).mean(axis=(1, 2)); i = int(d.argmin())
        if best is None or d[i] < best[0]: best = (d[i], fo, cand[i])
    err, fo, fi = best
    ims = [(fo, 'Original'), (fo.replace('_off', '_on'), 'Original + DLSS'), (fi, 'Texturas IA'), (fi.replace('_off', '_on'), 'Texturas IA + DLSS')]
    g = Image.new('RGB', (3840, 2160)); base = f'{out}/{esc}_{s}'
    for k, (f, t) in enumerate(ims):
        im = Image.open(f).convert('RGB'); im.save(f'{base}_{k + 1}_{t.replace(" + ", "_").replace(" ", "_").lower()}.png')
        d = ImageDraw.Draw(im); d.rectangle((0, 0, 560, 74), fill=(0, 0, 0)); d.text((18, 12), t, fill=(118, 185, 0), font=fnt)
        g.paste(im, ((k % 2) * 1920, (k // 2) * 1080))
    g.save(base + '_cuadro.png'); print(f'{base}_cuadro.png  diferencia de encuadre {err:.3f}  ({os.path.basename(fi)})')

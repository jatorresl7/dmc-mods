#!/usr/bin/env python3
"""Hoja de miniaturas de una grabación de grabar_vivo.py: primera pareja de cada ráfaga (sin DLSS | con DLSS).
  hoja_dual.py <carpeta dual/etiqueta> <salida.jpg>"""
import collections, glob, os, sys
from PIL import Image, ImageDraw
d, out = sys.argv[1], sys.argv[2]
g = collections.OrderedDict()
for f in sorted(glob.glob(os.path.join(d, 's*_off.bmp'))): g.setdefault(os.path.basename(f)[:6], []).append(f)
W, H = 320, 180; ks = list(g); cols = 2
sh = Image.new('RGB', (W * 2 * cols + 10 * (cols - 1), H * ((len(ks) + cols - 1) // cols)))
for i, k in enumerate(ks):
    for j, f in enumerate((g[k][0], g[k][0].replace('_off', '_on'))):
        im = Image.open(f).convert('RGB').resize((W, H)); ImageDraw.Draw(im).text((5, 5), k + (' off', ' on')[j], fill='yellow')
        sh.paste(im, ((i % cols) * (2 * W + 10) + j * W, (i // cols) * H))
sh.save(out, quality=80)

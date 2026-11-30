#!/usr/bin/env python3
"""Monta las capturas de una escena en una cuadrícula 2x2 y en recortes ampliados.

  montar.py <carpeta> <escena> [x y ancho alto]

Espera en <carpeta> cuatro capturas con el mismo encuadre:
  <escena>_original.png   texturas originales, DLSS 5 apagado
  <escena>_texturas.png   texturas IA, DLSS 5 apagado
  <escena>_dlss.png       texturas originales, DLSS 5 encendido
  <escena>_ambas.png      texturas IA, DLSS 5 encendido
Genera <escena>_cuadricula.jpg y, si se da un recorte, <escena>_recorte.jpg (las 4 versiones ampliadas).
"""
import os, sys
from PIL import Image, ImageDraw, ImageFont

CAPAS = [('original', 'Original'), ('texturas', 'Texturas IA'), ('dlss', 'DLSS 5'), ('ambas', 'Texturas IA + DLSS 5')]


def fuente(t):
    for f in ('/usr/share/fonts/TTF/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'):
        if os.path.exists(f): return ImageFont.truetype(f, t)
    return ImageFont.load_default()


def etiquetar(im, texto):
    d = ImageDraw.Draw(im); f = fuente(max(16, im.width // 40))
    x0, y0, x1, y1 = d.textbbox((0, 0), texto, font=f); pad = 10
    d.rectangle((0, 0, x1 + 2 * pad, y1 + 2 * pad), fill=(0, 0, 0))
    d.text((pad, pad), texto, font=f, fill=(255, 255, 255))
    return im


def main():
    carpeta, escena = sys.argv[1], sys.argv[2]
    ims = []
    for k, nombre in CAPAS:
        p = os.path.join(carpeta, f'{escena}_{k}.png')
        if not os.path.exists(p): sys.exit(f'falta {p}')
        ims.append((nombre, Image.open(p).convert('RGB')))
    w, h = ims[0][1].size
    if any(im.size != (w, h) for _, im in ims): sys.exit('las capturas no tienen el mismo tamaño')
    g = 4
    cu = Image.new('RGB', (2 * w + g, 2 * h + g), (0, 0, 0))
    for i, (nombre, im) in enumerate(ims):
        cu.paste(etiquetar(im.copy(), nombre), ((i % 2) * (w + g), (i // 2) * (h + g)))
    cu.thumbnail((2560, 2560), Image.LANCZOS)
    cu.save(os.path.join(carpeta, f'{escena}_cuadricula.jpg'), quality=92)
    if len(sys.argv) >= 7:
        x, y, rw, rh = map(int, sys.argv[3:7]); esc = max(1, 640 // rw)
        re = Image.new('RGB', (4 * rw * esc + 3 * g, rh * esc), (0, 0, 0))
        for i, (nombre, im) in enumerate(ims):
            c = im.crop((x, y, x + rw, y + rh)).resize((rw * esc, rh * esc), Image.NEAREST)
            re.paste(etiquetar(c, nombre), (i * (rw * esc + g), 0))
        re.save(os.path.join(carpeta, f'{escena}_recorte.jpg'), quality=92)
    print('listo:', escena)


if __name__ == '__main__':
    main()

# Mete texturas mejoradas (PNG) en un .arc de DMC4 SE.
# empaquetar.py <arc_original> <arc_salida> <dir_png>
#   En dir_png, cada PNG se llama como la entrada del arc con '\' -> '__' (p.ej. scr__st000__stage__st000-t-kke_BM.png)
import io, os, struct, sys, zlib
from PIL import Image

TEX = 0x241F5DEB

def dxt_blocks(im, fourcc):
    """Comprime una imagen RGBA a bloques DXT1/DXT5 (sin cabecera DDS)."""
    w, h = im.size
    pw, ph = max(4, (w + 3) // 4 * 4), max(4, (h + 3) // 4 * 4)
    if (pw, ph) != (w, h):
        c = Image.new('RGBA', (pw, ph)); c.paste(im, (0, 0)); im = c
    b = io.BytesIO(); im.save(b, 'DDS', pixel_format=fourcc)
    return b.getvalue()[128:]

def retex(orig, png):
    a, b, c = struct.unpack('<III', orig[4:16])
    fmt = (c >> 8) & 0xFF
    fourcc = {0x13: 'DXT1', 0x17: 'DXT5'}[fmt]
    im = Image.open(png).convert('RGBA')
    w, h = im.size
    om = b & 0x3F; ow = (b >> 6) & 0x1FFF
    mips = om + max(0, (w // ow).bit_length() - 1)  # +1 nivel por cada duplicado
    datas = []
    for i in range(mips):
        mw, mh = max(1, w >> i), max(1, h >> i)
        lvl = im if i == 0 else im.resize((mw, mh), Image.LANCZOS)
        datas.append(dxt_blocks(lvl, fourcc))
    nb = (b & ~0x3F & ~(0x1FFF << 6) & ~(0x1FFF << 19)) | mips | (w << 6) | (h << 19)
    head = orig[:4] + struct.pack('<III', a, nb & 0xFFFFFFFF, c)
    off = 16 + 4 * mips; offs = []
    for d in datas:
        offs.append(off); off += len(d)
    return head + struct.pack('<%dI' % mips, *offs) + b''.join(datas)

def main():
    src, dst, pngdir = sys.argv[1:4]
    d = open(src, 'rb').read()
    n = struct.unpack('<H', d[6:8])[0]
    ents = []
    for i in range(n):
        e = d[8 + 80 * i: 88 + 80 * i]
        t, cs, ds, off = struct.unpack('<IIII', e[64:80])
        ents.append([e[:64], t, cs, ds, off])
    first = min(e[4] for e in ents)
    out = bytearray(d[:first])  # cabecera + tabla + relleno hasta los datos
    cambiadas = 0
    blobs = []
    for name, t, cs, ds, off in ents:
        raw = d[off:off + cs]
        p = name.split(b'\0')[0].decode('latin1')
        png = os.path.join(pngdir, p.replace('\\', '__') + '.png')
        binf = os.path.join(pngdir, p.replace('\\', '__') + '.bin')
        if os.path.exists(binf):  # reemplazo crudo de cualquier entrada (p. ej. un ean corregido)
            new = open(binf, 'rb').read()
            raw = zlib.compress(new, 9)
            ds = (ds & 0xE0000000) | len(new)
            cs = len(raw); cambiadas += 1
        elif t == TEX and os.path.exists(png):
            orig = zlib.decompress(raw) if cs != (ds & 0x1FFFFFFF) else raw
            new = retex(orig, png)
            raw = zlib.compress(new, 9)
            ds = (ds & 0xE0000000) | len(new)
            cs = len(raw); cambiadas += 1
        blobs.append((name, t, cs, ds, raw))
    pos = first
    for i, (name, t, cs, ds, raw) in enumerate(blobs):
        struct.pack_into('<64sIIII', out, 8 + 80 * i, name, t, cs, ds, pos)
        out += raw; pos += len(raw)
    open(dst, 'wb').write(out)
    print('texturas cambiadas:', cambiadas, 'tamano', len(d), '->', len(out))

if __name__ == '__main__':
    main()

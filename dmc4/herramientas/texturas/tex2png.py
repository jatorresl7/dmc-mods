# Convierte .tex de DMC4 SE (v0x9E, DXT1/DXT5) a PNG pasando por DDS. tex2png.py <in.tex> <out.png>
import struct, sys, io
from PIL import Image
d = open(sys.argv[1], 'rb').read()
b, c = struct.unpack('<II', d[8:16])
mips = b & 0x3F; w = (b >> 6) & 0x1FFF; h = (b >> 19) & 0x1FFF
fmt = (c >> 8) & 0xFF; nimg = c & 0xFF
fourcc = {0x13: b'DXT1', 0x17: b'DXT5'}[fmt]
off0 = struct.unpack('<I', d[16:20])[0]
bs = 8 if fourcc == b'DXT1' else 16
size = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * bs
pix = d[off0:off0 + size]
hdr = struct.pack('<4sIIIIIII44sII4sIIIIIIIIII', b'DDS ', 124, 0x1007 | 0x80000, h, w, size, 0, 1, b'\0' * 44,
                  32, 4, fourcc, 0, 0, 0, 0, 0, 0x1000, 0, 0, 0, 0)
im = Image.open(io.BytesIO(hdr + pix)); im.load()
im.save(sys.argv[2]); print(sys.argv[2], w, h, fourcc.decode(), 'mips', mips)

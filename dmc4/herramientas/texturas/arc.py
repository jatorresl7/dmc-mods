# Lista o extrae entradas de un .arc de MT Framework (DMC4). arc.py <arc> [filtro] [salida]
import struct, sys, zlib, os
f, filt, out = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else ''), (sys.argv[3] if len(sys.argv) > 3 else None)
d = open(f, 'rb').read()
ver, n = struct.unpack('<HH', d[4:8])
for i in range(n):
    e = d[8+80*i:8+80*(i+1)]
    p = e[:64].split(b'\0')[0].decode('latin1'); t, cs, ds, off = struct.unpack('<IIII', e[64:80])
    if t != 0x241F5DEB or filt not in p: continue
    data = zlib.decompress(d[off:off+cs]) if cs != (ds & 0x1FFFFFFF) else d[off:off+cs]
    print(p, len(data), data[:4], data[4:16].hex())
    if out:
        o = os.path.join(out, p.replace('\\', '__') + '.tex'); open(o, 'wb').write(data)

# Índice para formatos que faltaban (todo lo que no es 0x13/0x17). Escribe la huella con bloque de 8 y de 16 bytes
# cuando el formato es desconocido, para descubrir cuál coincide con las huellas del addon.
import struct, zlib, os, sys, ctypes, collections
lib = ctypes.CDLL(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'libfnv.so')); lib.fnv.restype = ctypes.c_uint64
lib.fnv.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
ROOT, OUT = sys.argv[1], sys.argv[2]
fmts = collections.Counter(); n = 0
with open(OUT, 'w') as out:
    for dp, _, fs in os.walk(ROOT):
        for fn in fs:
            if not fn.lower().endswith('.arc'): continue
            p = os.path.join(dp, fn)
            try: d = open(p, 'rb').read(); ver, cnt = struct.unpack('<HH', d[4:8])
            except Exception: continue
            for i in range(cnt):
                e = d[8+80*i:8+80*(i+1)]
                name = e[:64].split(b'\0')[0].decode('latin1')
                t, cs, ds, off = struct.unpack('<IIII', e[64:80])
                if t != 0x241F5DEB: continue
                try: data = zlib.decompress(d[off:off+cs]) if cs != (ds & 0x1FFFFFFF) else d[off:off+cs]
                except Exception: continue
                b, c = struct.unpack('<II', data[8:16]); w = (b >> 6) & 0x1FFF; h = (b >> 19) & 0x1FFF; fmt = (c >> 8) & 0xFF
                fmts[fmt] += 1
                if fmt in (0x13, 0x17): continue
                off0 = struct.unpack('<I', data[16:20])[0]
                for bs in (8, 16):
                    size = max(1, (w+3)//4) * max(1, (h+3)//4) * bs
                    if off0 + size > len(data): continue
                    out.write('%016x %s %d %d %02x %s %d\n' % (lib.fnv(data[off0:off0+size], size), name, w, h, fmt, os.path.relpath(p, ROOT), bs)); n += 1
print('entradas', n); print({hex(k): v for k, v in fmts.items()})

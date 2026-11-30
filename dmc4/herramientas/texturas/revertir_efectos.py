# Devuelve a los bytes originales (respaldo_enemy) las texturas 'effect__...' de los .arc de enemigos.
# Las demás texturas de enemigos se quedan con la versión mejorada.
import glob, os, struct, sys
sys.path.insert(0, os.path.expanduser('~/captures/dmc4/modelos'))
TEX = 0x241F5DEB
R = os.path.expanduser('~/captures/dmc4/enemigos/respaldo_enemy/')
G = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/enemy/')

def tabla(d):
    n = struct.unpack('<H', d[6:8])[0]; out = []
    for i in range(n):
        e = d[8 + 80 * i: 88 + 80 * i]
        name = e[:64].split(b'\0')[0]; t, cs, ds, off = struct.unpack('<IIII', e[64:80])
        out.append([name, t, cs, ds, d[off:off + cs]])
    return out

total = 0
for arc in sorted(os.path.basename(f) for f in glob.glob(R + 'em*.arc')):
    orig = tabla(open(R + arc, 'rb').read())
    cur_d = open(G + arc, 'rb').read(); cur = tabla(cur_d)
    assert len(orig) == len(cur), arc
    cambios = 0
    for i, (o, c) in enumerate(zip(orig, cur)):
        if o[1] == TEX and o[0].startswith(b'effect'):
            cur[i] = [c[0], o[1], o[2], o[3], o[4]]; cambios += 1
    if not cambios: continue
    n = len(cur)
    first = min(struct.unpack('<IIII', cur_d[8 + 80 * i + 64: 8 + 80 * i + 80])[3] for i in range(n))
    out = bytearray(cur_d[:first]); pos = first
    for i, e in enumerate(cur):
        name, t, cs, ds, raw = e
        struct.pack_into('<64sIIII', out, 8 + 80 * i, name.ljust(64, b'\0'), t, cs, ds, pos)
        out += raw; pos += len(raw)
    tmp = G + '.tmp_' + arc; open(tmp, 'wb').write(out); os.replace(tmp, G + arc)
    total += cambios
    print(arc, 'efectos restaurados:', cambios, flush=True)
print('total efectos restaurados', total)

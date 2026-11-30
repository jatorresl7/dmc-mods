# Mete el modelo de ropa de Nero (ropa_out/pl020.mod) en uPlayerNero.arc del juego, sin tocar el resto de entradas.
import os, struct, zlib
G = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/player/')
D = os.path.dirname(os.path.abspath(__file__))
NUEVO = open('/tmp/claude-1000/-home-jaime/ae36959e-e46a-4714-8645-78b25feaf52e/scratchpad/ropa_out/pl020.mod', 'rb').read()
arc = G + 'uPlayerNero.arc'
d = open(os.path.join(D, 'respaldo_pre_ropa', 'uPlayerNero.arc'), 'rb').read()
n = struct.unpack('<H', d[6:8])[0]
ents = [list(struct.unpack('<64sIIII', d[8 + 80 * i: 88 + 80 * i])) for i in range(n)]
first = min(e[4] for e in ents); out = bytearray(d[:first]); pos = first; hits = 0
for i, (name, t, cs, ds, off) in enumerate(ents):
    raw = d[off:off + cs]; p = name.split(b'\0')[0].decode('latin1')
    if t == 0x58A15856 and p == 'model\\game\\pl020\\pl020':
        raw = zlib.compress(NUEVO, 9); cs = len(raw); ds = (ds & 0xE0000000) | len(NUEVO); hits += 1
    struct.pack_into('<64sIIII', out, 8 + 80 * i, name, t, cs, ds, pos); out += raw; pos += len(raw)
assert hits == 1, hits
tmp = G + '.tmp_uPlayerNero.arc'; open(tmp, 'wb').write(out); os.replace(tmp, arc)
print('uPlayerNero.arc actualizado; entradas', n, 'modelo cambiado', hits)

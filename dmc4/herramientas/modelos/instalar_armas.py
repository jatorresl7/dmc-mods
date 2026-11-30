# Mete en los .arc de jugadores todos los modelos .mod de armas_out (desde los respaldos originales)
import os, sys, struct, zlib, json
D = os.path.dirname(os.path.abspath(__file__)); G = os.path.expanduser('~/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom/player/')
inf = [r for r in json.load(open(os.path.join(D, 'armas_out/informe.json'))) if r['estado'] == 'ok']
por_arc = {}
for r in inf: por_arc.setdefault(r['arc'], {})[r['modelo']] = open(os.path.join(D, 'armas_out', r['modelo'].replace('\\', '__') + '.mod'), 'rb').read()
for arc, nuevos in por_arc.items():
    d = open(os.path.join(D, 'respaldo_arc', arc), 'rb').read(); n = struct.unpack('<H', d[6:8])[0]
    ents = [list(struct.unpack('<64sIIII', d[8 + 80 * i: 88 + 80 * i])) for i in range(n)]
    first = min(e[4] for e in ents); out = bytearray(d[:first]); pos = first; hits = 0
    for i, (name, t, cs, ds, off) in enumerate(ents):
        raw = d[off:off + cs]; p = name.split(b'\0')[0].decode('latin1')
        if t == 0x58A15856 and p in nuevos:
            raw = zlib.compress(nuevos[p], 9); cs = len(raw); ds = (ds & 0xE0000000) | len(nuevos[p]); hits += 1
        struct.pack_into('<64sIIII', out, 8 + 80 * i, name, t, cs, ds, pos); out += raw; pos += len(raw)
    tmp = G + '.tmp_' + arc; open(tmp, 'wb').write(out); os.replace(tmp, G + arc)
    print(arc, 'modelos cambiados:', hits)

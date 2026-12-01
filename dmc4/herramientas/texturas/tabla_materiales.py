# tabla.py <fotograma.txt>: por shader (ordenado por dibujos), las texturas de cada ranura con su nombre del .arc.
import sys, collections
idx = collections.defaultdict(set)
for l in open('/home/jaime/.claude/jobs/024059f2/tmp/indice/indice_todo.txt'):
    p = l.split()
    if len(p) >= 4: idx[(p[0], p[2], p[3])].add(p[1].split('\\')[-1])
rows = [l.split() for l in open(sys.argv[1]).read().splitlines()[1:]]
tot = collections.Counter(); by = collections.defaultdict(list)
for r in rows:
    by[r[0]].append(r)
    if r[2] == '0': tot[r[0]] += int(r[5])
for ps, d in sorted(tot.items(), key=lambda x: -x[1])[:int(sys.argv[2]) if len(sys.argv) > 2 else 40]:
    slots = collections.defaultdict(list)
    for r in by[ps]:
        n = idx.get((r[1], r[3], r[4]))
        nm = '/'.join(sorted(n)) if n else ('búfer%sx%s' % (r[3], r[4]) if r[1].startswith('8000') else '?' + r[1][:8])
        slots[int(r[2])].append('%s[%s]' % (nm, r[5]))
    print('%s %4d  ' % (ps[:8], d) + '  '.join('t%d:%s' % (s, ','.join(v[:4])) for s, v in sorted(slots.items())))

# lote_todo.py <rom> <salida>: genera los materiales de todos los .arc del juego (salta los ya hechos y los efectos).
import os, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generar_ra as g
rom, out = sys.argv[1], sys.argv[2]
arcs = sorted(os.path.join(dp, f) for dp, _, fs in os.walk(rom, followlinks=True) for f in fs if f.lower().endswith('.arc'))
t0 = time.time(); hechos = ya = err = 0
for k, a in enumerate(arcs):
    try:
        texs = g.leer_arc(a)
    except Exception as e:
        print('ERROR leyendo', a, e, flush=True); err += 1; continue
    nombres = [n for n in sorted(texs) if n.rsplit('_', 1)[-1] in ('BM', 'NUKI') and not any(x in n for x in g.EXCLUIR) and not g.EFECTO.match(n)]
    for n in nombres:
        try:
            r = g.generar(texs, n, out)
            if r == 'ya': ya += 1
            else: hechos += 1
        except Exception as e:
            err += 1; print('ERROR', a, n, e, flush=True)
    print('[%d/%d] %s  nuevos=%d ya=%d errores=%d  %.0fs' % (k + 1, len(arcs), os.path.relpath(a, rom), hechos, ya, err, time.time() - t0), flush=True)
print('FIN nuevos=%d ya=%d errores=%d' % (hechos, ya, err))

# Empaqueta ya algunas cinemáticas concretas (después de que demo.py haya terminado de escalar),
# sin esperar a las 214. Usa exactamente la misma función que demo.py.
# Uso: demo_prioridad.py m11_300c m11_200b ...   (nombres sin .arc; acepta prefijos: m11_ empaqueta toda la misión 11)
import glob, os, sys
from multiprocessing import Pool
sys.argv, args = sys.argv[:1], sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo

if __name__ == '__main__':
    arcs = sorted({a for p in args for a in glob.glob(demo.DEMO + p + '*.arc')})
    faltan = [a for a in arcs for _, k, _ in demo.candidatas(a) if not os.path.exists(demo.BASE + 'ia/' + k + '.png')]
    if faltan:
        sys.exit(f'aún faltan texturas por escalar en {len(set(faltan))} archivos; espera a que demo.py termine de escalar')
    with Pool(min(6, len(arcs) or 1)) as pool:
        res = pool.map(demo.empaquetar, arcs, chunksize=1)
    print('empaquetados', sum(1 for r in res if r > 0), 'de', len(arcs))

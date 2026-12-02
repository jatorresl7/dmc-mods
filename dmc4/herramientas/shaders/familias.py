import glob, os, re, hashlib, collections
A='/home/jaime/captures/dmc4/dual/shaders'; B='/home/jaime/captures/dmc4/shaders/volcado_asm'
asm={}
for d in (A,B):
    for f in glob.glob(d+'/*.asm'):
        h=os.path.basename(f)[:16]
        if h not in asm: asm[h]=open(f,errors='ignore').read()
def firma(t, con_dcl):
    ls=[l for l in t.splitlines() if l.strip() and not l.startswith('//')]
    if not con_dcl: ls=[l for l in ls if not l.startswith('dcl_')]
    return hashlib.md5('\n'.join(ls).encode()).hexdigest()
ref={'2245a36a6d7a9c67':('roca_fondo_2245a36a.hlsl',''),'d1be460138b1e159':('roca_rugosidad_ao.hlsl',''),
 'ec5cef4536f5b7a1':('roca_rugosidad_ao.hlsl','#define NERO'),'548a245b72b83095':('roca_rugosidad_ao.hlsl','#define LIGHTMAP'),
 '75e3de826c793245':('roca_camino_75e3de82.hlsl',''),'51a84e597fe0d1a0':('suelo_hojas.hlsl','#define VARIANTE 1'),
 'ba7b89055fbb37ef':('suelo_hojas.hlsl','#define VARIANTE 2'),'72210656ac54cf20':('suelo_hojas.hlsl','#define VARIANTE 3'),
 'a5d4c563949e02a5':('hojas_a5d4c563.hlsl',''),'3798639326289812':('copas_37986393.hlsl',''),
 'b7f506a7ccd818e4':('roca_luzdin_b7f506a7.hlsl',''),'a7ad756f25ff14c0':('roca_luzdin_b7f506a7.hlsl','#define SIN_NM'),
 'a9afb85c2b4d3099':('roca_luzdin_b7f506a7.hlsl','#define CAPA')}
# referencias: si d1be y ec5c tienen el mismo código, gana la primera (roca) salvo que el nombre indique personaje: se trata aparte
fuerte={}; flojo={}
for h,(f,d) in ref.items():
    fuerte.setdefault(firma(asm[h],True),(h,f,d)); flojo.setdefault(firma(asm[h],False),(h,f,d))
inst=open('/PROJECTS/DMC/dmc-mods/dmc4/herramientas/shaders/instalar_vivo.sh').read()
ya={l.split(':')[0] for l in inst.splitlines() if re.match(r'^[0-9a-f]{16}:',l)}
nuevos=[]; casi=[]; resto=collections.defaultdict(list)
for h,t in asm.items():
    if h in ya: continue
    s1=firma(t,True); s2=firma(t,False)
    if s1 in fuerte: nuevos.append((h,)+fuerte[s1][1:]+(fuerte[s1][0],)); continue
    if s2 in flojo: casi.append((h,flojo[s2][0])); continue
    tex=re.findall(r'^// (t\w+)\s+texture',t,re.M)
    material='tAlbedoMap' in tex and ('fSHCoef' in t or 'tLightMaskMap' in tex or 'fLightMapScale' in t)
    resto['material' if material else 'otro'].append(h)
print('ya instalados:', len(ya)); print('idénticos a una familia hecha (se añaden):', len(nuevos)); print('mismo cálculo, otra declaración (revisar):', len(casi))
fam=collections.defaultdict(list)
for h in resto['material']: fam[firma(asm[h],False)].append(h)
print('materiales sin familia hecha:', len(resto['material']), 'en', len(fam), 'familias'); print('no materiales (sombra/post/UI/efecto):', len(resto['otro']))
open('/tmp/dmc4_familias_nuevos.txt','w').write('\n'.join('%s:%s:%s'%(h,f,d) for h,f,d,_ in nuevos))
open('/tmp/dmc4_familias_casi.txt','w').write('\n'.join('%s %s'%x for x in casi))
with open('/tmp/dmc4_familias_familias_nuevas.txt','w') as o:
    for k,v in sorted(fam.items(), key=lambda kv:-len(kv[1])):
        t=asm[v[0]]; tex=' '.join(re.findall(r'^// (t\w+)\s+texture',t,re.M)); n=len([l for l in t.splitlines() if l.strip() and not l.startswith('//') and not l.startswith('dcl_')])
        o.write('%d %s instr=%d %s | %s\n'%(len(v),v[0],n,tex,' '.join(v[1:])))
for x in nuevos: print('  +', x[0], '->', x[1], x[2], '(como', x[3][:8]+')')

# traductor.py: ensamblador ps_4_0 de DMC4 (salida de disasm.exe) -> HLSL equivalente, con inyección opcional de
# AO del material propio (t8) y relieve (sol sacado de los SH) antes de la niebla.
#   traductor.py <entrada.asm> <salida.hlsl>
# El HLSL generado compila con MODO 0 = copia literal de Capcom y con #define MEJORA = versión nueva.
# Traducción literal registro a registro (r0..rN como float4, comparaciones como máscaras de bits igual que en la
# GPU), así el resultado es el mismo que el original. La inyección se apoya en patrones fijos del motor (MT Framework):
#   - color: sample del tAlbedoMap (coordenadas y valor)
#   - normal: la que entra en "dp4 _, cbAMB[2], rN" (evaluación de los armónicos esféricos)
#   - sombra: "mul _, _, cb0[15].w" (fShadowColor.w)
#   - niebla: "min _, _, cbFOG[2].w" seguido de "max _, _, l(0)"
#   - salida: "mul o0.xyz, rC, cbHDR[0].x"
import re, sys

COMP = 'xyzw'

def partir_operandos(s):
    out, prof, cur = [], 0, ''
    for ch in s:
        if ch == '(':
            prof += 1
        elif ch == ')':
            prof -= 1
        if ch == ',' and prof == 0:
            out.append(cur.strip()); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out

def literal(v, entero):
    v = v.strip()
    if v.lower().startswith('0x'):
        return 'asfloat(%su)' % v
    if entero and re.fullmatch(r'-?\d+', v):
        return 'asfloat(%du)' % (int(v) & 0xFFFFFFFF)
    if re.fullmatch(r'-?\d+', v):
        return v + '.0'
    return v

class Traductor:
    def __init__(self, texto):
        self.t = texto
        self.lineas = [l.rstrip() for l in texto.splitlines()]
        self.entradas = {}    # registro -> (semántica, sysvalue)
        self.cbs = {}         # índice -> tamaño
        self.texturas = {}    # índice -> '2d' | 'cube'
        self.samplers = []
        self.temps = 0
        self.nombres_cb = {}  # nombre (CBFog...) -> índice
        self.nombres_t = {}   # nombre (tAlbedoMap...) -> índice
        self.nombres_s = {}
        self.leer_reflexion()

    def leer_reflexion(self):
        t = self.t
        for m in re.finditer(r'^// (\w+)\s+cbuffer\s+NA\s+NA\s+cb(\d+)', t, re.M):
            self.nombres_cb[m.group(1)] = int(m.group(2))
        for m in re.finditer(r'^// (\w+)\s+texture\s+\w+\s+\w+\s+t(\d+)', t, re.M):
            self.nombres_t[m.group(1)] = int(m.group(2))
        for m in re.finditer(r'^// (\w+)\s+sampler\s+NA\s+NA\s+s(\d+)', t, re.M):
            self.nombres_s[m.group(1)] = int(m.group(2))
        en = False
        for l in self.lineas:
            if l.startswith('// Input signature'):
                en = True; continue
            if en and l.startswith('// Output signature'):
                break
            if en:
                m = re.match(r'^// (\w+)\s+(\d+)\s+(x?y?z?w?)\s+(\d+)\s+(\w+)\s+(\w+)', l)
                if m:
                    nombre, idx, _, reg, sysv, _ = m.groups()
                    self.entradas[int(reg)] = ('%s%s' % (nombre, idx if nombre not in ('SV_Position', 'SV_IsFrontFace') else ''), sysv)

    # ---------- operandos ----------
    def operando(self, op, comps, entero=False):
        """Expresión HLSL de 'op' con los componentes 'comps' (lista de letras de destino)."""
        op = op.strip()
        neg = False
        if op.startswith('-'):
            neg = True; op = op[1:].strip()
        absv = False
        if op.startswith('|') and op.endswith('|'):
            absv = True; op = op[1:-1]
        k = len(comps)
        if op.startswith('l('):
            vals = [literal(v, entero) for v in partir_operandos(op[2:-1])]
            if len(vals) == 1:
                sel = [vals[0]] * k
            else:
                sel = [vals[COMP.index(c)] for c in comps]
            e = sel[0] if k == 1 else 'float%d(%s)' % (k, ', '.join(sel))
        else:
            m = re.match(r'^(\w+(?:\[\d+\])?)(?:\.([xyzw]+))?$', op)
            if not m:
                raise ValueError('operando raro: ' + op)
            base, swz = m.group(1), m.group(2) or 'xyzw'
            mc = re.match(r'^cb(\d+)\[(\d+)\]$', base)
            if mc:
                base = 'c%s[%s]' % (mc.group(1), mc.group(2))
            if len(swz) == 1:
                sel = swz * k
            else:
                sel = ''.join(swz[COMP.index(c)] for c in comps)
            e = '%s.%s' % (base, sel)
        if absv:
            e = 'abs(%s)' % e
        if neg:
            e = '-(%s)' % e
        return e

    def destino(self, op):
        m = re.match(r'^(\w+)\.([xyzw]+)$', op.strip())
        return m.group(1), list(m.group(2))

    # ---------- instrucciones ----------
    def traducir_instr(self, l):
        partes = l.strip().split(None, 1)
        opc = partes[0]; args = partir_operandos(partes[1]) if len(partes) > 1 else []
        sat = opc.endswith('_sat')
        if sat:
            opc = opc[:-4]
        def asignar(dst, expr):
            reg, comps = self.destino(dst)
            if sat:
                expr = 'saturate(%s)' % expr
            return '%s.%s = %s;' % (reg, ''.join(comps), expr)
        if opc == 'ret':
            return 'return o0;'
        if opc == 'else':
            return '} else {'
        if opc == 'endif':
            return '}'
        if opc in ('if_nz', 'if_z'):
            c = self.operando(args[0], ['x'])
            return 'if (asuint(%s) %s 0) {' % (c, '!=' if opc == 'if_nz' else '==')
        if opc in ('discard_nz', 'discard_z'):
            c = self.operando(args[0], ['x'])
            return 'if (asuint(%s) %s 0) discard;' % (c, '!=' if opc == 'discard_nz' else '==')
        reg, comps = self.destino(args[0])
        k = len(comps)
        S = lambda i, ent=False: self.operando(args[i], comps, ent)
        if opc == 'mov':
            return asignar(args[0], S(1))
        if opc in ('add', 'mul', 'div'):
            return asignar(args[0], '(%s) %s (%s)' % (S(1), {'add': '+', 'mul': '*', 'div': '/'}[opc], S(2)))
        if opc == 'mad':
            return asignar(args[0], '(%s) * (%s) + (%s)' % (S(1), S(2), S(3)))
        if opc in ('min', 'max'):
            return asignar(args[0], '%s(%s, %s)' % (opc, S(1), S(2)))
        if opc in ('dp2', 'dp3', 'dp4'):
            n = int(opc[2])
            a = self.operando(args[1], list(COMP[:n])); b = self.operando(args[2], list(COMP[:n]))
            e = 'dot(%s, %s)' % (a, b)
            if sat:
                e = 'saturate(%s)' % e
            return '%s.%s = %s;' % (reg, ''.join(comps), e if k == 1 else 'float%d(%s)' % (k, ', '.join([e] * k)))
        fun = {'rsq': 'rsqrt', 'sqrt': 'sqrt', 'log': 'log2', 'exp': 'exp2', 'frc': 'frac', 'deriv_rtx': 'ddx', 'deriv_rty': 'ddy',
               'round_ni': 'floor', 'round_pi': 'ceil', 'round_z': 'trunc', 'round_ne': 'round'}
        if opc in fun:
            return asignar(args[0], '%s(%s)' % (fun[opc], S(1)))
        if opc == 'movc':
            return asignar(args[0], '(asuint(%s) != 0) ? (%s) : (%s)' % (S(1), S(2), S(3)))
        if opc in ('lt', 'ge', 'eq', 'ne'):
            o = {'lt': '<', 'ge': '>=', 'eq': '==', 'ne': '!='}[opc]
            return asignar(args[0], 'mascara((%s) %s (%s))' % (S(1), o, S(2)))
        if opc in ('ine', 'ieq', 'ilt', 'ige', 'ult', 'uge'):
            o = {'ine': '!=', 'ieq': '==', 'ilt': '<', 'ige': '>=', 'ult': '<', 'uge': '>='}[opc]
            cast = 'asint' if opc[0] == 'i' else 'asuint'
            return asignar(args[0], 'mascara(%s(%s) %s %s(%s))' % (cast, S(1, True), o, cast, S(2, True)))
        if opc in ('and', 'or', 'xor'):
            o = {'and': '&', 'or': '|', 'xor': '^'}[opc]
            return asignar(args[0], 'asfloat(asuint(%s) %s asuint(%s))' % (S(1, True), o, S(2, True)))
        if opc.startswith('sample'):
            m = re.match(r'^sample(_l|_b)?(?:_aoffimmi\((-?\d+),(-?\d+),(-?\d+)\))?$', opc)
            if not m:
                raise ValueError('sample raro: ' + opc)
            modo, ou, ov = m.group(1), m.group(2), m.group(3)
            mt = re.match(r'^t(\d+)\.([xyzw]{4})$', args[2].strip())
            ti, tswz = int(mt.group(1)), mt.group(2)
            si = int(args[3].strip()[1:])
            dims = 3 if self.texturas.get(ti) == 'cube' else 2
            coord = self.operando(args[1], list(COMP[:dims]))
            off = ', int2(%s, %s)' % (ou, ov) if ou is not None else ''
            if modo == '_l':
                call = 't%d.SampleLevel(s%d, %s, %s%s)' % (ti, si, coord, self.operando(args[4], ['x']), off)
            elif modo == '_b':
                call = 't%d.SampleBias(s%d, %s, %s%s)' % (ti, si, coord, self.operando(args[4], ['x']), off)
            else:
                call = 't%d.Sample(s%d, %s%s)' % (ti, si, coord, off)
            sel = ''.join(tswz[COMP.index(c)] for c in comps)
            return asignar(args[0], '(%s).%s' % (call, sel))
        raise ValueError('instrucción no soportada: ' + l)

    # ---------- generación ----------
    def generar(self):
        cuerpo = []
        for l in self.lineas:
            s = l.strip()
            if not s or s.startswith('//') or s.startswith('ps_'):
                continue
            if s.startswith('dcl_'):
                self.declaracion(s); continue
            cuerpo.append(s)
        amb = self.nombres_cb.get('CBAmbient'); fog = self.nombres_cb.get('CBFog'); hdr = self.nombres_cb.get('CBHDRFactor')
        talb = self.nombres_t.get('tAlbedoMap')
        out = []; ganchos = {'uv': None, 'alb': None, 'N': False, 's': False, 'f': None, 'final': None}
        for idx, s in enumerate(cuerpo):
            partes = s.split(None, 1); opc = partes[0]; args = partir_operandos(partes[1]) if len(partes) > 1 else []
            antes, despues = [], []
            if opc.startswith('sample') and talb is not None and len(args) > 3 and re.match(r'^t%d\.' % talb, args[2].strip()) and ganchos['uv'] is None:
                antes.append('_uv = %s;' % self.operando(args[1], ['x', 'y']))
                reg, comps = self.destino(args[0])
                if set('xyz') <= set(comps):
                    despues.append('_alb = %s.xyz;' % reg)
                ganchos['uv'] = True; ganchos['alb'] = True
            if amb is not None and opc == 'dp4' and re.match(r'^cb%d\[2\]\.xyzw$' % amb, args[1].strip()) and not ganchos['N']:
                antes.append('_N = %s.xyz; _hayN = true;' % args[2].strip().split('.')[0])
                ganchos['N'] = True
            if opc.startswith('mul') and len(args) == 3 and args[2].strip() == 'cb0[15].w' and not ganchos['s']:
                reg, comps = self.destino(args[0]); despues.append('_s = %s.%s;' % (reg, comps[0])); ganchos['s'] = True
            if fog is not None and opc == 'max' and idx > 0 and re.match(r'^min ', cuerpo[idx - 1]) and ('cb%d[2].w' % fog) in cuerpo[idx - 1] and args[2].strip() == 'l(0.000000)':
                reg, comps = self.destino(args[0]); despues.append('_f = %s.%s;' % (reg, comps[0])); ganchos['f'] = True
            if hdr is not None and opc == 'mul' and args[0].strip().startswith('o0.xyz') and ('cb%d[0]' % hdr) in args[2]:
                antes.append('#ifdef MEJORA\n\t%s.xyz = mejora(%s.xyz);\n#endif' % (args[1].strip().split('.')[0], args[1].strip().split('.')[0]))
                ganchos['final'] = True
            out += antes + [self.traducir_instr(s)] + despues
        return self.cabecera(amb, fog, talb), out, ganchos

    def declaracion(self, s):
        m = re.match(r'^dcl_constantbuffer cb(\d+)\[(\d+)\]', s, re.I)
        if m: self.cbs[int(m.group(1))] = int(m.group(2)); return
        m = re.match(r'^dcl_resource_texture(2d|cube) \(.*\) t(\d+)', s)
        if m: self.texturas[int(m.group(2))] = m.group(1); return
        m = re.match(r'^dcl_sampler s(\d+)', s)
        if m: self.samplers.append(int(m.group(1))); return
        m = re.match(r'^dcl_temps (\d+)', s)
        if m: self.temps = int(m.group(1)); return

    def cabecera(self, amb, fog, talb):
        h = []
        for i, n in sorted(self.cbs.items()):
            h.append('cbuffer CB%d : register(b%d) { float4 c%d[%d]; }' % (i, i, i, n))
        for i, ty in sorted(self.texturas.items()):
            h.append('%s t%d : register(t%d);' % ('TextureCube' if ty == 'cube' else 'Texture2D', i, i))
        for i in sorted(self.samplers):
            h.append('SamplerState s%d : register(s%d);' % (i, i))
        h.append('Texture2D tMaterial : register(t8);   // material propio (R rugosidad, G AO, B altura, A hay datos)')
        h.append('struct PSIn {')
        front = None
        for r in sorted(self.entradas):
            sem, sysv = self.entradas[r]
            if sysv == 'FFACE':
                h.append('\tbool front : SV_IsFrontFace;'); front = r
            elif sysv == 'POS':
                h.append('\tfloat4 v%d : SV_Position;' % r)
            else:
                h.append('\tfloat4 v%d : %s;' % (r, sem))
        h.append('};')
        h.append('float mascara(bool b) { return asfloat(b ? 0xFFFFFFFFu : 0u); }')
        for k in (2, 3, 4):
            h.append('float%d mascara(bool%d b) { return asfloat(b ? (uint%d)0xFFFFFFFFu : (uint%d)0u); }' % (k, k, k, k))
        self.front = front
        return h

def mejora_hlsl(t, amb, fog, talb, salb):
    """Función que se inyecta antes de la salida. Usa los ganchos capturados (_uv, _alb, _N, _n, _s, _f)."""
    sh = ''
    if amb is not None:
        sh = '''float3 shL(float3 N) {
	float4 n4 = float4(N, 1); float4 q = N.yzzx * N.xyzz;
	return float3(dot(c{a}[2], n4), dot(c{a}[3], n4), dot(c{a}[4], n4)) + float3(dot(c{a}[5], q), dot(c{a}[6], q), dot(c{a}[7], q))
	     + c{a}[8].xyz * (N.x * N.x - N.y * N.y) + c{a}[0].xyz;
}'''.replace('{a}', str(amb))
    fogc = 'c%d[2].xyz' % fog if fog is not None else 'float3(0, 0, 0)'
    relieve = ''
    if amb is not None:
        relieve = '''	if (_hayN) {
		float3x3 E1 = float3x3(c{a}[2].xyz, c{a}[3].xyz, c{a}[4].xyz);
		float3 sd = mul(float3(0.2126, 0.7152, 0.0722), E1); sd /= max(length(sd), 1e-6);
		float3 Is = max(2 * mul(E1, sd), 0);
		float3 L = shL(_N), Lg = shL(_n);
		float nd = dot(_N, sd), ng = dot(_n, sd);
		float3 dE = FUERZA_RELIEVE * Is * ((saturate(nd) - 0.5 * nd) - (saturate(ng) - 0.5 * ng));
		float margen = 1 - saturate(lum(_alb * L) * 1.4);
		float3 E = max(L + max(dE, 0) * margen + min(dE, 0) * OSCURECER, 0);
		float kSol = lum(E) / max(lum(L), 1e-4);
		float rel = clamp(pow(max(lum(L), 1e-4) / max(lum(Lg), 1e-4), 2), 0.85, 1.2);
		k *= lerp(kSol, rel, saturate(_s));
	}
'''.replace('{a}', str(amb))
    samp = 's%d' % salb if salb is not None else 's0'
    return '''static const float FUERZA_AO = 1.0, AO_CURVA = 2.0, FUERZA_RELIEVE = 1.5, OSCURECER = 0.7, K_MIN = 0.5, K_MAX = 1.3;
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
%s
float3 mejora(float3 c) {
	float k = 1;
	float4 mt = tMaterial.Sample(%s, _uv);
	if (mt.a > 0.5) k *= lerp(1, pow(saturate(mt.g), AO_CURVA), FUERZA_AO);   // AO al cuadrado: juntas y grietas claras
%s	k = clamp(k, K_MIN, K_MAX);
#ifdef DIAG
	return mt.a > 0.5 ? float3(0, mt.g, 0) : float3(1, 0, 0);   // verde = AO del material enlazado; rojo = sin material
#endif
	// antes de la niebla: c = lerp(base, niebla, f) -> se escala solo base
	return c + (k - 1) * (c - _f * %s);
}''' % (sh, samp, relieve, fogc)

def traducir(texto, huella=''):
    T = Traductor(texto)
    cab, cuerpo, g = T.generar()
    amb = T.nombres_cb.get('CBAmbient'); fog = T.nombres_cb.get('CBFog'); talb = T.nombres_t.get('tAlbedoMap')
    salb = T.nombres_s.get('SSAlbedoMap')
    if salb is None and talb is not None:
        salb = talb
    ok_mejora = g['final'] and g['uv']
    L = ['// Generado por traductor.py a partir del ensamblador de %s. MODO 0 = Capcom; #define MEJORA = AO del material' % huella,
         '// y relieve antes de la niebla. Ganchos: ' + ', '.join('%s=%s' % (k, 'sí' if v else 'no') for k, v in g.items())]
    L += cab
    # variables de enganche (globales estáticas para que mejora() las vea)
    L.append('static float2 _uv = 0; static float3 _alb = 0.5; static float3 _N = float3(0, 1, 0); static float3 _n = float3(0, 1, 0);')
    L.append('static bool _hayN = false; static float _s = 0; static float _f = 0;')
    if ok_mejora:
        L.append(mejora_hlsl(T.t, amb, fog, talb, salb))
    L.append('float4 main(PSIn i) : SV_Target {')
    for r in sorted(T.entradas):
        sem, sysv = T.entradas[r]
        if sysv == 'FFACE':
            L.append('\tfloat4 v%d = asfloat(uint4(i.front ? 0xFFFFFFFFu : 0u, 0, 0, 0));' % r)
        else:
            L.append('\tfloat4 v%d = i.v%d;' % (r, r))
    for k in range(T.temps):
        L.append('\tfloat4 r%d = 0;' % k)
    L.append('\tfloat4 o0 = 0;')
    # normal geométrica: la del primer "movc rX.xyz, vFront.xxxx, vN.xyzx, -vN.xyzx"
    if T.front is not None:
        for s in cuerpo:
            m = re.match(r'^\w+\.xyz = \(asuint\(v%d\.xxx\) != 0\) \? \((v\d+)\.xyz\) : \(-\(v\d+\.xyz\)\);' % T.front, s)
            if m:
                L.append('\t_n = normalize(i.front ? %s.xyz : -%s.xyz); _N = _n;' % (m.group(1), m.group(1))); break
    for s in cuerpo:
        for sub in s.split('\n'):
            L.append(('\t' + sub) if not sub.startswith('#') else sub)
    L.append('}')
    return '\n'.join(L) + '\n', g, ok_mejora

if __name__ == '__main__':
    txt = open(sys.argv[1], errors='ignore').read()
    hlsl, g, ok = traducir(txt, sys.argv[1].split('/')[-1][:16])
    open(sys.argv[2], 'w').write(hlsl)
    print('ok' if ok else 'sin mejora', g)

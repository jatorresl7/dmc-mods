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
        vp = self.nombres_cb.get('CBViewProjection'); self.wpos = None; self.uv_op = None; self.uv_samp = None
        self.vp = vp; self.hay_discard = any(s_.startswith('discard') for s_ in cuerpo)
        if vp is not None:
            for s_ in cuerpo:
                if ('cb%d[4].xyz' % vp) in s_:
                    m_ = re.search(r'-?(v\d+)\.xyz', s_)
                    if m_: self.wpos = m_.group(1); break
        out = []; ganchos = {'uv': None, 'alb': None, 'N': False, 's': False, 'f': None, 'final': None}
        for idx, s in enumerate(cuerpo):
            partes = s.split(None, 1); opc = partes[0]; args = partir_operandos(partes[1]) if len(partes) > 1 else []
            antes, despues = [], []
            if opc.startswith('sample') and talb is not None and len(args) > 3 and re.match(r'^t%d\.' % talb, args[2].strip()) and ganchos['uv'] is None:
                antes.append('_uv = %s;' % self.operando(args[1], ['x', 'y']))
                self.uv_op = self.operando(args[1], ['x', 'y']); self.uv_samp = int(args[3].strip()[1:])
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
                antes.append('#ifdef MEJORA\n#ifdef PARTIDA\n\tif (v0.x > 960.0)\n#endif\n\t%s.xyz = mejora(%s.xyz);\n#endif' % (args[1].strip().split('.')[0], args[1].strip().split('.')[0]))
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
    return '''static const float FUERZA_AO = 0.75, AO_CURVA = 0.85, FUERZA_RELIEVE = 1.5, OSCURECER = 0.6, K_MIN = 0.65, K_MAX = 1.3;
static const float FUERZA_ALTURA = 3.5;   // relieve de la altura del material (juntas de ladrillo, bordes)
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
%s
float3 mejora(float3 c) {
	float k = 1;
	float4 mt = tMaterial.Sample(%s, _uv);
	if (mt.a > 0.5) k *= lerp(1, pow(saturate(mt.g), AO_CURVA), FUERZA_AO);   // AO suave: curva < 1 para no hundir de golpe las zonas oscuras
%s#ifdef TIENE_WPOS
	// relieve desde la altura del material propio (juntas, bordes de ladrillo): normal perturbada y sombreado con los SH
	{
		uint mw, mh; tMaterial.GetDimensions(mw, mh); float2 tx = 1.5 / float2(mw, mh);
		float hc = mt.b, hu = tMaterial.Sample(%s, _uv + float2(tx.x, 0)).b, hv = tMaterial.Sample(%s, _uv + float2(0, tx.y)).b;
		float3 dp1 = ddx(_wpos), dp2 = ddy(_wpos); float2 duv1 = ddx(_uv), duv2 = ddy(_uv);
		float3 dp2p = cross(dp2, _n), dp1p = cross(_n, dp1);
		float3 T = dp2p * duv1.x + dp1p * duv2.x, B = dp2p * duv1.y + dp1p * duv2.y;
		float im = rsqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
		float3 Nh = normalize(_N - FUERZA_ALTURA * ((hu - hc) * T + (hv - hc) * B) * im);
		float kh = %s;
		k *= (mt.a > 0.5) ? kh : 1;
	}
#endif
	// nieve (color claro y sin saturación): no se oscurece, el juego ya la ilumina y en las juntas quedaría gris sucia
	{
		float la = lum(_alb), sat = (max(_alb.r, max(_alb.g, _alb.b)) - min(_alb.r, min(_alb.g, _alb.b))) / max(max(_alb.r, max(_alb.g, _alb.b)), 1e-3);
		float nieve = smoothstep(0.35, 0.6, la) * (1 - smoothstep(0.08, 0.25, sat));
		k = (k < 1) ? lerp(k, 1, nieve * 0.85) : k;
	}
	k *= 1 - FUERZA_SOMBRA_P * _somb;   // auto-sombra del parallax (0 si no hay parallax)
	k = clamp(k, K_MIN, K_MAX);
#ifdef DIAG
	return mt.a > 0.5 ? float3(0, mt.g, 0) : float3(1, 0, 0);   // verde = AO del material enlazado; rojo = sin material
#endif
	// antes de la niebla: c = lerp(base, niebla, f) -> se escala solo base
	return c + (k - 1) * (c - _f * %s);
}''' % (sh, samp, relieve, samp, samp,
       'clamp(pow(max(lum(shL(Nh)), 1e-4) / max(lum(shL(_N)), 1e-4), 2), 0.75, 1.3)' if amb is not None else '1', fogc)

def parallax_hlsl(uv_op, samp, vp, amb):
    # Parallax occlusion mapping con auto-sombra (Tatarchuk 2006, "Dynamic parallax occlusion mapping with approximate
    # soft shadows"). Altura = material propio (t8.b). Marco tangente por derivadas (Schüler 2013). Cámara =
    # CBViewProjection[4]. Se reescribe la UV de entrada, así TODAS las lecturas del shader (color, _MM, material) se
    # desplazan juntas. La luz de la auto-sombra es la dirección dominante de los SH (la misma que usa mejora()).
    reg, comps = uv_op.split('.')
    sombra = ''
    if amb is not None:
        sombra = '''
			float3x3 E1 = float3x3(c%(a)d[2].xyz, c%(a)d[3].xyz, c%(a)d[4].xyz);
			float3 sd = mul(float3(0.2126, 0.7152, 0.0722), E1); sd /= max(length(sd), 1e-6);
			float lz = dot(sd, n0);
			if (lz > 0.05) {
				float2 pasoL = float2(dot(T, sd), dot(B, sd)) * esc / max(lz, 0.25) * PROF_PARALLAX * fade;
				float occ = 0;
				[unroll] for (int j = 1; j <= 8; j++) {
					float zz = zf * (1 - j / 8.0);   // el rayo sube hacia la luz desde el punto de corte
					float hh = PROF_P(uvf + pasoL * (zf - zz));
					occ = max(occ, (zz - hh) * (1 - j / 9.0));   // superficie por encima del rayo = tapa la luz (más peso cerca)
				}
				_somb = saturate(occ * 4) * fade * saturate(lz * 4);
			}''' % {'a': amb, 's': samp}
    return '''#if defined(MEJORA) && !defined(SIN_PARALLAX)
	{
		float2 uv0 = %(r)s.%(c)s, du1 = ddx(uv0), du2 = ddy(uv0);
		float3 dp1 = ddx(_wpos), dp2 = ddy(_wpos);
		uint mw, mh; tMaterial.GetDimensions(mw, mh);
		float pix = max(length(du1 * float2(mw, mh)), length(du2 * float2(mw, mh)));   // texels del material por píxel
		float fade = saturate(2 - pix / 2);   // entero de cerca, nada a partir de 4 texels/píxel (lejos solo parpadearía)
		float4 mt0 = tMaterial.SampleGrad(s%(s)d, uv0, du1, du2);
		// profundidad LOCAL: altura menos su media en ~16 texels (mip de 64 px). Sin esto las manchas grandes de tierra
		// oscura se hunden en bloque; así solo sobresale cada hoja o brizna respecto a lo que la rodea.
		float lodBajo = max(log2(max(mw, mh) / 64.0), 0);
#define PROF_P(u) saturate(0.5 - GANANCIA_P * (tMaterial.SampleGrad(s%(s)d, u, du1, du2).b - tMaterial.SampleLevel(s%(s)d, u, lodBajo).b))
		if (mt0.a > 0.5 && fade > 0) {
			float3 n0 = _n;
			float3 dp2p = cross(dp2, n0), dp1p = cross(n0, dp1);
			float3 T = dp2p * du1.x + dp1p * du2.x, B = dp2p * du1.y + dp1p * du2.y;
			float det = dot(n0, cross(dp1, dp2));
			float esc = sign(det) * rsqrt(max(dot(T, T), 1e-12));
			float3 V = normalize(c%(vp)d[4].xyz - _wpos);
			float vz = max(dot(V, n0), 0.2);
			fade *= saturate((vz - 0.25) / 0.25);   // mirada rasante (cámara en tercera persona sobre el suelo): se apaga
			float2 paso = -float2(dot(T, V), dot(B, V)) * esc / vz * PROF_PARALLAX * fade;
			int nPasos = (int)lerp(32.0, 12.0, vz);
			float dz = 1.0 / nPasos, z = 0, hPrev = 1, zPrev = 0;
			float2 uv = uv0;
			float h = PROF_P(uv0);   // profundidad: 0 arriba, 1 lo más hundido
			[loop] for (int k = 0; k < 32 && k < nPasos && z < h; k++) {
				hPrev = h; zPrev = z;
				z += dz; uv = uv0 + paso * z;
				h = PROF_P(uv);
			}
			float a = h - z, b = hPrev - zPrev, t = saturate(b / max(b - a, 1e-5));
			float zf = lerp(zPrev, z, t);
			float2 uvf = uv0 + paso * zf;
			%(r)s.%(c)s = uvf;%(sombra)s
		}
	}
#undef PROF_P
#endif''' % {'r': reg, 'c': comps, 's': samp, 'vp': vp, 'sombra': sombra}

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
    L.append('static bool _hayN = false; static float _s = 0; static float _f = 0; static float3 _wpos = 0; static float _somb = 0;')
    L.append('static const float PROF_PARALLAX = 0.01, FUERZA_SOMBRA_P = 0.3, GANANCIA_P = 1.0;   // v2 suave: la v1 (0.04, ×2.5) daba pinchos   // profundidad en UV; oscurecimiento máx. de la auto-sombra')
    if T.wpos is not None and amb is not None:
        L.append('#define TIENE_WPOS')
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
    if T.wpos is not None:
        L.append('\t_wpos = %s.xyz;' % T.wpos)
    # normal geométrica: la del primer "movc rX.xyz, vFront.xxxx, vN.xyzx, -vN.xyzx"
    if T.front is not None:
        for s in cuerpo:
            m = re.match(r'^\w+\.xyz = \(asuint\(v%d\.xxx\) != 0\) \? \((v\d+)\.xyz\) : \(-\(v\d+\.xyz\)\);' % T.front, s)
            if m:
                L.append('\t_n = normalize(i.front ? %s.xyz : -%s.xyz); _N = _n;' % (m.group(1), m.group(1)))
                if ok_mejora and T.wpos is not None and T.vp is not None and not T.hay_discard and T.uv_op and re.match(r'^v\d+\.\w\w$', T.uv_op):
                    L.append(parallax_hlsl(T.uv_op, T.uv_samp, T.vp, amb))
                break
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

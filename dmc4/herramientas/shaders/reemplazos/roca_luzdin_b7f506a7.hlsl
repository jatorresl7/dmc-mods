// Paredes de roca de la segunda zona de la jungla (st301) — b7f506a7ccd818e4. Igual que la roca con musgo (d1be4601)
// más una luz dinámica puntual (CBDynamicLighting): difusa con atenuación y sombra propia, y brillo Blinn-Phong.
// SIN_NM: suelo de la misma zona (a7ad756f): sin mapa de normales, color en t1, reflejo en t2, especular en t3; el relieve
// sale de la altura del material propio.
// CAPA: suelo con recorte (a9afb85c, hojas secas): como SIN_NM + máscara de transparencia en t2 (2.ª UV); reflejo t3, especular t4.
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom).
// Nueva: sol de los SH con margen (no quema con DLSS 5), relieve en sombra, AO y rugosidad del material propio (t8),
// reflejo del entorno más borroso cuanto más rugoso. La luz dinámica se deja como la de Capcom.
#ifndef MODO
#define MODO 2
#endif
#ifdef CAPA
#define SIN_NM
#endif
static const float FUERZA_RELIEVE = 1.0, FUERZA_SOMBRA = 1.0, FUERZA_AO = 0.7, AO_MIN = 0.45;
static const float OSCURECER = 0.35;   // zona nublada casi toda en sombra: el relieve y el AO se suman y oscurecen de más
static const float RUG_PIEDRA = 0.60, RUG_MUSGO = 0.95, F0 = 0.04;
static const float PROF_PARALLAX = 0.035;   // profundidad máxima en UV (3,5 % del tamaño de la textura)

cbuffer G   : register(b0)  { float4 g[24]; }
cbuffer HDR : register(b1)  { float4 hdr[1]; }
cbuffer SCR : register(b2)  { float4 scr[3]; }
cbuffer ROP : register(b3)  { float4 rop[2]; }
cbuffer VP  : register(b4)  { float4 vp[27]; }
cbuffer MAT : register(b5)  { float4 mat[8]; }
cbuffer LM  : register(b6)  { float4 lm[1]; }
cbuffer AMB : register(b7)  { float4 amb[10]; }
cbuffer DYN : register(b8)  { float4 dyn[96]; }   // CBDynamicLighting: [0].xyz posición, [2].xyz color, [3].xy rango; [0].w/[1].w canal de sombra
cbuffer OCC : register(b9)  { float4 occ[1]; }
cbuffer REF : register(b10) { float4 refl[1]; }
cbuffer FRS : register(b11) { float4 frs[1]; }
cbuffer FOG : register(b12) { float4 fog[4]; }

SamplerState SSPoint : register(s0);       Texture2D tLightMaskMap : register(t0);
#if defined(CAPA)
SamplerState SSAlbedoMap : register(s1);   Texture2D tAlbedoMap : register(t1);
SamplerState SSTransparencyMap : register(s2); Texture2D tTransparencyMap : register(t2);
SamplerState SSEnvMap : register(s3);      TextureCube tGlobalEnvMap : register(t3);
SamplerState SSSpecularMap : register(s4); Texture2D tSpecularMap : register(t4);
#elif defined(SIN_NM)
SamplerState SSAlbedoMap : register(s1);   Texture2D tAlbedoMap : register(t1);
SamplerState SSEnvMap : register(s2);      TextureCube tGlobalEnvMap : register(t2);
SamplerState SSSpecularMap : register(s3); Texture2D tSpecularMap : register(t3);
#else
SamplerState SSNormalMap : register(s1);   Texture2D tNormalMap : register(t1);
SamplerState SSAlbedoMap : register(s2);   Texture2D tAlbedoMap : register(t2);
SamplerState SSEnvMap : register(s3);      TextureCube tGlobalEnvMap : register(t3);
SamplerState SSSpecularMap : register(s4); Texture2D tSpecularMap : register(t4);
#endif
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)

struct PSIn {
	float4 pos : SV_Position;
#if defined(CAPA)
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3; float4 uv2 : TEXCOORD4;
#elif defined(SIN_NM)
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 uv : TEXCOORD2;
#else
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 tan : TEXCOORD2; float4 bin : TEXCOORD3; float4 uv : TEXCOORD4;
#endif
	bool front : SV_IsFrontFace;
};
float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
float3 shL(float3 N)   // SH sin el término de ambiente fijo
{
	float4 n4 = float4(N, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = N.yzzx * N.xyzz;
	return L + float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (N.x * N.x - N.y * N.y);
}

float4 main(PSIn i) : SV_Target
{
	float alfa = rop[1].x;
#if defined(SIN_NM) && MODO != 0 && !defined(SIN_PARALLAX)
	// Parallax occlusion mapping (Tatarchuk 2006): se recorre el rayo de la vista hacia dentro de la superficie usando la
	// altura del material propio (t8.b) hasta cortarla, y todo el shader lee las texturas en ese punto. Marco tangente por
	// derivadas (Schüler 2013): para un desplazamiento dP en el mundo, duv = (dot(T, dP), dot(B, dP)) / det.
	{
		float2 uv0 = i.uv.xy, du1 = ddx(uv0), du2 = ddy(uv0);
		float4 mt0 = tMaterial.SampleGrad(SSAlbedoMap, uv0, du1, du2);
		uint mw, mh; tMaterial.GetDimensions(mw, mh);
		float pix = max(length(du1 * float2(mw, mh)), length(du2 * float2(mw, mh)));   // texels del material por píxel
		float fade = saturate(2 - pix / 2);   // entero de cerca, nada a partir de 4 texels/píxel (lejos: solo parpadearía)
		if (mt0.a > 0.5 && fade > 0) {
			float3 n0 = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
			float3 dp1 = ddx(i.wpos.xyz), dp2 = ddy(i.wpos.xyz);
			float3 dp2p = cross(dp2, n0), dp1p = cross(n0, dp1);
			float3 T = dp2p * du1.x + dp1p * du2.x, B = dp2p * du1.y + dp1p * du2.y;
			float det = dot(n0, cross(dp1, dp2));
			float3 V = nrmz(vp[4].xyz - i.wpos.xyz);   // hacia la cámara (CBViewProjection[4] = posición de la cámara)
			float vz = max(dot(V, n0), 0.2);
			// avance en UV por unidad de profundidad (profundidad medida en "unidades de UV", independiente de la escala del mundo)
			float2 dir = -float2(dot(T, V), dot(B, V)) * (sign(det) * rsqrt(max(dot(T, T), 1e-12))) / vz;
			float2 paso_uv = dir * PROF_PARALLAX * fade;
			int nPasos = (int)lerp(24.0, 8.0, vz);
			float dz = 1.0 / nPasos, z = 0, hPrev = 1, zPrev = 0;
			float2 uv = uv0;
			float h = 1 - tMaterial.SampleGrad(SSAlbedoMap, uv, du1, du2).b;   // profundidad: 0 arriba, 1 lo más hundido
			[loop] for (int k = 0; k < 24 && k < nPasos && z < h; k++) {
				hPrev = h; zPrev = z;
				z += dz; uv = uv0 + paso_uv * z;
				h = 1 - tMaterial.SampleGrad(SSAlbedoMap, uv, du1, du2).b;
			}
			// interpolación lineal entre los dos últimos pasos (el corte está entre ellos)
			float a = h - z, b = hPrev - zPrev, t = saturate(b / max(b - a, 1e-5));
			float zf = lerp(zPrev, z, t);
			i.uv.xy = uv0 + paso_uv * zf;
		}
	}
#endif
#ifdef CAPA
	float4 albA = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float aa = albA.a * i.col.w * tTransparencyMap.Sample(SSTransparencyMap, i.uv2.zw).x * mat[0].w;
	if (rop[0].x >= aa) discard;
	alfa = aa * rop[1].x;
#endif
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
#ifdef SIN_NM
	float3 N = n;
#else
	float3 t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	float3 N = normalize(n * sqrt(max(1 - x * x - y * y, 1e-4)) + t * x + b * (y * g[5].x));
#endif
	float3 Lsh = shL(N);

	// luz dinámica puntual
	float3 Lv = dyn[0].xyz - i.wpos.xyz; float dl = length(Lv); float3 Ld = Lv / dl;
	float NdL = max(dot(N, Ld), 0);
	float att = 1 - saturate((dl - dyn[3].x) * dyn[3].y);
	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float mk = max(mm.y, mm.x);
	att *= 1 - max(mm.x * dyn[0].w, mm.y * dyn[1].w);
	float3 lc = att * dyn[2].xyz;
	float3 L = Lsh + lc * NdL * i.nrm.w + amb[0].xyz;

	float s = mk * g[15].w;
	float envAtt = 1 - amb[1].x * mk;
	float3 sombraCol = g[15].xyz;

	float3 I = normalize(i.wpos.xyz - vp[4].xyz);
	float3 H = normalize(Ld - I);
	float sp = exp(log(max(dot(N, H), 1e-5)) * g[13].w);
	float d = dot(I, N);
	float3 R = I - 2 * d * N;
	float4 e = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y);
	float3 env = e.rgb / e.a * mat[1].xyz * refl[0].x * envAtt;
	float spm = tSpecularMap.Sample(SSSpecularMap, i.uv.xy).x;
	float fr = 1 - d; float f5 = fr * fr; f5 *= f5; f5 *= fr;
	float frc = 1 - saturate(g[12].x * f5 + frs[0].x);
	float3 specCap = (lc * sp * g[13].xyz + env) * spm * i.nrm.w * frc;

	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float3 alb = albS.rgb * g[3].xyz;
	float3 capcom = alb * (lerp(L * mat[0].xyz, sombraCol, s) * occ[0].x) + specCap;

	// ================= nueva =================
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 Is = max(2 * mul(E1, sd), 0);
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
#ifdef SIN_NM
	float3 Nb = n;
	if (matT.a > 0.5) {   // relieve fabricado con la altura del material y un marco tangente por derivadas (Schüler 2013)
		uint mw, mh; tMaterial.GetDimensions(mw, mh); float2 mx = 3.0 / float2(mw, mh);
		float hc = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy, 1.5).b, hu = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy + float2(mx.x, 0), 1.5).b,
		      hv = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy + float2(0, mx.y), 1.5).b;
		float3 dp1 = ddx(i.wpos.xyz), dp2 = ddy(i.wpos.xyz); float2 duv1 = ddx(i.uv.xy), duv2 = ddy(i.uv.xy);
		float3 dp2p = cross(dp2, n), dp1p = cross(n, dp1);
		float3 T = dp2p * duv1.x + dp1p * duv2.x, B = dp2p * duv1.y + dp1p * duv2.y;
		float im = rsqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
		Nb = normalize(n - 1.8 * ((hu - hc) * T + (hv - hc) * B) * im);
	}
	float nd = dot(Nb, sd), ng = dot(n, sd);
	float3 dE = FUERZA_RELIEVE * Is * ((saturate(nd) - 0.5 * nd) - (saturate(ng) - 0.5 * ng));
	Lsh = shL(Nb);
#else
	float nd = dot(N, sd);
	float3 dE = FUERZA_RELIEVE * Is * (saturate(nd) - 0.5 * nd - 0.25);
#endif
	float margen = 1 - saturate(lum(alb * L * mat[0].xyz * occ[0].x) * 1.4);
	float3 E = max(L + max(dE, 0) * margen + min(dE, 0) * OSCURECER, 0);
	float rel = clamp(pow(max(lum(Lsh + amb[0].xyz), 1e-4) / max(lum(shL(n) + amb[0].xyz), 1e-4), 2), 0.85, 1.2);

	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 4).rgb;
	float ao = lerp(1, lerp(AO_MIN, 1, smoothstep(0.35, 0.9, lum(albS.rgb) / max(lum(albB), 1e-3))), FUERZA_AO);
	float verde = saturate((albS.g - max(albS.r, albS.b)) * 6);
	float rug = saturate(lerp(RUG_PIEDRA, RUG_MUSGO, verde) + (1 - ao) * 0.3);
	if (matT.a > 0.5) { ao = lerp(1, matT.g, FUERZA_AO); rug = matT.r; }

	float3 dif = lerp(E * mat[0].xyz * ao, sombraCol * lerp(1, rel, FUERZA_SOMBRA) * ao, s) * occ[0].x;
	float4 eR = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y + rug * 5);
	float3 envR = eR.rgb / eR.a * mat[1].xyz * refl[0].x * envAtt;
	float3 specN = (lc * sp * g[13].xyz + envR) * spm * i.nrm.w * frc * ao;
	float3 nueva = alb * dif + specN;

#if MODO == 0
	float3 c = capcom;
#elif MODO == 1
	float3 c = nueva;
#else
	float3 c = (i.pos.x * scr[1].z < 0.5) ? capcom : nueva;
#endif
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	c = lerp(c, fog[2].xyz, max(min(max(h, dist), fog[2].w), 0));
	return float4(c * hdr[0].x, alfa);
}

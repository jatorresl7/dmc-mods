// Suelo, camino y hojas de DMC4 SE. Base: traducción de escenario.hlsl (ambiente SH + máscara de sombra + color + niebla).
// VARIANTE 1 = suelo 51a84e59 (mismo código que caef0ce4, troncos de palmera) · 2 = hojas ba7b8905 · 3 = camino 72210656
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom).
//
// Ninguno tiene mapa de normales. Lo nuevo:
//  SUELO/CAMINO: relieve fabricado a partir del color (altura = luminancia), con un marco tangente sacado de las
//    derivadas de pantalla (Schüler, "Normal mapping without precomputed tangents", 2013). Con esa normal: sol de los
//    SH (mismo método que la roca), relieve en sombra y AO de cavidad.
//  HOJAS: sol de los SH con más contraste y luz transmitida: con el sol detrás de la hoja, la hoja brilla en verde.
#ifndef VARIANTE
#define VARIANTE 1
#endif
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_BUMP = 3.0;      // relieve fabricado del suelo
static const float BUMP_TEXELES = 3.0, BUMP_DESENFOQUE = 1.5;   // escala del relieve: formas de terreno, no grano
static const float FUERZA_RELIEVE = 1.5;
static const float FUERZA_SOMBRA = 1.0;
static const float FUERZA_AO = 1.0, AO_MIN = 0.6;
static const float FUERZA_TRANS = 0.6;     // hojas: luz que atraviesa la hoja

cbuffer G   : register(b0) { float4 g[24]; }
cbuffer HDR : register(b1) { float4 hdr[1]; }
cbuffer SCR : register(b2) { float4 scr[3]; }
cbuffer ROP : register(b3) { float4 rop[2]; }
cbuffer VP  : register(b4) { float4 vp[27]; }
cbuffer MAT : register(b5) { float4 mat[8]; }
cbuffer LM  : register(b6) { float4 lm[1]; }
cbuffer AMB : register(b7) { float4 amb[10]; }
cbuffer OCC : register(b8) { float4 occ[1]; }
cbuffer FOG : register(b9) { float4 fog[4]; }

SamplerState SSPoint : register(s0);
Texture2D tLightMaskMap : register(t0);
SamplerState SSAlbedoMap : register(s1); Texture2D tAlbedoMap : register(t1);
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)
#if VARIANTE == 3
SamplerState SSTransparencyMap : register(s2); Texture2D tTransparencyMap : register(t2);
#endif

struct PSIn {
	float4 pos : SV_Position;
#if VARIANTE == 1
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 uv : TEXCOORD2;
#elif VARIANTE == 2
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3;
#else
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3; float4 uv2 : TEXCOORD4;
#endif
	bool front : SV_IsFrontFace;
};

float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }
float3 sh(float3 N)
{
	float4 n4 = float4(N, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = N.yzzx * N.xyzz;
	return L + float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (N.x * N.x - N.y * N.y) + amb[0].xyz;
}

float4 main(PSIn i) : SV_Target
{
	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float alpha = rop[1].x;
#if VARIANTE == 2 || VARIANTE == 3
	float a = albS.a * i.col.w;
#if VARIANTE == 3
	a *= tTransparencyMap.Sample(SSTransparencyMap, i.uv2.zw).x;
#endif
	a *= mat[0].w;
	if (rop[0].x >= a) discard;
	alpha = a * rop[1].x;
#endif
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
	float3 L = sh(n);
	float3 sombraCol = g[15].xyz;

	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float s = max(mm.y, mm.x) * g[15].w;

	float3 alb = albS.rgb * g[3].xyz;
	float3 capcom = alb * (lerp(L * mat[0].xyz, sombraCol, s) * occ[0].x);

	// ================= nueva =================
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));   // dirección del sol (banda 1 de los SH)
	float3 Is = max(2 * mul(E1, sd), 0);                          // su intensidad por canal
	float3 V = nrmz(vp[4].xyz - i.wpos.xyz);
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	bool hayMat = matT.a > 0.5;

#if VARIANTE == 2
	// hojas: sol con más contraste y luz transmitida
	float nd = dot(n, sd);
	float3 E = max(L + FUERZA_RELIEVE * Is * (saturate(nd) - 0.5 * nd - 0.25), 0);
	float tras = pow(saturate(dot(-V, sd)), 3) * 0.7 + saturate(-nd) * 0.3;   // mirando al sol a través de la hoja
	float3 trans = Is * tras * FUERZA_TRANS * (1 - s) * float3(0.8, 1.0, 0.45);
	trans *= 1 - saturate(lum(alb * L * mat[0].xyz) * 1.4);   // a contraluz solo aclara donde queda margen (si no, se quema con DLSS 5)
	float3 dif = lerp(E * mat[0].xyz, sombraCol, s) * occ[0].x;
	float3 nueva = alb * (dif * (hayMat ? matT.g : 1) + trans);
#else
	// suelo/camino: normal fabricada con la altura del color
	uint tw, th; tAlbedoMap.GetDimensions(tw, th);
	float2 tx = BUMP_TEXELES / float2(tw, th);
	float h0 = lum(albS.rgb);
	float hc = lum(tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, BUMP_DESENFOQUE).rgb);
	float hu = lum(tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy + float2(tx.x, 0), BUMP_DESENFOQUE).rgb);
	float hv = lum(tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy + float2(0, tx.y), BUMP_DESENFOQUE).rgb);
	if (hayMat) {   // altura del material (preparada fuera del juego, sin el ruido del color)
		uint mw, mh; tMaterial.GetDimensions(mw, mh); float2 mx = BUMP_TEXELES / float2(mw, mh);
		hc = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy, BUMP_DESENFOQUE).b * 0.6;
		hu = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy + float2(mx.x, 0), BUMP_DESENFOQUE).b * 0.6;
		hv = tMaterial.SampleBias(SSAlbedoMap, i.uv.xy + float2(0, mx.y), BUMP_DESENFOQUE).b * 0.6;
	}
	float2 dh = float2(hu - hc, hv - hc);
	float3 dp1 = ddx(i.wpos.xyz), dp2 = ddy(i.wpos.xyz);
	float2 duv1 = ddx(i.uv.xy), duv2 = ddy(i.uv.xy);
	float3 dp2p = cross(dp2, n), dp1p = cross(n, dp1);
	float3 T = dp2p * duv1.x + dp1p * duv2.x, B = dp2p * duv1.y + dp1p * duv2.y;
	float im = rsqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
	float3 N = normalize(n - FUERZA_BUMP * (dh.x * T + dh.y * B) * im);

	float3 LN = sh(N);
	float nd = dot(N, sd), ng = dot(n, sd);
	// solo la diferencia que aporta el relieve: el término del sol con la normal fabricada menos el de la geometría
	// (si no, todo el suelo que mira al sol se aclara)
	float3 dE = FUERZA_RELIEVE * Is * ((saturate(nd) - 0.5 * nd) - (saturate(ng) - 0.5 * ng));
	float margen = 1 - saturate(lum(alb * L * mat[0].xyz * occ[0].x) * 1.4);   // solo aclara donde queda margen (DLSS 5 realza encima)
	float3 E = max(LN + max(dE, 0) * margen + min(dE, 0), 0);
	float rel = clamp(pow(max(lum(LN), 1e-4) / max(lum(L), 1e-4), 2), 0.75, 1.3);
	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 4).rgb;
	float ao = lerp(1, lerp(AO_MIN, 1, smoothstep(0.4, 0.95, h0 / max(lum(albB), 1e-3))), FUERZA_AO);
	if (hayMat) ao = lerp(1, lerp(1, matT.g, 0.7), FUERZA_AO);   // el suelo se ve de cerca: AO del material algo suavizado
	float3 dif = lerp(E * mat[0].xyz, sombraCol * lerp(1, rel, FUERZA_SOMBRA), s) * ao * occ[0].x;
	float3 nueva = alb * dif;
#endif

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
	return float4(c * hdr[0].x, alpha);
}

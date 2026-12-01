// Luz mejorada para los shaders de escenario de DMC4 SE (todos: ambiente SH + máscara de sombra + color + niebla).
// VARIANTE: 1 = hierba caef0ce4 · 2 = hojas/palmeras ba7b8905 · 3 = suelo 72210656 · 4 = escenario con relieve 75e3de82
// Original: sombra = color plano fShadowColor; luz ambiente casi uniforme.

#ifndef VARIANTE
#define VARIANTE 1
#endif
// v3: luz directa extraída de los armónicos del propio juego (Sloan, "Stupid SH Tricks", GDC 2008).
// La parte lineal E1 de los SH es el sol suavizado. Un coseno recortado I·max(N·d,0) proyecta en SH como
// I/4 + (I/2)(N·d) (Ramamoorthi y Hanrahan 2001), así que I = 2·(E1·d) y se sustituye esa parte suave por la recortada:
//   E = L + I·(max(N·d,0) − (N·d)/2 − 1/4)     (misma energía media; sin constantes propias)
// Solo cambia la zona iluminada; la sombra sigue siendo el fShadowColor de Capcom. ORIGINAL = copia exacta.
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
#if VARIANTE == 4
SamplerState SSNormalMap : register(s1); Texture2D tNormalMap : register(t1);
SamplerState SSAlbedoMap : register(s2); Texture2D tAlbedoMap : register(t2);
#else
SamplerState SSAlbedoMap : register(s1); Texture2D tAlbedoMap : register(t1);
#endif
#if VARIANTE == 3
SamplerState SSTransparencyMap : register(s2); Texture2D tTransparencyMap : register(t2);
#endif

struct PSIn {
	float4 pos : SV_Position;
#if VARIANTE == 1
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 uv : TEXCOORD2;
#elif VARIANTE == 2
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3;
#elif VARIANTE == 3
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3; float4 uv2 : TEXCOORD4;
#else
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 tan : TEXCOORD2; float4 bin : TEXCOORD3; float4 uv : TEXCOORD4;
#endif
	bool front : SV_IsFrontFace;
};

float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }

float4 main(PSIn i) : SV_Target
{
	float4 alb = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float alpha = rop[1].x;
#if VARIANTE == 2 || VARIANTE == 3
	float a = alb.a * i.col.w;
#if VARIANTE == 3
	a *= tTransparencyMap.Sample(SSTransparencyMap, i.uv2.zw).x;
#endif
	a *= mat[0].w;
	if (rop[0].x >= a) discard;
	alpha = a * rop[1].x;
#endif
	float3 N = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
#if VARIANTE == 4
	float3 t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	N = normalize(N * sqrt(max(1 - x * x - y * y, 1e-4)) + t * x + b * (y * g[5].x));
#endif
	// armónicos esféricos: L0 (constante) + direccional (bandas 1 y 2)
	float4 n4 = float4(N, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = N.yzzx * N.xyzz;
	L += float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (N.x * N.x - N.y * N.y);
	L += amb[0].xyz;
	float3 L0 = float3(amb[2].w, amb[3].w, amb[4].w) + amb[0].xyz;      // parte constante
	float3 sombraCol = g[15].xyz;

	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float s = max(mm.y, mm.x) * g[15].w;

#ifdef ORIGINAL
	float3 E = L;
#else
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);              // filas R, G, B
	float3 d = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 I = max(2 * mul(E1, d), 0);
	float nd = dot(N, d);
	float3 E = max(L + I * (saturate(nd) - 0.5 * nd - 0.25), 0);
#endif
	float3 lit = E * mat[0].xyz;
	float3 dif = lerp(lit, sombraCol, s) * occ[0].x;

	float3 c = alb.rgb * g[3].xyz * dif;
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	c = lerp(c, fog[2].xyz, max(min(max(h, dist), fog[2].w), 0));
	return float4(c * hdr[0].x, alpha);
}

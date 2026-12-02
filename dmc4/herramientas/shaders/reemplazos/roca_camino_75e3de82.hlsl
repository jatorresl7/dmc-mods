// Rocas cercanas al camino (75e3de826c793245): normal + color + máscara de sombra + ambiente SH + niebla.
// Mismo esquema que roca_rugosidad_ao.hlsl (d1be4601) sin reflejo ni mapa especular.
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom).
// Nueva: sol de los SH (Sloan 2008), relieve dentro de la sombra, AO del material propio (t8) o, si no hay, de cavidad
// por color. Los realces solo aclaran donde queda margen (DLSS 5 realza encima).
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_RELIEVE = 1.0;
static const float FUERZA_SOMBRA = 1.0;
static const float FUERZA_AO = 1.0, AO_MIN = 0.45;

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

SamplerState SSPoint : register(s0); Texture2D tLightMaskMap : register(t0);
SamplerState SSNormalMap : register(s1); Texture2D tNormalMap : register(t1);
SamplerState SSAlbedoMap : register(s2); Texture2D tAlbedoMap : register(t2);
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)

struct PSIn {
	float4 pos : SV_Position;
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 tan : TEXCOORD2; float4 bin : TEXCOORD3; float4 uv : TEXCOORD4;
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
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz), t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	float3 N = normalize(n * sqrt(max(1 - x * x - y * y, 1e-4)) + t * x + b * (y * g[5].x));
	float3 L = sh(N);
	float3 sombraCol = g[15].xyz;

	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float s = max(mm.y, mm.x) * g[15].w;

	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float3 alb = albS.rgb * g[3].xyz;
	float3 capcom = alb * (lerp(L * mat[0].xyz, sombraCol, s) * occ[0].x);

	// ================= nueva =================
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 Is = max(2 * mul(E1, sd), 0);
	float nd = dot(N, sd);
	float3 dE = FUERZA_RELIEVE * Is * (saturate(nd) - 0.5 * nd - 0.25);
	float margen = 1 - saturate(lum(alb * L * mat[0].xyz * occ[0].x) * 1.4);
	float3 E = max(L + max(dE, 0) * margen + min(dE, 0), 0);

	float rel = clamp(pow(max(lum(L), 1e-4) / max(lum(sh(n)), 1e-4), 2), 0.75, 1.3);
	float3 sombraR = sombraCol * lerp(1, rel, FUERZA_SOMBRA);

	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 4).rgb;
	float ao = lerp(1, lerp(AO_MIN, 1, smoothstep(0.35, 0.9, lum(albS.rgb) / max(lum(albB), 1e-3))), FUERZA_AO);
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	if (matT.a > 0.5) ao = lerp(1, matT.g, FUERZA_AO);

	float3 nueva = alb * (lerp(E * mat[0].xyz, sombraR, s) * ao * occ[0].x);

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
	return float4(c * hdr[0].x, rop[1].x);
}

// Copas de árboles (3798639326289812): luz precalculada en el vértice, sin normales ni armónicos.
// Original: color · fAlbedoColor · (luz del vértice · fLightMapScale) · fDiffuseColor · (1 + (oclusión − 1)·0.5) + niebla.
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom).
// Nueva (sin normales no hay sol que sacar; se usa lo que trae el vértice y la textura):
//  - oclusión del vértice completa (Capcom aplica solo la mitad): interior de la copa más hondo
//  - AO de la textura: huecos oscuros entre hojas
//  - hojas que ya reciben mucha luz: un poco más de brillo, cálido (sol que atraviesa la hoja)
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_OCLUSION = 1.0;  // 0.5 = Capcom
static const float FUERZA_AO = 1.0, AO_MIN = 0.5;
static const float FUERZA_SOL = 0.1, UMBRAL_SOL = 0.45;   // DLSS 5 ya realza encima: ser conservador

cbuffer G   : register(b0) { float4 g[24]; }
cbuffer HDR : register(b1) { float4 hdr[1]; }
cbuffer ROP : register(b2) { float4 rop[2]; }
cbuffer VP  : register(b3) { float4 vp[27]; }
cbuffer MAT : register(b4) { float4 mat[8]; }
cbuffer FOG : register(b5) { float4 fog[4]; }
SamplerState SSAlbedoMap : register(s0); Texture2D tAlbedoMap : register(t0);
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)

struct PSIn {
	float4 pos : SV_Position;
	float4 col : TEXCOORD0; float4 t1 : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3;
};
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }

float4 main(PSIn i) : SV_Target
{
	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float a = albS.a * i.col.w * mat[0].w;
	if (rop[0].x >= a) discard;
	float3 alb = albS.rgb * g[3].xyz;
	float3 luz = i.col.xyz * g[22].xyz * mat[0].xyz;

	float3 capcom = alb * luz * ((i.t1.w - 1) * 0.5 + 1);

	float oc = (i.t1.w - 1) * FUERZA_OCLUSION + 1;
	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 3).rgb;
	float ao = lerp(1, lerp(AO_MIN, 1, smoothstep(0.35, 0.9, lum(albS.rgb) / max(lum(albB), 1e-3))), FUERZA_AO);
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	if (matT.a > 0.5) ao = lerp(1, matT.g, FUERZA_AO);
	float sol = saturate((lum(luz) - UMBRAL_SOL) / (1 - UMBRAL_SOL));
	float3 base = alb * luz * oc * ao;
	// el refuerzo se apaga en lo que ya está claro, para no quemar las luces (la luz del vértice ya trae el sol)
	float3 nueva = base * (1 + FUERZA_SOL * sol * (1 - saturate(lum(base))) * float3(1.05, 1.0, 0.8));

#if MODO == 0
	float3 c = capcom;
#elif MODO == 1
	float3 c = nueva;
#else
	float3 c = (i.pos.x * (1.0 / 1920.0) < 0.5) ? capcom : nueva;
#endif
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	c = lerp(c, fog[2].xyz, max(min(max(dist, h), fog[2].w), 0));
	return float4(c * hdr[0].x, a * rop[1].x);
}

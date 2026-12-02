// Paredes y acantilados de fondo (huella 2245a36a6d7a9c67). El original solo tiene ambiente SH: sin sol, sin sombra,
// sin reflejo. MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom). MODO 3: diagnóstico
// (verde = AO del material de t8; rojo = no hay material y se calcula aquí).
// t8 (tMaterial): textura de material que enlaza el addon según la textura de color (R rugosidad, G AO, B altura, A hay datos).
// Lo nuevo (mismo método que roca_rugosidad_ao.hlsl):
//  1) RELIEVE: sol separado de la banda 1 de los SH (Sloan 2008; Ramamoorthi y Hanrahan 2001), energía media igual:
//     I = 2·(E1·d);  E = L + I·(max(N·d,0) − (N·d)/2 − 1/4).
//  2) AO DE CAVIDAD: lum(color) / lum(color borroso), solo en grietas claras.
//  3) RUGOSIDAD: musgo muy mate, piedra algo menos; brillo GGX del sol débil y con tope.
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_RELIEVE = 2.0;   // con niebla (lejos): >1 exagera el sol para atravesar la niebla
static const float FUERZA_RELIEVE_CERCA = 1.0;   // sin niebla (cerca): relieve físico
static const float AO_MIN_CERCA = 0.65, OSCURECER_CERCA = 0.6;   // de cerca el AO y la sombra del relieve, más suaves
static const float FUERZA_AO = 1.0;
static const float AO_MIN = 0.30;
static const float FUERZA_NIEBLA = 0.75;   // 1 = niebla de Capcom; menos deja ver el relieve de la pared
static const float RUG_PIEDRA = 0.60, RUG_MUSGO = 0.95;
static const float F0 = 0.04;
static const float FUERZA_BRILLO = 0.35, TOPE_BRILLO = 0.12;

cbuffer G   : register(b0) { float4 g[24]; }
cbuffer HDR : register(b1) { float4 hdr[1]; }
cbuffer ROP : register(b2) { float4 rop[2]; }
cbuffer VP  : register(b3) { float4 vp[27]; }
cbuffer MAT : register(b4) { float4 mat[8]; }
cbuffer AMB : register(b5) { float4 amb[10]; }
cbuffer OCC : register(b6) { float4 occ[1]; }
cbuffer FOG : register(b7) { float4 fog[4]; }
SamplerState SSNormalMap : register(s0); Texture2D tNormalMap : register(t0);
SamplerState SSAlbedoMap : register(s1); Texture2D tAlbedoMap : register(t1);
Texture2D tMaterial : register(t8);

struct PSIn {
	float4 pos : SV_Position;
	float4 nrm : TEXCOORD0; float4 wpos : TEXCOORD1; float4 tan : TEXCOORD2; float4 bin : TEXCOORD3; float4 uv : TEXCOORD4;
	bool front : SV_IsFrontFace;
};
float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }

float4 main(PSIn i) : SV_Target
{
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz), t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	float3 N = normalize(n * sqrt(max(1 - x * x - y * y, 1e-4)) + t * x + b * (y * g[5].x));

	// SH del juego
	float3 E0 = float3(amb[2].w, amb[3].w, amb[4].w) + amb[0].xyz;
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);        // filas: R, G, B
	float4 q = N.yzzx * N.xyzz;
	float3 E2 = float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (N.x * N.x - N.y * N.y);
	float3 L = E0 + mul(E1, N) + E2;

	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float3 alb = albS.rgb * g[3].xyz;
	float3 capcom = alb * (L * mat[0].xyz * occ[0].x);

	// cuánta niebla tiene este punto: la fuerza crece con ella (de cerca lo fuerte aplasta las sombras a negro)
	float hN = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dN = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	float lejos = saturate(2 * max(min(max(hN, dN), fog[2].w), 0));
	float fRel = lerp(FUERZA_RELIEVE_CERCA, FUERZA_RELIEVE, lejos);
	float fOsc = lerp(OSCURECER_CERCA, 1, lejos);
	float aoMin = lerp(AO_MIN_CERCA, AO_MIN, lejos);

	// 1) relieve
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 Is = max(2 * mul(E1, sd), 0);
	float nd = dot(N, sd);
	// el relieve oscurece libre, pero solo aclara donde queda margen (si no, las caras al sol se queman; DLSS 5 realza encima)
	float3 dE = fRel * Is * (saturate(nd) - 0.5 * nd - 0.25);
	float margen = 1 - saturate(lum(alb * L * mat[0].xyz * occ[0].x) * 1.4);
	float3 E = max(L + max(dE, 0) * margen + min(dE, 0) * fOsc, 0);

	// 2) AO de cavidad
	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 4).rgb;
	float ratio = lum(albS.rgb) / max(lum(albB), 1e-3);
	float ao = lerp(1, lerp(aoMin, 1, smoothstep(0.45, 0.95, ratio)), FUERZA_AO);
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	bool hayMat = matT.a > 0.5;
	if (hayMat) ao = lerp(1, lerp(1, matT.g, lerp(0.6, 1, lejos)), FUERZA_AO);   // AO del material (más suave de cerca)

	// 3) rugosidad y brillo del sol
	float verde = saturate((albS.g - max(albS.r, albS.b)) * 6);
	float rug = hayMat ? matT.r : saturate(lerp(RUG_PIEDRA, RUG_MUSGO, verde) + (1 - ao) * 0.3);
	float3 V = normalize(vp[4].xyz - i.wpos.xyz), H = normalize(sd + V);
	float NL = saturate(nd), NV = max(dot(N, V), 1e-3), NH = saturate(dot(N, H)), VH = saturate(dot(V, H));
	float a = rug * rug, a2 = a * a;
	float dd = NH * NH * (a2 - 1) + 1;
	float D = a2 / (3.14159265 * dd * dd);
	float k = (rug + 1) * (rug + 1) / 8;
	float Gs = (NL / (NL * (1 - k) + k)) * (NV / (NV * (1 - k) + k));
	float F = F0 + (1 - F0) * pow(1 - VH, 5);
	float3 brillo = min(D * Gs * F / (4 * NV + 1e-4) * NL * Is * FUERZA_BRILLO * ao, TOPE_BRILLO);

	float3 nueva = alb * (E * mat[0].xyz * ao * occ[0].x) + brillo;

#if MODO == 0
	float3 c = capcom;
#elif MODO == 3
	float3 c = hayMat ? float3(0, matT.g, 0) : float3(ratio * 0.5, 0, 0);
#elif MODO == 1
	float3 c = nueva;
#else
	float3 c = (i.pos.x * (1.0 / 1920.0) < 0.5) ? capcom : nueva;   // este shader no recibe CBScreen
#endif
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	float fn = max(min(max(h, dist), fog[2].w), 0);
#if MODO == 0
	c = lerp(c, fog[2].xyz, fn);
#elif MODO == 1
	c = lerp(c, fog[2].xyz, FUERZA_NIEBLA * fn);
#else
	c = lerp(c, fog[2].xyz, ((i.pos.x * (1.0 / 1920.0) < 0.5) ? 1 : FUERZA_NIEBLA) * fn);
#endif
	return float4(c * hdr[0].x, rop[1].x);
}

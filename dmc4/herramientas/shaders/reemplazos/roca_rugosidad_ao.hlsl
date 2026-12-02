// Roca con rugosidad y AO (DMC4 SE). Shaders con este mismo código: d1be4601 (roca con musgo, troncos), ec5cef45 (Nero y
// personajes, compilar con #define NERO),
// 03b1a452 (arco de las ruinas). Base: traducción exacta de material_completo.hlsl (verificada contra el .asm).
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom, derecha nueva).
//
// Lo nuevo, todo calculado aquí sin texturas extra (prueba rápida de la fase 3):
//  1) RELIEVE: el juego solo ilumina con armónicos esféricos (luz suave), así que el mapa de normales casi no se ve.
//     Se saca el sol de la banda 1 de los SH y se cambia su parte suave por un coseno recortado con la misma energía
//     media (Sloan 2008; Ramamoorthi y Hanrahan 2001):  E = L + I·(max(N·d,0) − (N·d)/2 − 1/4),  I = 2·(E1·d).
//  2) AO DE CAVIDAD: grietas = zonas más oscuras que su entorno en el color. ratio = lum(mip0) / lum(mip borroso).
//  3) RUGOSIDAD: musgo (verde) muy mate, piedra algo menos, grietas más mates. Da un brillo GGX débil y con tope
//     del sol (solo fuera de sombra) y elige lo borroso del reflejo del entorno.
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_RELIEVE = 1.0;   // 0 = luz de Capcom; 1 = sol completo
static const float FUERZA_AO = 1.0;        // 0 = sin AO
static const float AO_MIN = 0.45;          // lo más oscura que puede quedar una grieta
static const float FUERZA_SOMBRA = 1.0;    // relieve dentro de la sombra (0 = color plano de Capcom)
static const float RUG_PIEDRA = 0.60, RUG_MUSGO = 0.95;
static const float F0 = 0.04;              // reflectancia de frente de un no metal
static const float FUERZA_BRILLO = 0.35, TOPE_BRILLO = 0.12;

// LIGHTMAP: enemigos con mapa de luz (548a245b, em013): tThinMap (t3, 2.ª UV) en lugar del ambiente fijo, sin
// fDiffuseColor ni oclusión propia; reflejo t4, especular t5; tratamiento de personaje (como NERO).
#ifdef LIGHTMAP
#define NERO
#define KD float3(1, 1, 1)
#define OCC_X 1
#else
#define KD mat[0].xyz
#define OCC_X occ[0].x
#endif
cbuffer G   : register(b0)  { float4 g[24]; }
cbuffer HDR : register(b1)  { float4 hdr[1]; }
cbuffer SCR : register(b2)  { float4 scr[3]; }
cbuffer ROP : register(b3)  { float4 rop[2]; }
cbuffer VP  : register(b4)  { float4 vp[27]; }
cbuffer MAT : register(b5)  { float4 mat[8]; }
cbuffer LM  : register(b6)  { float4 lm[1]; }
cbuffer AMB : register(b7)  { float4 amb[10]; }
#ifdef LIGHTMAP
cbuffer REF : register(b8)  { float4 refl[1]; }
cbuffer FRS : register(b9)  { float4 frs[1]; }
cbuffer FOG : register(b10) { float4 fog[4]; }
#else
cbuffer OCC : register(b8)  { float4 occ[1]; }
cbuffer REF : register(b9)  { float4 refl[1]; }
cbuffer FRS : register(b10) { float4 frs[1]; }
cbuffer FOG : register(b11) { float4 fog[4]; }
#endif

SamplerState SSPoint : register(s0);
SamplerState SSNormalMap : register(s1);
SamplerState SSAlbedoMap : register(s2);
#ifdef LIGHTMAP
SamplerState SSThinMap : register(s3); Texture2D tThinMap : register(t3);
SamplerState SSEnvMap : register(s4);
SamplerState SSSpecularMap : register(s5);
#else
SamplerState SSEnvMap : register(s3);
SamplerState SSSpecularMap : register(s4);
#endif
Texture2D tLightMaskMap : register(t0);
Texture2D tNormalMap : register(t1);
Texture2D tAlbedoMap : register(t2);
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)
#ifdef LIGHTMAP
TextureCube tGlobalEnvMap : register(t4);
Texture2D tSpecularMap : register(t5);
#else
TextureCube tGlobalEnvMap : register(t3);
Texture2D tSpecularMap : register(t4);
#endif

struct PSIn {
	float4 pos : SV_Position;
	float4 nrm : TEXCOORD0;   // normal del vértice; w = oclusión del vértice
	float4 wpos : TEXCOORD1;
	float4 tan : TEXCOORD2;
	float4 bin : TEXCOORD3;
	float4 uv : TEXCOORD4;
#ifdef LIGHTMAP
	float4 uv2 : TEXCOORD5;
#endif
	bool front : SV_IsFrontFace;
};

float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }

float4 main(PSIn i) : SV_Target
{
	// --- normal (mapa de dos canales) ---
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
	float3 t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	float3 N = normalize(n * sqrt(max(1 - x * x - y * y, 1e-4)) + t * x + b * (y * g[5].x));

	// --- ambiente SH (orden 2) ---
	float4 n4 = float4(N, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = N.yzzx * N.xyzz;
	L += float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (N.x * N.x - N.y * N.y);
#ifdef LIGHTMAP
	float3 amb0 = tThinMap.Sample(SSThinMap, i.uv2.xy).x * amb[0].w * g[22].xyz;   // luz precalculada (fLightMapScale)
#else
	float3 amb0 = amb[0].xyz;
#endif
	L += amb0;
	float3 sombraCol = g[15].xyz;

	// --- máscara de sombra ---
	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float mk = max(mm.y, mm.x);
	float s = mk * g[15].w;
	float envAtt = 1 - amb[1].x * mk;

	// --- reflejo del entorno (original) ---
	float3 I = normalize(i.wpos.xyz - vp[4].xyz);
	float d = dot(I, N);
	float3 R = I - 2 * d * N;
	float spm = tSpecularMap.Sample(SSSpecularMap, i.uv.xy).x;
	float fr = 1 - d; float f5 = fr * fr; f5 *= f5; f5 *= fr;
	float frc = 1 - saturate(g[12].x * f5 + frs[0].x);
	float4 e = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y);
	float3 env = e.rgb / e.a * mat[1].xyz * refl[0].x * envAtt * spm * i.nrm.w * frc;

	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float3 alb = albS.rgb * g[3].xyz;

	float3 capcom = alb * (lerp(L * KD, sombraCol, s) * OCC_X) + env;

	// ================= nueva =================
	// 1) relieve: sol sacado de los SH
	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 Is = max(2 * mul(E1, sd), 0);
	float nd = dot(N, sd);
	float3 dE = FUERZA_RELIEVE * Is * (saturate(nd) - 0.5 * nd - 0.25);
	float margen = 1 - saturate(lum(alb * L * KD * OCC_X) * 1.4);   // solo aclara donde queda margen (DLSS 5)
	float3 E = max(L + max(dE, 0) * margen + min(dE, 0), 0);

	// 2) AO de cavidad: el color frente a su versión borrosa (4 mips más arriba)
	float3 albB = tAlbedoMap.SampleBias(SSAlbedoMap, i.uv.xy, 4).rgb;
	float ratio = lum(albS.rgb) / max(lum(albB), 1e-3);
	float ao = lerp(1, lerp(AO_MIN, 1, smoothstep(0.35, 0.9, ratio)), FUERZA_AO);   // solo grietas claras; el resto queda en 1
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	bool hayMat = matT.a > 0.5;
	if (hayMat) ao = lerp(1, matT.g, FUERZA_AO);

	// 3) rugosidad: verde = musgo
	float verde = saturate((albS.g - max(albS.r, albS.b)) * 6);
	float rug = hayMat ? matT.r : saturate(lerp(RUG_PIEDRA, RUG_MUSGO, verde) + (1 - ao) * 0.3);

	// luz difusa: el AO oscurece sobre todo el ambiente; la sombra de Capcom se respeta
	// relieve en la sombra: los SH en la normal del mapa frente a los SH en la normal de la geometría, amplificado
	float4 g4 = float4(n, 1);
	float3 Lg = float3(dot(amb[2], g4), dot(amb[3], g4), dot(amb[4], g4));
	float4 qg = n.yzzx * n.xyzz;
	Lg += float3(dot(amb[5], qg), dot(amb[6], qg), dot(amb[7], qg)) + amb[8].xyz * (n.x * n.x - n.y * n.y) + amb0;
	float rel = clamp(pow(max(lum(L), 1e-4) / max(lum(Lg), 1e-4), 3), 0.6, 1.5);
	float3 sombraR = sombraCol * lerp(1, rel, FUERZA_SOMBRA);
	float3 dif = lerp(E * KD * ao, sombraR * ao, s) * OCC_X;

	// brillo GGX del sol, débil y con tope, solo fuera de sombra
	float3 V = -I, H = normalize(sd + V);
	float NL = saturate(nd), NV = max(dot(N, V), 1e-3), NH = saturate(dot(N, H)), VH = saturate(dot(V, H));
	float a = rug * rug, a2 = a * a;
	float dd = NH * NH * (a2 - 1) + 1;
	float D = a2 / (3.14159265 * dd * dd);
	float k = (rug + 1) * (rug + 1) / 8;
	float Gs = (NL / (NL * (1 - k) + k)) * (NV / (NV * (1 - k) + k));
	float F = F0 + (1 - F0) * pow(1 - VH, 5);
	float3 brillo = min(D * Gs * F / (4 * NV + 1e-4) * NL * Is * FUERZA_BRILLO * (1 - s) * ao, TOPE_BRILLO);

	// reflejo del entorno: más borroso cuanto más rugoso, y ocluido por el AO
	float4 eR = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y + rug * 5);
	float3 envR = eR.rgb / eR.a * mat[1].xyz * refl[0].x * envAtt * spm * i.nrm.w * frc * ao;

#ifdef NERO
	// personajes: sin brillo añadido (quemaba la cara) y con el reflejo de Capcom (el borroso es para piedra)
	float3 nueva = alb * dif + env * ao;
#else
	float3 nueva = alb * dif + envR + brillo;
#endif

#if MODO == 0
	float3 c = capcom;
#elif MODO == 1
	float3 c = nueva;
#else
	float3 c = (i.pos.x * scr[1].z < 0.5) ? capcom : nueva;
#endif

	// --- niebla ---
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	c = lerp(c, fog[2].xyz, max(min(max(h, dist), fog[2].w), 0));
	return float4(c * hdr[0].x, rop[1].x);
}

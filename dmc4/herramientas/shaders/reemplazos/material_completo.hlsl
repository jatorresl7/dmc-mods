// Material completo de DMC4 SE (mismo código: ec5cef45 Nero, d1be4601 roca, 03b1a452 templo).
// ROCA=1: sin borde de luz ni brillo GGX; reflejo con Fresnel físico, más débil y más borroso (piedra rugosa).
// Traducción a HLSL del bytecode original (ps_4_0) + versión moderna.
// MODO 0: copia exacta de Capcom. MODO 1: moderna. MODO 2: pantalla partida (izquierda Capcom, derecha moderna).
#ifndef ROCA
#define ROCA 0
#endif
#ifndef MODO
#define MODO 2
#endif
// Ajustes de la versión moderna
// v2: rugosidad según la máscara de brillo (piel/tela mates, cuero/metal brillantes), brillo limitado y luz de borde
static const float RUG_MATE = 0.75, RUG_BRILLO = 0.35;
static const float F0 = 0.04;          // reflectancia de frente de un no metal (valor medido)
static const float FUERZA_BRILLO = 0.5, TOPE_BRILLO = 0.25;
static const float FUERZA_BORDE = 0.35;
static const float GAMMA = 2.2;

cbuffer G   : register(b0)  { float4 g[24]; }   // $Globals
cbuffer HDR : register(b1)  { float4 hdr[1]; }  // CBHDRFactor
cbuffer SCR : register(b2)  { float4 scr[3]; }  // CBScreen
cbuffer ROP : register(b3)  { float4 rop[2]; }  // CBROPTest
cbuffer VP  : register(b4)  { float4 vp[27]; }  // CBViewProjection
cbuffer MAT : register(b5)  { float4 mat[8]; }  // CBMaterial
cbuffer LM  : register(b6)  { float4 lm[1]; }   // CBLightMask
cbuffer AMB : register(b7)  { float4 amb[10]; } // CBAmbient (SH en amb[2..8])
cbuffer OCC : register(b8)  { float4 occ[1]; }  // CBCustomOcclusion
cbuffer REF : register(b9)  { float4 refl[1]; } // CBAppReflect
cbuffer FRS : register(b10) { float4 frs[1]; }  // CBFresnelSchlick
cbuffer FOG : register(b11) { float4 fog[4]; }  // CBFog

SamplerState SSPoint : register(s0);
SamplerState SSNormalMap : register(s1);
SamplerState SSAlbedoMap : register(s2);
SamplerState SSEnvMap : register(s3);
SamplerState SSSpecularMap : register(s4);
Texture2D tLightMaskMap : register(t0);
Texture2D tNormalMap : register(t1);
Texture2D tAlbedoMap : register(t2);
TextureCube tGlobalEnvMap : register(t3);
Texture2D tSpecularMap : register(t4);

struct PSIn {
	float4 pos : SV_Position;
	float4 nrm : TEXCOORD0;   // normal del vértice; w = oclusión del vértice
	float4 wpos : TEXCOORD1;  // posición en el mundo
	float4 tan : TEXCOORD2;
	float4 bin : TEXCOORD3;
	float4 uv : TEXCOORD4;
	bool front : SV_IsFrontFace;
};

float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float3 lin(float3 c) { return pow(max(c, 0), GAMMA); }
float3 gam(float3 c) { return pow(max(c, 0), 1.0 / GAMMA); }

float4 main(PSIn i) : SV_Target
{
	// --- normal con el mapa de normales de dos canales ---
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
	float3 t = nrmz(i.tan.xyz), b = nrmz(i.bin.xyz);
	float4 nm = tNormalMap.Sample(SSNormalMap, i.uv.xy);
	float y = (nm.y - 0.498039) * 2, x = (nm.x - 0.498039) * 2;
	float z = sqrt(max(1 - x * x - y * y, 1e-4));
	float3 N = normalize(n * z + t * x + b * (y * g[5].x));

	// --- ambiente: armónicos esféricos de orden 2 ---
	float4 n4 = float4(N, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = N.yzzx * N.xyzz;
	L += float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q));
	L += amb[8].xyz * (N.x * N.x - N.y * N.y);
	L += amb[0].xyz;
	float3 lit = L * mat[0].xyz;
	float3 sombraCol = g[15].xyz;

	// --- máscara de sombra en espacio de pantalla ---
	float4 m = tLightMaskMap.Sample(SSPoint, i.pos.xy * scr[1].zw);
	float4 m4 = max(m.zwxy, amb[1].yzyz) * lm[0].xyxy;
	float2 mm = (0 < lm[0].z) ? m4.zw : m4.xy;
	float mk = max(mm.y, mm.x);
	float s = mk * g[15].w;
	float envAtt = 1 - amb[1].x * mk;

	// --- reflejo del entorno con Fresnel ---
	float3 I = normalize(i.wpos.xyz - vp[4].xyz);
	float d = dot(I, N);
	float3 R = I - 2 * d * N;
	float4 e = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y);
#if ROCA
	e = tGlobalEnvMap.SampleLevel(SSEnvMap, R, refl[0].y + 3);   // reflejo borroso: 3 niveles más
#endif
	float3 env = e.rgb / e.a * mat[1].xyz * refl[0].x * envAtt;
	float spm = tSpecularMap.Sample(SSSpecularMap, i.uv.xy).x;
	env *= spm * i.nrm.w;
	float fr = 1 - d; float f5 = fr * fr; f5 *= f5; f5 *= fr;
	env *= 1 - saturate(g[12].x * f5 + frs[0].x);

	float3 alb = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy).rgb * g[3].xyz;

	// Capcom: todo en gamma
	float3 capcom = alb * (lerp(lit, sombraCol, s) * occ[0].x) + env;

	// Moderna: mezcla en lineal + brillo GGX con la luz dominante de los armónicos
	float3 dif = lerp(lin(lit), lin(sombraCol), s) * lin(occ[0].xxx);
	float3 Ld = amb[2].xyz * 0.2126 + amb[3].xyz * 0.7152 + amb[4].xyz * 0.0722;   // dirección de la banda 1
	float3 col = float3(length(amb[2].xyz), length(amb[3].xyz), length(amb[4].xyz));
	Ld = nrmz(Ld);
	float3 V = -I, H = normalize(Ld + V);
	float NL = saturate(dot(N, Ld)), NV = max(dot(N, V), 1e-3), NH = saturate(dot(N, H)), VH = saturate(dot(V, H));
	float RUGOSIDAD = lerp(RUG_MATE, RUG_BRILLO, saturate(spm));
	float a = RUGOSIDAD * RUGOSIDAD, a2 = a * a;
	float dd = NH * NH * (a2 - 1) + 1;
	float D = a2 / (3.14159265 * dd * dd);
	float k = (RUGOSIDAD + 1) * (RUGOSIDAD + 1) / 8;
	float Gs = (NL / (NL * (1 - k) + k)) * (NV / (NV * (1 - k) + k));
	float F = F0 + (1 - F0) * pow(1 - VH, 5);
	float3 brillo = min(D * Gs * F / (4 * NV + 1e-4) * lin(saturate(col)) * (1 - s) * spm * FUERZA_BRILLO, TOPE_BRILLO);
	float borde = pow(1 - saturate(dot(N, V)), 4) * FUERZA_BORDE * (1 - 0.5 * s);
#if ROCA
	// Schlick con rugosidad: en piedra rugosa el reflejo rasante no pasa de ~20 % (si no, los bordes quedan negros)
	float Fr = F0 + (max(1 - 0.8, F0) - F0) * pow(1 - saturate(dot(N, V)), 5);
	float3 envR = e.rgb / e.a * mat[1].xyz * refl[0].x * envAtt * spm * i.nrm.w;
	float3 moderna = gam(lin(alb) * dif * (1 - Fr) + lin(envR) * Fr * 2.0);
#else
	float3 moderna = gam(lin(alb) * dif + lin(env) + brillo + borde * lin(saturate(L)) * lin(alb + 0.2));
#endif

#if MODO == 0
	float3 c = capcom;
#elif MODO == 1
	float3 c = moderna;
#else
	float3 c = (i.pos.x * scr[1].z < 0.5) ? capcom : moderna;
#endif

	// --- niebla ---
	float h = dot(float4(fog[0].xyz, fog[3].x), float4(i.wpos.xyz, 1)) * fog[3].y;
	float dist = (length(vp[4].xyz - i.wpos.xyz) - fog[1].x) * fog[1].y;
	float f = max(min(max(h, dist), fog[2].w), 0);
	c = lerp(c, fog[2].xyz, f);
	return float4(c * hdr[0].x, rop[1].x);
}

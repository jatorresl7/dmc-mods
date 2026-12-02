// Hojas de árboles y arbustos (a5d4c563949e02a5): ambiente SH, recorte alfa, niebla; sin máscara de sombra.
// MODO 0: copia exacta de Capcom. MODO 1: nueva. MODO 2: pantalla partida (izquierda Capcom).
// Nueva: sol de los SH con más contraste (mismo método que la roca) + luz transmitida: mirando hacia el sol a través
// de la hoja, o con el sol detrás de ella, la hoja brilla en verde. No hay sombra del juego aquí, así que la
// transmisión se limita con el propio ambiente para que las hojas del interior de la copa no se enciendan.
#ifndef MODO
#define MODO 2
#endif
static const float FUERZA_RELIEVE = 1.5;
static const float FUERZA_TRANS = 0.5;

cbuffer G   : register(b0) { float4 g[24]; }
cbuffer HDR : register(b1) { float4 hdr[1]; }
cbuffer ROP : register(b2) { float4 rop[2]; }
cbuffer VP  : register(b3) { float4 vp[27]; }
cbuffer MAT : register(b4) { float4 mat[8]; }
cbuffer AMB : register(b5) { float4 amb[10]; }
cbuffer OCC : register(b6) { float4 occ[1]; }
cbuffer FOG : register(b7) { float4 fog[4]; }
SamplerState SSAlbedoMap : register(s0); Texture2D tAlbedoMap : register(t0);
Texture2D tMaterial : register(t8);   // material propio que enlaza el addon (R rugosidad, G AO, B altura, A hay datos)

struct PSIn {
	float4 pos : SV_Position;
	float4 col : TEXCOORD0; float4 nrm : TEXCOORD1; float4 wpos : TEXCOORD2; float4 uv : TEXCOORD3;
	bool front : SV_IsFrontFace;
};
float3 nrmz(float3 v) { return v / max(length(v), 1e-6); }
float lum(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }

float4 main(PSIn i) : SV_Target
{
	float4 albS = tAlbedoMap.Sample(SSAlbedoMap, i.uv.xy);
	float a = albS.a * i.col.w * mat[0].w;
	if (rop[0].x >= a) discard;
	float3 n = nrmz(i.front ? i.nrm.xyz : -i.nrm.xyz);
	float3 alb = albS.rgb * g[3].xyz;

	float4 n4 = float4(n, 1);
	float3 L = float3(dot(amb[2], n4), dot(amb[3], n4), dot(amb[4], n4));
	float4 q = n.yzzx * n.xyzz;
	L += float3(dot(amb[5], q), dot(amb[6], q), dot(amb[7], q)) + amb[8].xyz * (n.x * n.x - n.y * n.y) + amb[0].xyz;
	float3 capcom = alb * (L * mat[0].xyz * occ[0].x);

	float3x3 E1 = float3x3(amb[2].xyz, amb[3].xyz, amb[4].xyz);
	float3 sd = nrmz(mul(float3(0.2126, 0.7152, 0.0722), E1));
	float3 Is = max(2 * mul(E1, sd), 0);
	float nd = dot(n, sd);
	float3 E = max(L + FUERZA_RELIEVE * Is * (saturate(nd) - 0.5 * nd - 0.25), 0);
	float3 V = nrmz(vp[4].xyz - i.wpos.xyz);
	float tras = pow(saturate(dot(-V, sd)), 3) * 0.7 + saturate(-nd) * 0.3;
	float3 trans = Is * tras * FUERZA_TRANS * float3(0.8, 1.0, 0.45) * occ[0].x;
	trans *= 1 - saturate(lum(alb * L * mat[0].xyz) * 1.4);   // a contraluz solo aclara donde queda margen (si no, se quema con DLSS 5)
	float4 matT = tMaterial.Sample(SSAlbedoMap, i.uv.xy);
	float ao = matT.a > 0.5 ? matT.g : 1;
	float3 nueva = alb * (E * mat[0].xyz * occ[0].x * ao + trans);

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

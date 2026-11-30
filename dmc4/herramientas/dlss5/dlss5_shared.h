// Estructura compartida entre el addon (32 bits) y nrserver (64 bits). Mismo tamaño en ambos.
#pragma once
#include <cstdint>

#define DLSS5_CTL_NAME L"Local\\dlss5nr_ctl"
#define DLSS5_EV_GO L"Local\\dlss5nr_go"
#define DLSS5_EV_DONE L"Local\\dlss5nr_done"

#pragma pack(push, 4)
struct Dlss5Ctl
{
	volatile int32_t server_ready;
	volatile int32_t quit;
	float intensity;
	int32_t style;
	float skin;
	float tone;       // LocalToneStrength (1 = normal; más = más contraste/volumen)
	float structure;  // LocalStructureStrength
	float keep_bright;  // "color": 0 = colores del juego (solo luz/detalle de DLSS 5), 1 = colores de DLSS 5
	float amplify;
	float temporal;
	int32_t accumulate;   // 1: DLSS 5 acumula entre imágenes con vectores de movimiento y profundidad del juego
	int32_t have_guides;  // el addon está copiando vectores y profundidad válidos este cuadro
	volatile int32_t reset_req; // pedir a DLSS 5 que olvide la historia (corte de escena, cambio de ajustes)     // 0..0.95: estabilidad entre imágenes (memoria del cambio de luz)    // nuestro: salida = original + amplify*(dlss5 - original); 1 = tal cual
	volatile float last_ms;
	volatile uint32_t last_result;
	volatile uint32_t frames;
};
#pragma pack(pop)

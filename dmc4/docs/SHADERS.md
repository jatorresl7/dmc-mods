# Shaders de DMC4 SE: diagnóstico (Fase 0)

## Cómo se obtienen
- El juego usa su **renderer D3D10.1 propio** (`D3D10CreateDeviceAndSwapChain1` en `ReShade.log`), no D3D9.
- `nativeDX10/app_shader/AppShaderPackage.mfx` (1,3 MB) **no contiene bytecode**: solo técnicas, constant buffers y parámetros (sin `DXBC`, entropía baja).
- El bytecode se crea en tiempo de ejecución. DXVK lo vuelca con `DXVK_SHADER_DUMP_PATH`:
  `herramientas/shaders/lanzar_volcado.sh` abre el juego con el volcado activo (por defecto en `~/captures/dmc4/shaders/volcado/`).
- `herramientas/shaders/disasm.exe <carpeta>` desensambla cada `.dxbc` a `.asm` con `D3DDisassemble` del `d3dcompiler_47.dll` de Microsoft que trae el juego (ejecutar con Wine/Proton, `WINEDLLOVERRIDES=d3dcompiler_47=n`).
- Compilar `disasm.exe`: clang-cl i686 con el SDK `xwin-sdk-x86`, igual que el addon (ver `dlss5/build.sh`).
- Los shaders llevan reflexión completa: nombres de constant buffers, parámetros y texturas.

## Primer volcado (2026-11-30): menús, intro y un rato de partida
2.120 shaders: 382 de píxel. 75 de píxel usan `fShininess`.

| Técnica | Evidencia | Notas |
|---|---|---|
| Brillo **Blinn-Phong** | `H = normalize(L + V)`, `pow(max(N·H, 1e-5), fShininess)` con `log/mul/exp` | Sin término de normalización: no conserva energía |
| Fresnel **Schlick** | `(1 − N·V)⁵`, `mad_sat fFresnelSchlick, x, fFresnelBias` | Aplicado al reflejo del entorno, con N·V |
| Reflejo de entorno | `tGlobalEnvMap` (cubemap), `sample_l` con nivel de mip por parámetro, máscara `tSpecularMap` | |
| Mapa de normales | dos canales (x, y); `z = sqrt(1 − x² − y²)`; `fDetailNormalPower` | |
| Luz ambiente | `fSHCoef[7]` (armónicos esféricos), `fHalfLambertBlendCoeff` | Half-Lambert como Half-Life 2 |
| Sombras | `fShadowVarianceEpsilon`, `fShadowPmaxPower`, `fShadowProjectNear/Middle/Far` | Variance Shadow Maps, 3 cascadas |
| Pelo | `fPrimaryShift/Expo`, `fSecondaryShift/Expo` | Kajiya-Kay de dos lóbulos; no activo en este volcado |
| Atmósfera | fase `1 + cos²` y potencia `−1,5` | Dispersión Rayleigh + Mie (Hoffman-Preetham) |
| HDR | `fHDRCompressEncode` al final de cada shader; `fColorCorrectGamma` | |
| Gamma / lineal | sin `pow 2.2` en los shaders y **ningún formato `_SRGB`** en texturas ni vistas (registro del addon) | **La luz se calcula en espacio gamma** |

Texturas que leen los shaders de píxel (veces): `tAlbedoMap` 243, `tLightMaskMap` 137, `tSpecularMap` 121, `tGlobalEnvMap` 105, `tNormalMap` 92, `tBaseMap` 47, `tLightMap` 35.

Ejemplo comentado: `~/captures/dmc4/shaders/ejemplo_blinn_phong_fresnel.asm` (fs.0219cbba…).

## Conclusiones para la Fase 1–2
- El motor ya tiene piezas avanzadas para 2008 (SH, VSM con cascadas, Schlick). Lo más anticuado es el **brillo Blinn-Phong sin normalizar** y los valores de material elegidos a mano.
- Cambio de mayor efecto previsible: sustituir el especular por GGX normalizado (con `fShininess` → rugosidad).
- **Corrección (probado en Nero):** pasar a lineal casi no cambia nada donde la luz es un solo producto (color × luz ambiente), porque (a·b)^γ = a^γ·b^γ. Solo importa donde se suman términos (varias luces dinámicas, especular, niebla). No es "el problema más grande".
- Gamma comprobado con el addon (`init_resource` / `init_resource_view` → `ReShade.log`): texturas BC1/BC3/BC4 `UNORM`, escena en `R10G10B10A2_UNORM` y `R8G8B8A8_UNORM`, bloom en `R16G16B16A16_FLOAT` a 480×270. Ningún `_SRGB`.
- Pelo Kajiya-Kay, Half-Lambert y `fRoughness` existen en la librería del motor pero **ningún shader de DMC4 los usa**.
- El tono final es una curva Hermite de 8 puntos (`CBHermiteCurve`) más `fColorCorrectGamma`, no una curva fílmica.

## RenderDoc: no funciona con este juego
- La capa de RenderDoc es de 64 bits; para cargarla en un juego de 32 bits hace falta `PROTON_USE_WOW64=1`.
- Con WoW64, DXVK no puede mapear memoria de la GPU para el proceso de 32 bits (`Failed to map Vulkan memory: VK_ERROR_OUT_OF_HOST_MEMORY`) y el juego cierra con `err03` (DirectX 10). Pasa con la NVIDIA y con la Radeon integrada.
- Alternativa usada: el addon de ReShade, que ya va dentro del juego en 32 bits normal.

## Fase 1–3 (2026-12-01): materiales y primera mejora
- **Identificación**: F12 del addon vuelca, por pixel shader, la textura de t0..t7 con su huella; el cruce con los .arc da
  el nombre (`herramientas/texturas/indice2.py`, `tabla_materiales.py`). Tabla y ranuras en [`MATERIALES.md`](MATERIALES.md).
  Error corregido: la huella tenía un límite de 1 MB y dejaba sin nombre las texturas de 2048 (BC1 2048² = 2 MB).
- **Rendimiento**: las texturas que se mapean/suben más de una vez (vídeo) se hashean solo la primera vez.
- **Fase 3 aprobada**: relieve (sol sacado de los SH), AO de cavidad y rugosidad en 9 shaders de la jungla. Detalle,
  reglas y pendientes en `MATERIALES.md`.

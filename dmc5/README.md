# DMC5: módulo DLSS 5

Estado: fase 0, investigación. (2026-11-25)

## Instalación verificada
- Ruta: `~/.local/share/Steam/steamapps/common/Devil May Cry 5`
- Steam appid 601150, buildid 24901913 (de `appmanifest_601150.acf`).
- Ejecutable: `DevilMayCry5.exe`. No hay `nvngx_dlss*.dll` en la raíz del juego; hay `amd_ags_x64.dll` y `steam_api64.dll`.

## Lo que se sabe de DLSS 5 (fuentes: blog de desarrolladores de NVIDIA, 22-09-2026)
- Entrada: color del frame del motor y vectores de movimiento. Es un modelo de un frame dentro, un frame fuera.
- Requiere GPU GeForce RTX serie 50 (hasta 4K, local).
- Controles para desarrolladores: selección de modelo, Structure Intensity, Tone Intensity, máscara semántica automática y máscara manual por assets.
- Integración: el artículo menciona Streamline y un plugin de Unreal Engine 5, pero no dice que UE5 sea obligatorio.

## Lo que NO se sabe (pendiente)
- Nombre exacto y descarga del SDK de DLSS 5. El artículo técnico vinculado desde el blog (nvidia.com/en-us/geforce/news/dlss-5-3d-guided-neural-rendering/) no se ha leído todavía.
- Versión mínima de driver.
- Si se puede activar en un juego sin integración del desarrollador (override de driver o cambio de DLL). El blog no lo menciona.
- Si DMC5 (motor RE Engine de Capcom) ya trae alguna vía de DLSS en sus opciones gráficas. No he comprobado su menú ni sus archivos de configuración.

## Hallazgos de fase 0 (2026-11-25)
- **Menú de gráficos de DMC5 (build actual):** sin opciones DLSS (ni DLSS, ni Ray Reconstruction, ni Frame Generation) y sin selector de API. Resolución 1920x1080, Resolution Scaling 100%, Rendering Method `Normal`.
- **API en ejecución:** `dmc5config.ini` dice `DirectX12`. Con el juego abierto, `d3d12.dll` y `d3d12core.dll` están cargadas en el proceso de Proton. No hay log de Proton, así que no está confirmado qué API dibuja realmente.
- **Ejecutable (`DevilMayCry5.exe`, solo lectura):** importa `d3d11.dll` y `dxgi.dll` de forma estática; tiene cadenas de D3D11 y D3D12. No contiene cadenas `nvngx`, `dlss`, `streamline`, `xess` ni `fsr`.
- **SDK de DLSS 5 (artículos de NVIDIA del 1 y 22 de septiembre de 2026, leídos por un agente):**
  - Se menciona "the DLSS 5 SDK", pero no hay nombre de paquete ni descarga pública. La única vía publicada es un formulario de notificación: developer.nvidia.com/rtx/dlss/notify-me.
  - Integración documentada: NVIDIA Streamline o un plugin de Unreal Engine 5. Ninguna página dice que UE5 sea obligatorio.
  - Requisito: GPU GeForce RTX 50 Series. No se da un driver mínimo para DLSS 5 en general.
  - Entradas explícitas: color del frame y vectores de movimiento. La profundidad no aparece.
  - Ninguna página menciona inyección sin integración del desarrollador (override de driver, reemplazo de DLL o mod). Tampoco la niega.
  - En NBA 2K27 la función aparece como opción dentro del propio juego, lo que sugiere integración explícita.

## Conclusión provisional
- Inyectar DLSS 5 desde una DLL proxy en DMC5 depende de tener el SDK, y no hay acceso público confirmado. Hoy esa vía está **bloqueada**.
- Alternativas que sí son públicas (a validar): DLSS Super Resolution con la runtime NGX de versiones anteriores (en el sistema hay `nvngx.dll` y `nvngx_dlssd.dll` en `/usr/lib/nvidia/wine/`). Eso no sería DLSS 5.

## Próximos pasos
1. Decidir con el usuario: esperar acceso al SDK de DLSS 5, o pivotar a DLSS Super Resolution / Ray Reconstruction con NGX ya instalado.
2. Si se elige pivote, confirmar la versión de `nvngx.dll` y su API antes de diseñar el proxy.
3. Registrar aquí cada hallazgo con fecha y fuente.

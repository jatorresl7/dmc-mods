#!/bin/bash
# Abre DMC4 SE con la capa Vulkan de RenderDoc (captura del fotograma con F12 / Impr Pant), SIN ReShade ni DLSS
# para ver solo lo que dibuja el juego. Capturas en ~/captures/dmc4/renderdoc/.
#   lanzar_renderdoc.sh        abre
#   lanzar_renderdoc.sh fin    cierra el juego y vuelve a poner ReShade
STEAM=$HOME/.local/share/Steam
GAME="$STEAM/steamapps/common/Special Edition"
PROTON="$STEAM/steamapps/common/Proton - Experimental/proton"
RUNTIME="$STEAM/steamapps/common/SteamLinuxRuntime_4/_v2-entry-point"
OUT=$HOME/captures/dmc4/renderdoc; mkdir -p "$OUT"
if [ "${1:-}" = fin ]; then
  pkill -x DevilMayCry4Spe; sleep 4
  [ -f "$GAME/dxgi.dll.renderdoc_off" ] && mv "$GAME/dxgi.dll.renderdoc_off" "$GAME/dxgi.dll"; echo "ReShade restaurado"; exit 0
fi
[ -f "$GAME/dxgi.dll" ] && mv "$GAME/dxgi.dll" "$GAME/dxgi.dll.renderdoc_off"   # quita ReShade (y con él DLSS) mientras se captura
export STEAM_COMPAT_DATA_PATH="$STEAM/steamapps/compatdata/329050" STEAM_COMPAT_CLIENT_INSTALL_PATH="$STEAM" SteamAppId=329050 SteamGameId=329050
# WoW64 hace falta para cargar la capa de 64 bits; el driver NVIDIA no mapea memoria para 32 bits en WoW64, así que se usa la Radeon integrada (RADV sí).
export ENABLE_VULKAN_RENDERDOC_CAPTURE=1 RENDERDOC_CAPFILE="$OUT/dmc4" PROTON_USE_WOW64=1 DXVK_FILTER_DEVICE_NAME=Radeon
cd "$GAME"
setsid "$RUNTIME" --verb=waitforexitandrun -- "$PROTON" waitforexitandrun ./DevilMayCry4SpecialEdition.exe > "$OUT/lanzar.log" 2>&1 &
echo "abierto con RenderDoc"

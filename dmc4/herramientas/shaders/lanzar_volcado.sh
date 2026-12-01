#!/bin/bash
# Abre DMC4 SE en el escritorio con DXVK volcando cada shader que crea el juego (DXBC original de Capcom) a $OUT.
# El juego usa su renderer D3D10.1 propio, así que lo que llega a DXVK son los shaders de Capcom sin traducir.
STEAM=$HOME/.local/share/Steam
GAME="$STEAM/steamapps/common/Special Edition"
PROTON="$STEAM/steamapps/common/Proton - Experimental/proton"
RUNTIME="$STEAM/steamapps/common/SteamLinuxRuntime_4/_v2-entry-point"
OUT=${1:-$HOME/captures/dmc4/shaders/volcado}
mkdir -p "$OUT"
export STEAM_COMPAT_DATA_PATH="$STEAM/steamapps/compatdata/329050" STEAM_COMPAT_CLIENT_INSTALL_PATH="$STEAM" SteamAppId=329050 SteamGameId=329050
export DXVK_SHADER_DUMP_PATH="Z:${OUT//\//\\}"
cd "$GAME"
setsid "$RUNTIME" --verb=waitforexitandrun -- "$PROTON" waitforexitandrun ./DevilMayCry4SpecialEdition.exe > "$OUT/../lanzar.log" 2>&1 &
echo "volcando en $OUT ($DXVK_SHADER_DUMP_PATH)"

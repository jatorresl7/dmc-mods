#!/bin/bash
# Lanza DMC4 SE dentro de gamescope SIN pantalla (no aparece en el escritorio), a 1920x1080 sin escalar.
# Mismo Proton y runtime que usa Steam. Escribe el DISPLAY de la sesión en $ESTADO/display.
#   headless.sh start | stop | display
# Requiere: gamescope, xdotool, Steam abierto (para steam_api).
set -u
STEAM=$HOME/.local/share/Steam
GAME="$STEAM/steamapps/common/Special Edition"
PROTON="$STEAM/steamapps/common/Proton - Experimental/proton"
RUNTIME="$STEAM/steamapps/common/SteamLinuxRuntime_4/_v2-entry-point"
ESTADO=${DMC4_HEADLESS:-$HOME/captures/dmc4/headless}
mkdir -p "$ESTADO"

case "${1:-}" in
start)
  export STEAM_COMPAT_DATA_PATH="$STEAM/steamapps/compatdata/329050"
  export STEAM_COMPAT_CLIENT_INSTALL_PATH="$STEAM"
  export SteamAppId=329050 SteamGameId=329050
  rm -f "$ESTADO/display"
  cd "$GAME"
  # -w/-h = resolución interna; -W/-H = salida. Iguales: sin escalado ni filtros.
  setsid gamescope --backend headless -w 1920 -h 1080 -W 1920 -H 1080 -r 60 -- \
    sh -c 'echo "$DISPLAY" > "'"$ESTADO"'/display"; exec "'"$RUNTIME"'" --verb=waitforexitandrun -- "'"$PROTON"'" waitforexitandrun "./DevilMayCry4SpecialEdition.exe"' \
    > "$ESTADO/gamescope.log" 2>&1 &
  for i in $(seq 60); do [ -s "$ESTADO/display" ] && break; sleep 1; done
  cat "$ESTADO/display"
  ;;
stop)
  pkill -x DevilMayCry4Spe; sleep 3; pkill -x gamescope; pkill -f 'gamescope --backend headless'; echo parado
  ;;
display)
  cat "$ESTADO/display"
  ;;
*) echo "uso: headless.sh start|stop|display" ;;
esac

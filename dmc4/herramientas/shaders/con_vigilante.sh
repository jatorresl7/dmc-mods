#!/usr/bin/env bash
# con_vigilante.sh: envoltorio para las opciones de lanzamiento de Steam. Arranca vigilar.sh junto al juego y lo
# para al cerrarlo. Opciones de lanzamiento:  /PROJECTS/DMC/dmc-mods/dmc4/herramientas/shaders/con_vigilante.sh %command%
AQUI=$(dirname "$(readlink -f "$0")")
"$AQUI/vigilar.sh" > "$HOME/captures/dmc4/dual/vigilar.log" 2>&1 &
V=$!
"$@"
r=$?
pkill -P $V 2>/dev/null; kill $V 2>/dev/null
exit $r

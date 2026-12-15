#!/usr/bin/env bash
# deepbump_lote.sh: rehace los materiales de las texturas sin mapa de normales con una red neuronal.
# Por defecto CHORD (Ubisoft, GPU, ~4,4 s por textura, ~85 min en total); --deepbump usa DeepBump (CPU, más flojo).
# Lánzalo con el juego CERRADO. Reanudable. Registro en ~/captures/dmc4/dual/deepbump.log
#   ./deepbump_lote.sh               todo con CHORD y lo aplica al terminar
#   ./deepbump_lote.sh --no-aplicar  solo genera (en dual/materiales_chord/) para comparar antes
#   ./deepbump_lote.sh --deepbump    con DeepBump
# Deshacer: mover dual/materiales_color_off/*.ra de vuelta a dual/materiales/
set -e
EXT=$HOME/captures/dmc4/herramientas_ext
ROM="$HOME/.local/share/Steam/steamapps/common/Special Edition/nativeDX10/rom"
cd "$(dirname "$0")"
if pgrep -f '[D]evilMayCry4SpecialEdition.exe' >/dev/null; then echo "Cierra el juego primero."; exit 1; fi
if [[ " $* " == *" --deepbump "* ]]; then
  PY=$EXT/venv_deepbump/bin/python; ARGS=()
else
  PY=$EXT/venv_chord/bin/python; ARGS=(--chord); export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
fi
ARGS+=($(printf '%s\n' "$@" | grep -v -- '--deepbump'))
"$PY" deepbump_lote.py "$ROM" "${ARGS[@]}" 2>&1 | grep --line-buffered -v "kept in float32" | tee -a "$HOME/captures/dmc4/dual/deepbump.log"

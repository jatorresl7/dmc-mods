#!/bin/bash
# hp.sh <nombre> [teclas/esperas...] : teclas al juego headless (xdotool en su DISPLAY) y captura con ReShade.
# Teclas: nombres de xdotool (Return, Down, Escape, BackSpace, F7...). Un número = esperar esos segundos.
# Guarda <salida>/<nombre>.png (fotograma real, 1920x1080) y <nombre>.jpg reducido para revisar.
GAME="$HOME/.local/share/Steam/steamapps/common/Special Edition"
OUT=${HP_OUT:-$HOME/captures/dmc4/headless/cap}
mkdir -p "$OUT"
export DISPLAY=$(cat "$HOME/captures/dmc4/headless/display")
n=$1; shift
W=$(xdotool search --name "DEVIL MAY CRY 4 Special Edition" 2>/dev/null | head -1); [ -n "$W" ] && xdotool windowfocus "$W" 2>/dev/null
for a in "$@"; do
  if [[ $a =~ ^[0-9.]+$ ]]; then sleep "$a"; else xdotool keydown "$a"; sleep 0.15; xdotool keyup "$a"; sleep 0.5; fi
done
antes=$(ls -t "$GAME"/*.png 2>/dev/null | head -1)
xdotool keydown Print; sleep 0.1; xdotool keyup Print
for i in $(seq 40); do
  nuevo=$(ls -t "$GAME"/*.png 2>/dev/null | head -1)
  [ -n "$nuevo" ] && [ "$nuevo" != "$antes" ] && break; sleep 0.25
done
[ "$nuevo" = "$antes" ] && { echo "sin captura"; exit 1; }
sleep 0.5; mv "$nuevo" "$OUT/$n.png"
python3 -c "from PIL import Image;Image.open('$OUT/$n.png').convert('RGB').resize((960,540)).save('$OUT/$n.jpg',quality=85)" 2>/dev/null \
 || $HOME/camara-entrenamiento/.venv-train/bin/python -c "from PIL import Image;Image.open('$OUT/$n.png').convert('RGB').resize((960,540)).save('$OUT/$n.jpg',quality=85)"
echo "$OUT/$n.jpg"

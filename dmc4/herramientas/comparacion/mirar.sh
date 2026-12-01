#!/bin/bash
# mirar.sh <salida.jpg> [teclas...] : teclas por teclado virtual y foto de la pantalla del juego con F11 (addon), sin capturadores del escritorio.
H=$(cd "$(dirname "$0")/.." && pwd); D=$HOME/captures/dmc4/dual
out=$1; shift
bash "$H/entrada/foco.sh"; [ $# -gt 0 ] && python3 "$H/entrada/teclas.py" "$@"
DISPLAY=:0 xdotool keydown F11; sleep 0.08; DISPLAY=:0 xdotool keyup F11; sleep 2
f=$(ls -t $D/*.bmp | tail -1)
python3 -c "from PIL import Image;Image.open('$f').convert('RGB').resize((640,360)).save('$out',quality=85)"
rm -f $D/*.bmp; echo $out

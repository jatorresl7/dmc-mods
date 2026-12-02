# utilidades: key <tecla>, cap <nombre> (captura sin DLSS en $D/iter/<nombre>.png)
D=~/captures/dmc4/dual; G=~/.local/share/Steam/steamapps/common/Special\ Edition
key(){ local W; W=$(DISPLAY=:0 xdotool search --name "DEVIL MAY CRY 4" | head -1); DISPLAY=:0 xdotool windowactivate $W; sleep 0.4; DISPLAY=:0 xdotool keydown $1; sleep 0.15; DISPLAY=:0 xdotool keyup $1; }
cap(){ local f t; rm -f /home/jaime/captures/dmc4/dual/*.bmp; for t in 1 2 3; do key F11; sleep 2.5; ls $D/*.bmp >/dev/null 2>&1 && break; bash /PROJECTS/DMC/dmc-mods/dmc4/herramientas/entrada/foco.sh; done; mkdir -p $D/iter; f=$(ls $D/*_off.bmp 2>/dev/null | head -1); python3 -c "from PIL import Image;Image.open('$f').convert('RGB').save('$D/iter/$1.png')"; rm -f /home/jaime/captures/dmc4/dual/*.bmp; }
recargar(){ key F9; sleep 1; grep -a "en vivo cargados" "$G/ReShade.log" | tail -1 | sed 's/.*dlss5: //'; }
estado(){ grep -a "shaders propios" "$G/ReShade.log" | tail -1 | grep -q ENCENDIDOS && echo on || echo off; }
forzar_on(){ local t; for t in 1 2 3 4; do [ "$(estado)" = on ] && return 0; key F4; sleep 0.8; done; echo "NO PUDE ENCENDER"; return 1; }

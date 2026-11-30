#!/bin/bash
# Vuelve a poner los iconos de Xbox originales (con el juego cerrado)
cd $HOME/captures/dmc4/botones; G="$HOME/.local/share/Steam/steamapps/common/Special Edition/nativeDX10"
while read a; do cp "respaldo_arc/$(echo $a | tr '/' '_')" "$G/$a"; done < lista_arcs.txt; echo restaurado

#!/usr/bin/env bash
# vigilar.sh: déjalo abierto mientras juegas. Cuando el addon vuelca shaders nuevos (al entrar en una zona),
# espera a que deje de volcar, ejecuta auto.py y el addon los recarga solo (no hace falta F9 ni reiniciar).
D=$HOME/captures/dmc4/dual/shaders
cd "$(dirname "$0")"
echo "vigilando $D (Ctrl+C para salir)"
while true; do
  pend=0
  for f in "$D"/*.dxbc; do [ -e "${f%.dxbc}.asm" ] || pend=$((pend + 1)); done
  if [ $pend -gt 0 ] && [ $pend -ne "${fallidos:-0}" ]; then
    sleep 5   # que termine de cargar la zona
    echo "$(date +%H:%M:%S) $pend shaders nuevos -> traduciendo..."
    python3 auto.py | tail -3
    fallidos=0; for f in "$D"/*.dxbc; do [ -e "${f%.dxbc}.asm" ] || fallidos=$((fallidos + 1)); done   # los que disasm no pudo: no reintentar en bucle
  fi
  sleep 3
done

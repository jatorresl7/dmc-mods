#!/bin/bash
# Compila los reemplazos de escenario (MODO 1 = versión nueva) y los deja en ~/captures/dmc4/dual/vivo/,
# que el addon carga al arrancar el juego o con F9. F4 enciende/apaga. MODO=0 (copia de Capcom) o 2 (pantalla partida).
# Uso: instalar_vivo.sh [MODO]
set -e
MODO=${1:-1}
R=$(cd "$(dirname "$0")" && pwd)/reemplazos
W=${TMPDIR:-/tmp}/dmc4_vivo_build; mkdir -p "$W"
P="$HOME/.local/share/Steam/steamapps/common/Proton - Experimental/files"
export WINEPREFIX=${WINEPREFIX:-$W/pfx} WINEDEBUG=-all WINEDLLOVERRIDES="d3dcompiler_47=n;mscoree,mshtml="
V=~/captures/dmc4/dual/vivo; mkdir -p "$V"
cp "$(dirname "$0")/compilar.exe" "$W/"
# d3dcompiler_47.dll de Microsoft (no se publica): copiarla a mano junto a compilar.exe si falta
[ -f "$W/d3dcompiler_47.dll" ] || cp "$HOME/.local/share/Steam/steamapps/common/Special Edition/d3dcompiler_47.dll" "$W/" 2>/dev/null || true
# huella : archivo : defines extra
LISTA="
2245a36a6d7a9c67:roca_fondo_2245a36a.hlsl:
d1be460138b1e159:roca_rugosidad_ao.hlsl:
03b1a452d5194067:roca_rugosidad_ao.hlsl:
51a84e597fe0d1a0:suelo_hojas.hlsl:#define VARIANTE 1
caef0ce4162dbc1a:suelo_hojas.hlsl:#define VARIANTE 1
ba7b89055fbb37ef:suelo_hojas.hlsl:#define VARIANTE 2
72210656ac54cf20:suelo_hojas.hlsl:#define VARIANTE 3
a5d4c563949e02a5:hojas_a5d4c563.hlsl:
3798639326289812:copas_37986393.hlsl:
75e3de826c793245:roca_camino_75e3de82.hlsl:
ec5cef4536f5b7a1:roca_rugosidad_ao.hlsl:#define NERO
2f6944ab505ce38f:roca_rugosidad_ao.hlsl:#define NERO
548a245b72b83095:roca_rugosidad_ao.hlsl:#define LIGHTMAP
11b459f0d7ae4ce9:suelo_hojas.hlsl:#define VARIANTE 2
2ed66d0b91dc8f9f:suelo_hojas.hlsl:#define VARIANTE 2
fc441944815d7862:suelo_hojas.hlsl:#define VARIANTE 2
b13e4f61ae0db500:suelo_hojas.hlsl:#define VARIANTE 1
d3615ad736ba1c24:copas_37986393.hlsl:
b7f506a7ccd818e4:roca_luzdin_b7f506a7.hlsl:
a7ad756f25ff14c0:roca_luzdin_b7f506a7.hlsl:#define SIN_NM
a9afb85c2b4d3099:roca_luzdin_b7f506a7.hlsl:#define CAPA
900672bf7ff062aa:hojas_a5d4c563.hlsl:
445f00346b335075:hojas_a5d4c563.hlsl:
1d3fb07d6f94916d:roca_rugosidad_ao.hlsl:
2a02dfe5fe8f6822:roca_rugosidad_ao.hlsl:#define LIGHTMAP
848cda4c8e9068dc:suelo_hojas.hlsl:#define VARIANTE 1
de24c7e021d1a546:copas_37986393.hlsl:
"
echo "$LISTA" | while IFS=: read -r h f d; do
  [ -z "$h" ] && continue
  { echo "#define MODO $MODO"; [ -n "$d" ] && echo "$d"; cat "$R/$f"; } > "$W/$h.hlsl"
  (cd "$W" && "$P/bin/wine" compilar.exe "$h.hlsl" "$h.dxbc" ps_4_0 2>&1 | grep -v ntsync | tail -1)
  cp "$W/$h.dxbc" "$V/"
done
ls "$V"
date > "$V/.listo"   # el addon lo ve y recarga vivo/ solo (si el juego está abierto)

# Devil May Cry 4 Special Edition: herramientas y experimentos (PC, Proton)

Proyecto personal para mejorar la versión de PC de DMC4 SE en Linux (Proton). Aquí solo hay herramientas, documentación y código. **No incluye texturas, modelos, vídeos ni archivos del juego**, que son de Capcom.

## Qué hay
- `herramientas/modelos/`: lector y escritor de modelos `.mod` (MT Framework), subdivisión de mallas y relieve a partir del mapa de normales. Usado en armas y en la ropa de Nero.
- `herramientas/texturas/`: lectura y escritura de `.arc` y `.tex`; superresolución con IA (Nomos8kSC, spandrel) y reempaquetado. Incluye los scripts por lote de enemigos y de personajes.
- `herramientas/dlss5/`: addon de ReShade (C++, 32 bits) y servidor de DLSS (64 bits, NGX). Comparten las imágenes con texturas D3D11 compartidas por NT handle.
- `herramientas/entrada/`: teclado y ratón virtuales por uinput, y foco de ventana con KWin, para automatizar capturas.
- `docs/`: estado actual, cómo restaurar cada cosa, y lo que queda pendiente.

## Créditos y licencias
- Superresolución: Nomos8kSC (CC-BY-4.0).
- DLSS 5 Feeder (shader de vectores de movimiento): MIT.
- ReShade, ImGui (docking 1.92.5): consultar la licencia de cada uno.
- dgVoodoo2: consultar su licencia.

## Aviso
Las herramientas modifican archivos de un juego comercial para uso personal. No distribuyas los archivos resultantes (`.arc` modificados ni texturas o modelos de Capcom).

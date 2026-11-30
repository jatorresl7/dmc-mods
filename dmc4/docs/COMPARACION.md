# Comparación por capas: original, texturas IA, DLSS 5 y ambas

Objetivo: cuatro capturas de cada escena con el mismo encuadre, para el repositorio y la página de presentación.

| Capa | Texturas | DLSS 5 | Archivo |
|---|---|---|---|
| Original | originales | apagado | `<escena>_original.png` |
| Texturas IA | IA | apagado | `<escena>_texturas.png` |
| DLSS 5 | originales | encendido | `<escena>_dlss.png` |
| Ambas | IA | encendido | `<escena>_ambas.png` |

## Herramientas (`dmc4/herramientas/comparacion/`)
- `capas.py`: cambia el juego entre texturas originales e IA con enlaces a los respaldos (segundos, sin copiar gigas). Con el juego cerrado.
- `montar.py`: junta las cuatro capturas en una cuadrícula 2×2 y, opcionalmente, en un recorte ampliado de una zona.

## Preparación (una vez)
1. Esperar a que termine `texturas/grande.py`.
2. `capas.py guardar-ia`: guarda la versión mejorada actual en `~/captures/dmc4/capas/ia/` (unos GB).
3. `capas.py estado`: comprueba que todo aparece.

## Procedimiento
Las texturas solo cambian al reiniciar el juego. DLSS se cambia en vivo con **F7**. Por eso se hacen dos sesiones:

**Sesión 1, texturas originales** (`capas.py original`)
Para cada escena: captura con DLSS apagado (`_original`), F7, espera 1–2 s a que DLSS estabilice, captura (`_dlss`).

**Sesión 2, texturas IA** (`capas.py ia`)
Mismas escenas y encuadre: captura con DLSS apagado (`_texturas`), F7, captura (`_ambas`).

Captura: tecla **Impr Pant** (ReShade, `KeyScreenshot=44`); se guardan junto al ejecutable. Renombrarlas con el esquema de la tabla y moverlas a `~/captures/dmc4/comparacion/`.

Después: `montar.py ~/captures/dmc4/comparacion <escena> [x y ancho alto]`.

## Escenas recomendadas
- **Cara y ropa en primer plano** (Nero, Dante, Kyrie, Trish): donde más se nota.
- **Un jefe de cerca** (texturas de 2048 → 4096).
- **Un escenario con detalle** (la Ópera, `st000`).
- Para repetir el encuadre: el menú **Theater** (cinemáticas; ruta por confirmar en el juego) o una pausa en un punto de control fijo. Con DLSS, mejor escena quieta: la cámara en movimiento cambia la imagen entre capturas.

## Reglas
- Solo capturas del juego, nunca menús por accidente.
- Las capturas son imágenes sueltas: no se publica ningún archivo del juego.
- PC frío antes de empezar (la GPU llega a 80 °C con el juego).

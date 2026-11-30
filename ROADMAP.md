# Roadmap de mods: Devil May Cry 4 SE y Devil May Cry 5

Estado de partida (2026-11-25):
- DMC5 (Steam 601150): instalado en `~/.local/share/Steam/steamapps/common/Devil May Cry 5`.
- DMC4 SE (Steam 329050): no encontrado en las bibliotecas locales. Hay que instalarlo antes de empezar la fase 1.

Alcance:
- **DMC5:** solo el módulo de DLSS 5.
- **DMC4 SE:** roadmap completo, de texturas a reflejos por ray tracing.

---

## DMC4 SE

### Fase 0: Entorno (1-2 días)
- Instalar DMC4 SE y comprobar que arranca bajo Proton con la versión que uses de referencia.
- Anotar versión exacta del ejecutable (hash), porque las direcciones de memoria y las firmas de shaders dependen de ella.
- Instalar herramientas: RenderDoc (captura de frames D3D9/D3D11, según el juego), un depurador, Python para scripts de análisis.
- Crear un repositorio git para el mod. Guardar capturas de referencia en cada fase.

### Fase 1: Nivel 0, ReShade (1 día)
- Texturas HD (reemplazo por archivo) y post-proceso.
- Sirve para validar que el juego acepta cambios sin romperse.
- **Entregable:** build de ReShade con un efecto propio y ejemplo de textura reemplazada.

### Fase 2: Nivel 1, inyección por draw-call (3-6 semanas)
- DLL proxy que se interpone entre el juego y el driver (d3d9.dll o d3d11.dll según corresponda).
- Capturar por frame: draw calls, geometría (vertex/index buffers), texturas, shaders y constant buffers.
- Reemplazar modelos o texturas por identificador de recurso (hash del contenido).
- Inyectar pases propios de render.
- **Criterio de salida:** poder reemplazar un modelo concreto de forma estable entre frames y reinicios.

### Fase 3: Investigación de iluminación (3-6 semanas, la más incierta)
- Identificar qué constant buffers contienen las luces dinámicas principales (posición, color, intensidad).
- Separar lightmaps horneados si el juego los usa de forma separable.
- Estimar materiales (rugosidad y metalicidad) con heurísticas por tipo de textura.
- Método: registrar valores por frame, variar la escena y correlacionar. Documentar cada hipótesis en el repositorio.
- **Criterio de salida:** lista de luces clave con posición y color estables, aunque sean aproximadas.

### Fase 4: Nivel 2, reflejos por ray tracing (2-4 meses)
- Construir una representación de escena por frame a partir de la geometría capturada.
- Integrar un pipeline DXR (o una vía de trazado alternativa si el hardware o la API lo impiden) solo para reflejos.
- Mezclar el resultado con la iluminación original, no reemplazarla.
- Después, sombras RT y oclusión ambiental si los reflejos son estables.
- **Criterio de salida:** reflejos sin parpadeo en las escenas de prueba y con coste de frame aceptable.

### Fuera de alcance
- Relighting completo con path tracing. Requiere reemplazar la iluminación horneada y los materiales no-PBR, y es escala de investigación.

---

## DMC5

### Fase única: DLSS 5
- Integrar el módulo de DLSS 5 según la documentación del SDK vigente. Antes de empezar, verificar que el SDK y el juego son compatibles.
- **Criterio de salida:** el juego arranca con la opción activa, sin artefactos evidentes en las escenas de prueba.

---

## Riesgos principales
- La ingeniería inversa es el cuello de botella, no el código de los shaders.
- Las actualizaciones del juego rompen firmas y direcciones. Fijar la versión del ejecutable.
- Problemas de anticheat o de licencia: DMC4 y DMC5 son juegos de un solo jugador, pero revisa los términos antes de distribuir nada.

---

## Estado de DMC4 SE (2026-11-28)
Ver `dmc4/docs/ESTADO.md`. Resumen: DLSS en vivo funcionando dentro del juego, armas y ropa de Nero con más polígonos y relieve (ropa sin comprobar en partida), texturas subidas en armas, Ópera, personajes y enemigos (algunas con fallos abiertos).

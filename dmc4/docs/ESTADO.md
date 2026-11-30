# Estado (28 nov 2026)

## Funciona (comprobado en partida, salvo que se indique)
- **DLSS 5 en vivo:** addon ReShade + servidor NGX, unos 7 ms por imagen en RTX 5060 Laptop. Pantalla partida (F5), ajustes en vivo (F3/F4, F6/F8, F9/F10, F7 para apagar).
- **Armas (32 modelos):** subdivisión y relieve; pistolas y escopetas solo con más polígonos. Comprobado en partida.
- **Texturas de armas y de la Ópera:** superresolución con IA ×2. Comprobado en partida.
- **Iconos de PlayStation:** en 26 archivos. Hay zonas que siguen con Xbox (pantalla de controles, algunos textos de tutorial).

## Puesto pero no comprobado en partida
- **Ropa de Nero:** 13 mallas subdivididas (de 2.680 a 42.880 triángulos), relieve de unos 5 mm. Instalado en `uPlayerNero.arc`. Las cinemáticas usan archivos distintos.
- **Texturas de cuerpo:** Nero (`pl020_01_BM`, 2048→4096) y Trish (`pl000_majinArm`, 2048→4096; accesorio y forro, 1024→2048).
- **Enemigos:** 910 texturas base procesadas, pero la mayoría eran de efectos, que se han devuelto al original. Quedan 60 texturas reales mejoradas. Los archivos de enemigos pasan de 1,0 GB a 1,5 GB.

## Problemas abiertos
- **Vídeos de compra de Devil Bringer:** algunos salen con barra de colores. Sospecha: texturas de botones en `gui/common/common_eng.arc`. Sin confirmar.
- **Sangre pixelada:** `pl004_blood_BM` devuelta a la original en `em027` y `em031`. Sin comprobar.
- **Fuego del primer jefe con parpadeo:** efectos devueltos a la original. Sin comprobar.
- **Cara de Nero oscura con DLSS:** valores por defecto del código (amplificación 1, tono 1). Sin resolver.
- **Prueba de DLSS fuera del juego:** el servidor no arranca en Wine (`sin D3D12`). Pendiente.
- **Guardado:** el botón Cargar lleva al inicio en una partida. Causa sin determinar.
- **Partida nueva:** no se pudo empezar desde el menú principal en una prueba.
- **Cuerpos de Dante, Vergil y Lady:** sin mejorar (sus cuerpos están en `costume/`).

## Siguiente paso previsto
- **Cinemáticas:** donde más se nota DLSS. Capturar escenas con cara de los personajes, con y sin DLSS, en una sesión corta y con el PC frío (CPU 85 °C y GPU 81 °C con el juego abierto).

## Cómo volver atrás
- Copias de seguridad en `captures/dmc4/`: `respaldo_arc/` (armas y Ópera), `respaldo_partida*` (guardados), `enemigos/respaldo_enemy/`, `personajes/respaldo_player_pre/`, `modelos/respaldo_pre_ropa/`.
- Restaurar enemigos: copiar `enemigos/respaldo_enemy/*.arc` a `rom/enemy/`.
- Restaurar botones: `herramientas/restaurar_botones.sh` (con el juego cerrado).

## Procedencia y licencias (revisar antes de publicar nada)
- **Modelo de DLSS (`nvngx_dlssnr.dll`):** se usó el de una instalación de War Thunder (versión 310.9.16). No es un archivo distribuible sin revisar su licencia.
- **Feeder de vectores de movimiento (`DLSS5_Feed.fx`):** MIT (jlrouzies-fr).
- **Superresolución de texturas:** Nomos8kSC (CC-BY-4.0).
- **Archivos del juego:** no se incluyen en este repositorio.

## Relación con el roadmap
- Lo hecho aquí no sigue exactamente las fases de `ROADMAP.md`: se trabajó sobre los archivos del juego (texturas y modelos) y sobre un addon de ReShade con DLSS, no con una DLL proxy por draw-call.
- Para DMC5 (fase única con DLSS 5 del SDK, bloqueada según `dmc5/README.md`), el camino de NGX que funciona en DMC4 podría servir como referencia, pero hay que validarlo: no es DLSS 5 ni el mismo juego.

## Próximo paso: capturas en el menú Theater (pendiente, no hecho)
Idea del usuario (2026-11-28): en el menú Theater se eligen cinemáticas y se visten los personajes. Sirve para hacer una comparación limpia, con escenas con muchas caras y ropa visible. **No se ha comprobado la ruta exacta del menú** (lo indica el usuario; hay que confirmarla en el juego).

Qué capturar, mismas escenas y mismo encuadre en cada caso:
1. **Original:** texturas originales, DLSS 5 apagado (F7 o `Enabled=0`).
2. **Mejorado sin DLSS:** texturas subidas, DLSS 5 apagado. Muestra solo el efecto de las texturas.
3. **Mejorado con DLSS:** texturas subidas, DLSS 5 encendido con los valores que se elijan.

Criterios:
- Escenas con primer plano de caras y ropa visible (Nero, Dante, Kyrie, Trish).
- Misma hora de captura y misma cámara en los tres casos.
- Antes de publicar: revisar que cada captura sea del juego y no de un menú (la sesión de dataset tenía 99 de ellas por accidente, ya borradas).

Notas:
- Capturas de pantalla del juego: no incluir archivos del juego, solo imágenes sueltas.
- DLSS con vectores de movimiento: en una cinemática hay cámara en movimiento; la comparación fija es más clara si la escena está pausada o es estática.
- El PC tiene que estar frío antes de empezar (CPU 85 °C y GPU 81 °C con el juego abierto en la última medición).

## Actualización (2026-11-29, antes de apagar)

### Hecho esta noche
- **Escenarios:** 85 archivos de `rom/room/` reescalados (BM de 512 y 1024 px, ×2 con Nomos). Subidas 1.888 de 3.765 texturas de color. Verificados: los 85 archivos se leen bien. Pesan 5,00 GB (antes 3,57 GB). Originales en `captures/dmc4/escenarios/respaldo_room/`.
- **Salto de efectos:** las texturas `effect` se devolvieron a su original en los 31 archivos de enemigos (1.228 entradas) y se filtraron en escenarios (ruta completa, no solo el nombre). Sangre `pl004_blood` devuelta a original.
- **Filtro de escenarios:** se saltan efectos, sangre, luces, fuego, humo, máscaras, destellos, sombras y sprites. st000 (Ópera) no se toca.

### Pendiente, por prioridad
1. **Piel y cara de ancianos (p. ej. el "papa" / cura):** queremos subir las texturas de piel y cara de ese personaje, por sus arrugas. Falta identificar el archivo y la textura (buscar el nombre del personaje en los `.arc` de `enemy/` y `player/`). No se ha hecho.
2. **Cuerpos de Dante, Vergil y Lady** (en `costume/`, no en `player/`).
3. **Jefes:** unas 67 texturas grandes (2048 y 4096) y unas 200 pequeñas sin subir en `enemy/`.
4. **Iconos de Xbox** que quedan (pantalla de controles y algunos tutoriales).

### Problemas abiertos
- **Vídeos de compra de Devil Bringer / Yamato:** salen con barra de colores. Sospecha: botones en `gui/common/common_eng.arc`. Sin confirmar.
- **Sangre y fuego del jefe:** devueltos a original, pero **no comprobado en partida**.
- **Cara oscura con DLSS:** valores por defecto (amplificación 1, tono 1). Sin resolver.
- **Servidor de DLSS fuera del juego:** falla de forma intermitente ("sin D3D12"). Causa probable: el programa de prueba usa los mismos nombres de memoria compartida y eventos que el juego, así que choca con el servidor en marcha. **Nunca ejecutar pruebas con el juego abierto.** Una prueba (la de las 20:27) tumbó el servidor del juego.
- **Guardado:** "Cargar" lleva al inicio. Causa sin determinar.
- **Partida nueva:** no se pudo empezar desde el menú principal.
- **Revólver (`wp000`):** el "cubo" del tambor se confirmó como parte del diseño original, no un error.

### Cosas a tener en cuenta
- **Temperatura:** la GPU puede llegar a 115 °C. El script `noche.py` tiene freno (pausa a 78 °C) y parada de emergencia (92 °C GPU, 95 °C CPU).
- **Límite de potencia de la GPU:** para trabajar más fresca, `sudo nvidia-smi -pl 45` (o 55). Hay que hacerlo a mano, no tengo permiso. Se pierde al reiniciar.
- **Perfil de energía:** quedó en **balanced** tras la noche. Volver a **performance** para jugar: `powerprofilesctl set performance`.
- **Restaurar originales:** enemigos desde `enemigos/respaldo_enemy/`, escenarios desde `escenarios/respaldo_room/`, jugadores desde `personajes/respaldo_player_pre/` y `modelos/respaldo_arc/`. Con el juego cerrado.

### Galería y Theater (idea del usuario, sin hacer)
- Capturas fijas de cinemáticas con y sin DLSS, y con y sin texturas subidas. Menú Theater pendiente de confirmar.

### Anciano (pl002, en enemy/em029.arc) — hecho esta noche
- Cara `pl002_face_BM`: 2048 → 4096 px. Piel del cuerpo `pl002_alb_BM`: 1024×2048 → 2048×4096.
- La cara ya había recibido una pasada de IA (1024 → 2048), así que esta es una segunda pasada sobre la versión ya mejorada. Revisar en partida si aparecen artefactos.
- Respaldo del archivo previo: `captures/dmc4/enemigos/respaldo_pre_papa/em029.arc`.
- Pendiente: la barba (`pl002_hige_BM`, 1024) y el pelo (`pl002_hair_BM`, 1024) siguen en 1024.
- Script: `enemigos/papa.py`. No se ha comprobado en partida.

## Actualización (2026-11-30)

### Hecho
- **Texturas grandes (`texturas/grande.py`):** 231 texturas de color que en el original medían 2048 px pasan a 4096 px en enemigos, jefes, los 5 jugadores y los 16 trajes de `player/costume/`. Las de 4096 originales se quedan igual. Respaldo previo en `captures/dmc4/respaldo_pre_2048/`. Dos archivos fallaron por falta de VRAM con 3 procesos a la vez y se repitieron después sin errores.
- **Barba y pelo del anciano (`pl002`):** ya estaban subidos por el pipeline de enemigos; la nota anterior que decía que seguían en 1024 era incorrecta.
- **Capas para comparar (`comparacion/capas.py`):** la versión IA está guardada en `captures/dmc4/capas/ia/` (8,1 GB) y el juego cambia entre original e IA con enlaces simbólicos. **Ahora mismo está activa la capa IA.**
- **Prueba por capas en el Story Theater (`comparacion/grabar_theater.py`):** prólogo capturado en los mismos 8 segundos con las 4 capas. Capturas y cuadrículas en `captures/dmc4/comparacion/prologo/`.
- **Efectos:** encontrado el valor que recortaba el fuego del jefe. El `ean` guarda cada cuadro del atlas en píxeles (`u16 x,y,w,h`); al duplicar la textura hay que multiplicar ×2 esos valores. Validado en 926 de 940 `ean`. Sin aplicar todavía.

### Resultado de la prueba
- **DLSS es lo que más cambia en las cinemáticas:** piel con poros y pecas, más volumen.
- **Las texturas IA casi no cambian las cinemáticas** (diferencia media de 1 a 2 sobre 255), porque las cinemáticas usan sus propios archivos en `rom/demo/` (462 `.arc`, 13 GB), que no se han tocado.

### Siguiente
1. Reescalar `rom/demo/` (cinemáticas) con el mismo criterio. Medir antes el tamaño, porque son 13 GB.
2. Herramienta para subir efectos con el arreglo del `ean` y probarla en un archivo.
3. Medir el pico de memoria del proceso en una pelea con las texturas de 4096.

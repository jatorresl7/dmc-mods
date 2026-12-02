# Materiales del escenario (DMC4 SE, jungla st300)

Cómo se obtuvo: F12 en el addon (`dlss5_live`) vuelca, por pixel shader, la textura enlazada en t0..t7 con su huella
(FNV-1a de mip0). `herramientas/texturas/indice2.py` indexa los .arc (formatos .tex: 0x13 DXT1, 0x17 DXT5,
0x19 BC4 = DXGI 80, 0x1f BC5 = DXGI 84) y `tabla_materiales.py` cruza huella+tamaño con el índice.
Fuente de esta tabla: `fotograma_0017321.txt`.

## Ranuras de los shaders de escenario (ej. d1be4601, roca con musgo)
| ranura | nombre en el shader | qué es |
|---|---|---|
| t0 | tLightMaskMap | búfer 1920x1080 con la luz/sombra ya calculadas (pasada previa) |
| t1 | tNormalMap | `_NM` (BC5) |
| t2 | tAlbedoMap | `_BM` (DXT1) |
| t3 | tGlobalEnvMap | cubemap de reflejo (huella 9f3add6e, sin nombre) |
| t4 | tSpecularMap | `_MM` (BC4, un canal: intensidad especular) |

Ojo: el juego no desenlaza ranuras altas; una textura en t2..t5 puede ser un resto de otro dibujo. Mirar siempre las
ranuras declaradas en el .asm del shader.

## Qué pinta cada shader (comprobado pintándolos en vivo)
| shader | qué es en pantalla | texturas |
|---|---|---|
| 2245a36a | paredes/acantilados de fondo | w00_NM (t0), w00_BM (t1) — shader sin búfer de luz |
| d1be4601 | roca grande con musgo, tronco | w04_NM/BM/MM, treeskin01_NM/BM/MM |
| 75e3de82 | rocas cercanas al camino | w00_NM/BM, gake03_NM/BM |
| 03b1a452 | arco de las ruinas | wb00_NM/BM/MM |
| 51a84e59 | suelo de tierra y musgo | g00/g01/g001_BM, treeskin00_BM |
| 72210656 | camino | g00_BM, g001_AM |
| a9723028, caef0ce4 | raíces, troncos de palmera | skin00_BM |
| b5c5622d, e2feb3cb, a5d4c563, 37986393 | hierba, hojas, plantas (_NUKI = recorte alfa) | kusa, grass, leaf, banana, sida |
| ec5cef45, 0ed5bd70 | Nero (cuerpo, pelo) | pl000_*_NM/BM |

## Hallazgo
`w04_MM` está casi negro (media 3/255): el juego trata la roca como mate total. No hay rugosidad ni AO en las
texturas originales; hay que generarlas.

## Fase 3: rugosidad, AO y relieve (2026-12-01) — funciona
Prueba en la jungla, todo calculado dentro del shader (sin texturas nuevas). El usuario lo aprobó: cambios sutiles
que dan vida, como DLSS 5 en la piel. Instalar: `herramientas/shaders/instalar_vivo.sh [MODO]` (compila y copia a
`~/captures/dmc4/dual/vivo/`; el addon los carga al arrancar o con F9; **F4 = original / nuevo**).

| shader | qué pinta | archivo | qué hace |
|---|---|---|---|
| 2245a36a | pared gigante de fondo y rocas grandes | `roca_fondo_2245a36a.hlsl` | sol de los SH, AO de cavidad, brillo GGX débil; fuerza según la niebla (cerca ×1, lejos ×2 y niebla ×0.75) |
| d1be4601, 03b1a452 | roca con musgo, troncos, arco de ruinas | `roca_rugosidad_ao.hlsl` | lo mismo + relieve dentro de la sombra (antes color plano) + reflejo según rugosidad |
| 51a84e59, caef0ce4, 72210656 | suelo, troncos de palmera, camino | `suelo_hojas.hlsl` (VARIANTE 1/3) | sin mapa de normales: normal fabricada de la luminancia del color (marco tangente por derivadas) |
| ba7b8905 | plantas, bananos | `suelo_hojas.hlsl` (VARIANTE 2) | sol con más contraste + luz transmitida a contraluz |
| a5d4c563 | hojas (SH, sin sombra) | `hojas_a5d4c563.hlsl` | igual que ba7b8905 |
| 37986393 | copas de árboles | `copas_37986393.hlsl` | luz horneada en el vértice: oclusión completa, AO de textura, refuerzo de sol muy suave |

Método común: el juego solo ilumina con armónicos esféricos (luz suave) + máscara de sombra, por eso todo se ve
plano. Se separa el sol de la banda 1 de los SH y se sustituye su parte suave por un coseno recortado con la misma
energía media (Sloan 2008; Ramamoorthi y Hanrahan 2001): `E = L + I·(max(N·d,0) − (N·d)/2 − 1/4)`, `I = 2·(E1·d)`.

### Reglas aprendidas (medir con `ReShade.log`/capturas, no a ojo)
- **Comparar con F4** (mismo fotograma, sin mover cámara) y medir con **DLSS activo** (`*_on.bmp`): media, desviación,
  % de píxeles ≥250 (quemados) y ≤8 (negros). DLSS 5 realza encima: lo que sin DLSS se ve bien puede quemarse.
- Los realces solo aclaran donde queda margen (`max(d,0)·(1−lum)`); oscurecer es libre pero limitado de cerca.
- En el suelo hay que restar el término del sol con la normal geométrica, si no todo lo que mira al sol se aclara.
- La fuerza que sirve para atravesar la niebla de lejos aplasta a negro de cerca: escalar con la niebla del punto.
- El menú de pausa se abre a veces y estropea comparaciones; dos capturas seguidas idénticas pueden ser una pausa.

### Pendiente
- 75e3de82 (rocas cercanas al camino), luego Nero (ec5cef45; usar su `_MM`, dejar la piel casi como Capcom por DLSS 5).
- Comprobar de nuevo la pared lejana con la fuerza por niebla; la roca cercana queda un 6 % más oscura.
- Verificar MODO 0 = original en suelo y hojas (intentos fallidos por pausa/viento; la traducción del suelo se revisó a mano).
- Castillo (mármol): repetir F12 → `tabla_materiales.py` allí.
- Versión buena: mapas de AO/rugosidad generados por textura en vez de calcularlos en el shader.

## Fase 4: texturas de material propias (2026-12-02) — la cadena funciona
Idea: que el material salga de datos y no de código. Una textura extra por cada textura de color del juego.
1. **Generar**: `herramientas/materiales/generar_ra.py <arc> <nombre_base> ~/captures/dmc4/dual/materiales`
   escribe `<huella>.ra` (huella = FNV del mip0 del `_BM`, la misma del addon). Canales: R rugosidad, G AO, B altura,
   A = 1. Altura integrada del `_NM` (Frankot-Chellappa por FFT; el `_NM` es BC5 **SNORM** con valores 0..1 centrados
   en 0,498); AO = cuánto está cada punto por debajo de su entorno a dos escalas. Sin `_NM`: altura de la luminancia.
2. **Enlazar**: el addon carga `materiales/*.ra` al arrancar y con F9; antes de cada dibujo de un shader propio busca
   en t0..t4 una textura de color con material y pone el suyo en **t8** (si no hay: 1x1 con A = 0).
3. **Leer**: el shader declara `Texture2D tMaterial : register(t8)`; si `A > 0.5` usa su AO/rugosidad, si no, calcula
   como antes. MODO 3 = diagnóstico (verde = material enlazado).
Probado con `st300-t-w00` (pared de fondo, 2245a36a): verde en el diagnóstico y AO real en la versión normal.
**Estado (2026-12-02):** 124 materiales generados (jungla `room/st300.arc` + Nero `demo/player/pl000_demo*.arc`,
316 MB). 11 shaders leen t8: pared 2245a36a, roca d1be4601, arco 03b1a452, rocas del camino 75e3de82, suelo
51a84e59/caef0ce4, camino 72210656, plantas ba7b8905, hojas a5d4c563, copas 37986393 y **Nero ec5cef45**
(`roca_rugosidad_ao.hlsl` con `#define NERO`: sin brillo añadido, reflejo de Capcom; piel/pelo con AO mínimo 0,8).
Medido con DLSS en la jungla: brillo −2,5 %, quemados 2,34 % → 2,67 %, negros 3,7 % → 4,8 %.
Ajustes que hicieron falta: AO solo en cavidades reales (percentil 60; si no, baja el brillo general un 5 %);
contraluz de hojas y relieve del suelo solo aclaran con margen.

**Siguiente:**
1. ~~Carga bajo demanda~~ **hecho**: al arrancar/F9 el addon solo lista los `.ra`; carga cada material cuando el juego
   crea su textura (o en el primer dibujo si la huella llega tarde) y lo libera al destruirse la última textura con esa
   huella (`destroy_resource`). En la jungla: 113 de 124 cargados. Falta generar por escenario: >10 GB para todo el
   juego y quedan 23 GB en disco.
2. Castillo (mármol): F12 allí, `tabla_materiales.py`, traducir sus familias de shader y generar su `.arc`.
3. Las texturas de Nero salen de `demo/player/pl000_demo*.arc` (no de `player/uPlayerNero.arc`, que solo trae armas).

### Segunda zona de la jungla (st301) y resto de zonas (2026-12-02)
Cada zona de la jungla (`room/st300.arc` … `st309.arc`) trae sus propias texturas y a veces otras familias de shader.
- Familias que comparten código con las ya hechas (solo se añade la huella en `instalar_vivo.sh`): plantas
  11b459f0/2ed66d0b/fc441944, suelo b13e4f61, copas d3615ad7, enemigos 2f6944ab (como Nero).
- Familia nueva con **luz dinámica puntual** (CBDynamicLighting + Blinn-Phong): `roca_luzdin_b7f506a7.hlsl`
  - b7f506a7: paredes y centro del camino (con mapa de normales).
  - a7ad756f (`#define SIN_NM`): franjas de suelo; relieve con la altura del material.
  - a9afb85c (`#define CAPA`): suelo de hojas secas con recorte (máscara en t2).
  En zona nublada casi todo está en sombra: el oscurecimiento del relieve va al 35 % y el AO al 70 %.
  Medido con DLSS: brillo −3,5 %, negros 1,2 % → 1,8 %, contraste +3 %.
- Materiales generados para st300–st309 + Nero: 518 archivos, 1,1 GB.
- Pendientes vistos en st301 sin traducir: 0e8a554b (suelo con reflejo, distinto de a7ad756f), 07b14de8, 548a245b
  (enemigo con ThinMap).
- Para encontrar qué pinta un shader: copiar `prueba_color` compilado (magenta.dxbc…) como `vivo/<huella>.dxbc` + F9.

## Inventario de shaders del juego (2026-12-02)
Fuente: volcado DXVK de la Fase 0 (`~/captures/dmc4/shaders/volcado/`, 510 pixel shaders de muchas escenas) + volcado
del addon. La huella FNV-64 del `.dxbc` de DXVK es la misma que calcula el addon (comprobado: 196 en común).
`disasm.exe` recibe una **carpeta** (`disasm.exe <carpeta>`), no un archivo. `shaders/familias.py` agrupa por código.
- 513 shaders: 156 no pintan material (sombra, posproceso, UI, efectos); **328 de material**.
- Con código idéntico a una familia hecha se instalan sin jugar: 27 instalados ahora.
- Por estructura (texturas + bloques de constantes) hay **53 familias**; las grandes:
  Albedo solo (37), LightMask+Albedo (33), LightMask+NM+Albedo+Env+Spec (30), igual con luz dinámica (26),
  LightMask+Albedo con luz dinámica (23), NM+Albedo+Env+Spec con/sin luz dinámica (17/15), con tLightMap (15) …
- Materiales de todo el juego generados con `materiales/lote_todo.py` (salta efectos y los ya hechos).
- Siguiente idea: traductor automático asm → HLSL (los shaders son ps_4_0 sencillos) que inserte AO del material y
  relieve detectando dónde se evalúan los SH (`dp4 … cb7[2..4]`), para cubrir las 53 familias sin traducir a mano.

## Traductor automático (2026-12-02) — todo el juego
`shaders/traductor.py` convierte el ensamblador ps_4_0 de cada shader en HLSL literal (registros r0..rN como float4,
comparaciones como máscaras de bits, igual que la GPU). Verificado: al recompilar sale el mismo código salvo orden de
factores y agrupación (6 de 6 shaders conocidos). Con `#define MEJORA` inyecta antes de la salida, detectando los
puntos fijos del motor: color (`sample` del tAlbedoMap), normal de los SH (`dp4 _, cbAMB[2], rN`), sombra
(`cb0[15].w`), niebla (`min … cbFOG[2].w` + `max … 0`) y salida (`mul o0.xyz, rC, cbHDR[0].x`):
k = AO del material × relieve del sol (respecto a la normal de la geometría, con margen y sombra), k ∈ [0,6; 1,3],
aplicado solo a la parte sin niebla: `c + (k−1)·(c − f·colorNiebla)`.
`shaders/auto.py` traduce y compila todos los shaders de material sin versión a mano: **323 instalados, 0 errores**,
7 sin ganchos (quedan como Capcom). Total en `vivo/`: 350. HLSL generado en `~/captures/dmc4/shaders/auto/`.
Sin probar todavía en escenarios fuera de la jungla.

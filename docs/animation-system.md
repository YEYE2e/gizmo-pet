# Sistema de animación y exportación

## 1. Arquitectura

```
src/gizmo/
  config.py       # paleta, tamaños, FPS, duraciones, amplitudes, variantes y rutas
  raster.py       # lienzo indexado, máscaras duras, outlines, composición sin AA
  renderer.py     # Pose + GizmoRenderer: componentes, ojos, boca, pelaje, portátil
  animation.py    # curvas, líneas temporales 30 FPS, poses por estado, frames nativos
scripts/
  build.py        # pipeline reproducible (palette → prototypes → base → animations → package → preview → hashes)
  validate.py     # validación de contrato, assets, transparencia, paleta, FPS, bucles, reproducibilidad
  preview_server.py
  qa_preview.js   # QA opcional con Playwright (capturas + comprobaciones de UI)
  state_contact_sheet.py  # hoja visual de los 10 estados a partir de frames reales
```

Cada fotograma es una función pura `pose = pose_for(state, t)` que devuelve un `Pose` (cabeza, orejas, párpados, mirada, cejas, boca, brazos, manos, patas, portátil, respiración…). `GizmoRenderer.render(pose)` dibuja el personaje base por componentes; **no hay un personaje distinto por fotograma**. Las orejas se rotan de forma independiente, la cabeza se rota/desplaza como grupo y el brazo/antebrazo/mano se dibuja con cinemática de pose. Los frames nativos usan las mismas funciones de pose con poses sostenidas (Codex/HD 8×9) o el clip 30 FPS completo (bundle Orca ancho).

## 2. Línea temporal 30 FPS

- `TIMELINE_FPS = 30`, `FRAME_MS = 1000 / 30 = 33.333… ms`.
- Cada clip dura `CLIP_DURATION_S[estado]` segundos y se cuantiza a `N = round(duración × 30)` fotogramas.
- Los clips son bucles: el fotograma `N−1` está a un paso (`33.33 ms`) del fotograma `0`; las curvas periódicas y las ventanas de evento empiezan y terminan en 0 para que el salto de bucle sea continuo.
- Curvas disponibles en `animation.py`: `smoothstep`, `smootherstep`, `bump` (pulso 0→1→0), `window` (ataque–sostén–liberación), `blink_closure`/`eye_open` (parpadeo natural), interpolación lineal de manos/objetivos. Los eventos (parpadeos, miradas, orejas, saltos) están definidos por tiempos en segundos.
- Renderizado **30 FPS reales** en `animations/frames` (732 PNG 192×208), APNG, WebP animado y GIF de preview.

### Clips 30 FPS

| Estado | Duración | Frames | Contenido |
|---|---:|---:|---|
| `idle` | 5.000 s | 150 | Dos respiraciones suaves, parpadeos a 1.22 s y 3.04 s, miradas derecha/izquierda, microinclinación de cabeza, flicks de oreja |
| `running` (Working) | 2.400 s | 72 | Sentado tras portátil, tecleo alternado de manos (periodo 0.6 s), mirada abajo, cejas concentradas, parpadeos, orejas alerta, cursor y código en pantalla |
| `waiting` | 3.000 s | 90 | Cabeza inclinada 4°, oreja derecha levantada 13°, otra oreja relajada, mano izquierda en el pecho, boca pequeña de curiosidad, miradas y parpadeos |
| `review` (Success) | 2.000 s | 60 | Anticipación, salto de 4.4 px lógicos, brazos arriba con manos abiertas, sonrisa abierta con colmillos y lengua, orejas animadas, aterrizaje y regreso natural |
| `failed` | 2.400 s | 72 | Orejas caídas, cabeza baja, mirada al suelo, boca triste, brazos caídos, parpadeo lento y recuperación gradual |
| `sleeping` | 6.000 s | 180 | Ojos cerrados, dos respiraciones lentas de 3 s, cabeza apoyada, manos sobre vientre, microtwitch de orejas |
| `waving` | 1.200 s | 36 | Brazo derecho levantado, dos oscilaciones de saludo, sonrisa y rubor |
| `jumping` | 0.800 s | 24 | Anticipación, impulso hasta 4.6 px lógicos, pico, aterrizaje y asentamiento; patas recogidas y brazos arriba |
| `running-right` | 0.800 s | 24 | Dos pasos rápidos, brazos oscilantes, inclinación y mirada a la derecha, boca feliz |
| `running-left` | 0.800 s | 24 | Espejo horizontal exacto de `running-right` (verificado píxel a píxel) |

Total: **732 fotogramas únicos** renderizados a 96×104 y exportados a 192×208.

## 3. Tres bundles nativos

### A. Bundle Orca 1.4.312 a 30 FPS reales (`dist/gizmo-orca-30fps.codex-pet`)

Orca 1.4.312 deriva `columns = sheetWidth / frame.width` y `rows = sheetHeight / frame.height`, acepta `frames` hasta 512 y `row` hasta 256. Gizmo usa una hoja **14400×936** (150 columnas × 9 filas de celdas **96×104**), WebP lossless, con cada clip 30 FPS completo en su fila:

| Fila | Estado | Frames | `frameDurationsMs` | Total | ¿Orca lo reproduce? |
|---:|---|---:|---|---:|---|
| 0 | `idle` | 150 | 33/33/34 repetido | 5000 ms | Sí, en reposo |
| 1 | `running-right` | 24 | 33/33/34 ×8 | 800 ms | Sí, al arrastrar a la derecha |
| 2 | `running-left` | 24 | 33/33/34 ×8 | 800 ms | Sí, al arrastrar a la izquierda |
| 3 | `waving` | 36 | 33/33/34 ×12 | 1200 ms | **No** (fila válida para Codex) |
| 4 | `jumping` | 24 | 33/33/34 ×8 | 800 ms | Sí, al pasar el cursor (hover) |
| 5 | `failed` | 72 | 33/33/34 ×24 | 2400 ms | **No** (fila válida para Codex) |
| 6 | `waiting` | 90 | 33/33/34 ×30 | 3000 ms | Sí, máxima prioridad si un agente espera |
| 7 | `running` | 72 | 33/33/34 ×24 | 2400 ms | Sí, mientras un agente trabaja |
| 8 | `review` | 60 | 33/33/34 ×20 | 2000 ms | Sí, agente terminado sin reconocer |

- `fps: 30`, `frame: {width: 96, height: 104}`, `defaultAnimation: idle`.
- `sheetWidth = 14400 ≤ 16383` (máximo WebP), `sheetHeight = 936`, archivo ≈ 86–88 KB lossless (≈51,6 MB decodificado una vez).
- Para cada fila se usa 33/33/34 ms: 100 ms cada 3 fotogramas = **30.000 FPS exactos** de media, con todos los fotogramas. Las paradas CSS `step-end` por porcentaje (150 paradas máx.) no colapsan.
- `sleeping` no está en la hoja nativa (no existe en el contrato nativo 8×9 de ningún bundle ni lo selecciona Orca); está en los clips 30 FPS y en la preview.
- Este bundle es específico de Orca; **no** cumple el contrato Codex 8×9 y no se pasa por `calm-pet-designer` (se valida contra las reglas reales del importador de Orca).

### B. Bundle estándar Codex 8×9 (`dist/gizmo.codex-pet`)

- Celdas 192×208, hoja 1536×1872, 8 columnas × 9 filas, WebP lossless, `fps: 8` como valor de reserva.
- Cada fila usa 4–8 poses clave derivadas de los clips 30 FPS con holds (`frameDurationsMs`); los estados calmados (`idle`, `waiting`, `review`) usan poses corporales sostenidas con pequeños cambios de mirada/parpadeo/orejas.
- Duraciones nativas por estado: idle 5000 ms (8 poses), running 2400 ms (8), waiting 3000 ms (6), review 2000 ms (6), failed 2400 ms (8), waving 900 ms (4), jumping 800 ms (8), running-right/left 800 ms (8).
- Compatible con Codex y con Orca en el formato 8×9. Pasa `calm-pet-designer --codex` con 0 fallos y 0 avisos.

### C. Bundle HD 8×9 (`dist/gizmo-hd.codex-pet`)

- Mismas poses clave que el estándar en celdas 384×416 (hoja 3072×3744), exactamente ×2 nearest-neighbour de la hoja estándar.
- Pensado para Orca a tamaño 208/104 en formato 8×9; pasa `calm-pet-designer` con 0 fallos y 0 avisos.

## 4. Exportaciones fluidas 30 FPS

- `dist/gizmo-all-30fps.png` — APNG **todo-en-uno** con los 10 estados concatenados (idle 150 + running 72 + waiting 90 + review 60 + failed 72 + sleeping 180 + waving 36 + jumping 24 + running-right 24 + running-left 24 = **732 frames**, **24.400 ms**, 30.000 FPS, 192×208). Pensado para el diálogo **Pet image / Upload your own…** de Orca, que solo acepta un archivo de imagen; al ser una imagen única repite la secuencia completa en bucle sin reaccionar a estados.
- `dist/gizmo-all-30fps.webp` — mismo bucle todo-en-uno en WebP animado lossless; `dist/gizmo-all-30fps.gif` — respaldo GIF transparente (holds fusionados, duración total 24.400 ms).
- `dist/COMO-IMPORTAR.txt` — chuleta en español con las tres vías: imagen única todo-en-uno, bundle Orca reactivo 30 FPS y bundle Codex 8×9.
- `dist/gizmo-idle-30fps.png` — APNG de idle (150 frames, 5000 ms, 192×208).
- `dist/gizmo-idle-30fps.webp` — WebP animado lossless de idle (150 frames, 5000 ms, 192×208).
- `animations/apng/<estado>.png` y `animations/webp/<estado>.webp` — los 10 estados.
- `animations/gif/<estado>.gif` — GIF transparente de previsualización por estado (192×208). GIF usa retardos en centisegundos 3/3/4 cs y Pillow fusiona fotogramas idénticos consecutivos conservando la duración; no se usa como entregable de 30 FPS exactos.
- `dist/gizmo-preview.gif` — GIF de presentación 460×500 con fondo oscuro, rejilla decorativa y rótulo, generado con el clip 30 FPS de idle (150 frames), para README/demostración.
- `animations/frames/<estado>/frame_NNN.png` — todos los fotogramas individuales a 192×208.
- `dist/gizmo-spritesheet.png`, `dist/gizmo-spritesheet-hd.png`, `dist/gizmo-spritesheet-orca-30fps.png` — hojas útiles para inspección.

**FPS exactos:** APNG y WebP animado usan retardos **33, 33, 34 ms** en ciclo (100 ms cada 3 frames = **30.000 FPS de media**). Para conservar el número exacto de frames:
- APNG alterna `disposal` 0/1 para impedir que el escritor de Pillow fusione frames idénticos.
- El WebP animado se escribe con un contenedor RIFF propio (`VP8X` + `ANIM` + un `ANMF` lossless por frame, sin blending) porque el encoder de libwebp fusiona frames idénticos.
- La preview reproduce el timeline a `1 / fps` exactos con `requestAnimationFrame` y permite ajustar la velocidad de 1 a 60 FPS.

## 5. Ajustar el diseño sin redibujar fotogramas

Todo se centraliza en `src/gizmo/config.py`:

- `PALETTE_HEX` / `RAMPS`: 51 colores y rampas.
- `LOGICAL_SIZE`, `EXPORT_SCALE`, `HD_SCALE`, `TIMELINE_FPS`: resolución y tiempo.
- `ORCA_WIDE_CELL`, `ORCA_WIDE_TRIM_TOP`, `ORCA_WIDE_FPS`, `ORCA_WIDE_MAX_FRAMES`: bundle Orca 30 FPS.
- `CLIP_DURATION_S`: duración de cada clip 30 FPS.
- `NATIVE_ROW_FRAMES`: tiempos/duraciones de las poses nativas 8×9.
- `VARIANTS` y `SELECTED_VARIANT`: proporciones de los prototipos y variante activa.
- `AMPLITUDES`: respiración, inclinaciones, orejas, saltos, parpadeo y mirada.
- `PATHS`: rutas de salida.

Los tiempos y curvas de cada estado están en `src/gizmo/animation.py` (`pose_idle`, `pose_running`, `pose_waiting`, …), y el dibujo de cada componente en `src/gizmo/renderer.py`. Tras cualquier cambio:

```bash
python scripts/build.py all
python scripts/validate.py
```

Para iterar rápido: `python scripts/build.py base`, `python scripts/build.py prototypes` o `python scripts/build.py animations`.

## 6. Comandos reproducibles

```bash
python scripts/build.py all          # construye todo desde cero (~2 min)
python scripts/build.py palette      # paleta y muestras
python scripts/build.py prototypes   # A/B/C + hoja comparativa
python scripts/build.py base         # personaje base + capas editables
python scripts/build.py animations   # frames, APNG, WebP, GIF y tiras de preview
python scripts/build.py package      # bundles Orca 30 FPS + Codex + HD, imagen todo-en-uno, COMO-IMPORTAR.txt y artefactos dist
python scripts/build.py preview      # data.js y assets de la preview
python scripts/build.py hashes       # instantánea de hashes de artefactos
python scripts/state_contact_sheet.py  # hoja docs/state-contact-sheet.png
python scripts/validate.py           # validación completa + informe
python scripts/preview_server.py     # http://127.0.0.1:8765/preview/
```

`build.py all` reutiliza en memoria los clips lógicos ya renderizados para empaquetar el bundle Orca sin volver a renderizar 732 fotogramas; `build.py package` por separado reutiliza los PNG exportados de `animations/frames` (downscale nearest) para el mismo fin.

Dependencias: Python 3.10+ (probado en 3.14), Pillow y NumPy. No se requiere FFmpeg, ImageMagick, CairoSVG ni servicios externos para construir.

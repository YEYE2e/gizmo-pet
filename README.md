# Gizmo — mascota pixel art para Orca y Codex

Mascota de escritorio animada inspirada en **Gizmo**, el Mogwai de *Gremlins*, rediseñada a partir de las referencias aportadas: orejas enormes color durazno/rosado, pelaje marrón chocolate, mejillas y vientre crema esponjosos, grandes ojos marrón oscuro con brillos, nariz coral, manitas y patitas crema con deditos. Arte **pixel art 16-bit premium** generado al 100 % por código (Python + Pillow + NumPy), sin APIs de pago ni modelos de imagen externos.

![Gizmo idle 30 FPS](dist/gizmo-preview.gif)

<p align="center"><img src="assets/base/gizmo_base.png" width="192" height="208" alt="Gizmo personaje base"></p>

## Qué incluye

| Entregable | Ruta | Descripción |
|---|---|---|
| **Orca · Bundle reactivo 30 FPS (recomendado para Orca 1.4.312)** | [`dist/gizmo-orca-30fps.codex-pet/`](dist/gizmo-orca-30fps.codex-pet) | `pet.json` + `spritesheet.webp` lossless de **14400×936**: 150 columnas × 9 filas, celdas lógicas 96×104, **clips completos a 30 FPS** (idle 150 f, running 72 f, waiting 90 f, review 60 f, jumping 24 f, running-right/left 24 f, waving 36 f, failed 72 f), retardos 33/33/34 ms. Específico de Orca 1.4.312. |
| **Codex · Bundle estándar 8×9** | [`dist/gizmo.codex-pet/`](dist/gizmo.codex-pet) | `pet.json` + spritesheet 1536×1872, 8 columnas × 9 filas de celdas 192×208, WebP lossless. Contrato Codex; compatible con Orca. |
| **Orca/Codex · Bundle HD 8×9** | [`dist/gizmo-hd.codex-pet/`](dist/gizmo-hd.codex-pet) | Mismas poses clave que el estándar en celdas 384×416 (hoja 3072×3744), ×2 nearest. Para Orca a tamaño 208/104 si se prefiere el formato 8×9. |
| **Todo-en-uno 30 FPS para el diálogo «Pet image»** | [`dist/gizmo-all-30fps.png`](dist/gizmo-all-30fps.png), [`dist/gizmo-all-30fps.webp`](dist/gizmo-all-30fps.webp), [`dist/gizmo-all-30fps.gif`](dist/gizmo-all-30fps.gif) | **Una sola imagen animada** con los 10 estados en secuencia (732 fotogramas, 24.400 s, 30.000 FPS). Es la que funciona en **Pet → Choose pet → Upload your own…** (diálogo «Pick pet / Pet image»). APNG recomendado; WebP lossless y GIF de respaldo. |
| **Idle 30 FPS APNG** | [`dist/gizmo-idle-30fps.png`](dist/gizmo-idle-30fps.png) | 150 fotogramas, 5.000 s, 30.000 FPS efectivos, 192×208, alfa real. |
| **Idle 30 FPS WebP** | [`dist/gizmo-idle-30fps.webp`](dist/gizmo-idle-30fps.webp) | WebP animado lossless, 150 fotogramas, 30.000 FPS. |
| **Todos los estados 30 FPS** | [`animations/apng/`](animations/apng), [`animations/webp/`](animations/webp), [`animations/gif/`](animations/gif) | 10 estados: idle, running, waiting, review, failed, sleeping, waving, jumping, running-right, running-left. |
| **Fotogramas individuales** | [`animations/frames/`](animations/frames) | 732 PNG RGBA 192×208 (×2 nearest de 96×104). |
| **Spritesheets PNG** | [`dist/gizmo-spritesheet.png`](dist/gizmo-spritesheet.png), [`dist/gizmo-spritesheet-hd.png`](dist/gizmo-spritesheet-hd.png), [`dist/gizmo-spritesheet-orca-30fps.png`](dist/gizmo-spritesheet-orca-30fps.png) | Hojas nativas en PNG transparente. |
| **GIF de presentación** | [`dist/gizmo-preview.gif`](dist/gizmo-preview.gif) | 460×500, idle 30 FPS sobre fondo oscuro con rótulo. |
| **Prototipos A/B/C + comparativa** | [`prototypes/`](prototypes) | Tres PNG transparentes y [`comparison_sheet.png`](prototypes/comparison_sheet.png) con tamaño real y ampliado. |
| **Personaje base y capas editables** | [`assets/base/`](assets/base), [`assets/layers/`](assets/layers) | Base 96×104 / 192×208 / 384×416 y 13 capas independientes (lógicas y @2x) + `layers.json`. |
| **Paleta** | [`assets/palette/`](assets/palette) | `gizmo_palette.json` y `gizmo_palette.png` (51 colores sRGB). |
| **Previsualización local** | [`preview/`](preview) | HTML/CSS/JS sin CDN ni dependencias externas. |
| **Ayuda de importación** | [`dist/COMO-IMPORTAR.txt`](dist/COMO-IMPORTAR.txt) | Chuleta en español: diálogo «Pet image», bundle Orca reactivo y bundle Codex. |
| **Automatización** | [`scripts/`](scripts), [`src/gizmo/`](src/gizmo) | Construcción, validación, servidor de preview y QA Playwright opcional. |
| **Documentación** | [`docs/`](docs), [`PROGRESS.md`](PROGRESS.md) | Investigación del formato, dirección artística, sistema de animación, informe de validación y capturas. |

## Inicio rápido

Requisitos: Python 3.10+ (probado con 3.14), Pillow y NumPy. No hace falta FFmpeg, ImageMagick ni Node para construir la mascota.

```bash
# opcional: entorno virtual local
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install pillow numpy

python scripts/build.py all        # regenera todo desde cero (~2 min)
python scripts/validate.py         # validación completa + docs/validation-report.md
python scripts/preview_server.py   # abre http://127.0.0.1:8765/preview/
```

La construcción es determinista: se verificó con hashes SHA-256 en `docs/artifact-hashes.json` ejecutando la construcción completa dos veces.

## Importar en Orca (y tener animaciones de verdad)

Verificado contra **Orca 1.4.312** (commit `9e391d9`). No se modificó Orca ni se instaló la mascota en tu perfil.

> **Importante:** si el diálogo que se abre se titula **«Pick pet»** y tiene el filtro **«Pet image»**, ese es **Upload your own…**: solo acepta un archivo de imagen (PNG/APNG, WebP, GIF, JPG, SVG), no carpetas ni bundles. El importador reactivo es **«Import .codex-pet bundle…»**, que abre un selector de **carpeta** titulado **«Pick a .codex-pet bundle»**.

### Opción 1 · Si solo te aparece el diálogo «Pick pet / Pet image» (una sola imagen)

1. Abre **Settings → Experimental → Pet** y actívalo.
2. Menú **Pet → Choose pet → Upload your own…**.
3. Selecciona **`dist/gizmo-all-30fps.png`** (APNG recomendado; también `dist/gizmo-all-30fps.webp` o `.gif`).
4. Reinicia Orca si no aparece; elige **Gizmo** en **Pet → Choose pet**.

Ese archivo contiene **las 10 animaciones en una sola imagen**: idle 5 s → running 2.4 s → waiting 3 s → review 2 s → failed 2.4 s → sleeping 6 s → waving 1.2 s → jumping 0.8 s → running-right/left 0.8 s cada una, a 30 FPS (24.4 s en bucle). Se muestra y se mueve igual que `gizmo-idle-30fps.png`, que ya probaste. **Limitación real:** al ser una imagen única, Orca la reproduce siempre en bucle y **no cambia de animación según el estado de tus agentes**.

### Opción 2 · Mascota reactiva real en Orca (30 FPS por estado)

La reactividad solo se consigue con el **bundle**, mediante el otro elemento del menú (no el diálogo «Pet image»):

1. Abre **Settings → Experimental → Pet** y actívalo.
2. Menú **Pet → Choose pet → Import .codex-pet bundle…** (se abre «Pick a .codex-pet bundle», sin filtro de imágenes).
3. Selecciona la **carpeta** **`dist/gizmo-orca-30fps.codex-pet`** (o el `pet.json` dentro de ella).
4. **Cierra Orca por completo y vuelve a abrirlo** (no basta con recargar).
5. En **Pet → Choose pet**, elige **Gizmo 30 FPS**. Ajusta **Size**:
   - **210 px** ≈ escala 2.02× (recomendado).
   - **310 px** ≈ escala 2.98× (recomendado para pantalla grande).
6. Mueve a Gizmo arrastrándolo. En Orca 1.4.312 las animaciones que se seleccionan son:
   - `idle` (reposo), `running` (agente trabajando, Gizmo escribe en su portátil), `waiting` (agente bloqueado/esperando), `review` (agente terminado sin reconocer), `jumping` (hover), `running-right` / `running-left` (arrastre horizontal).
   - `waving` y `failed` existen en la hoja (las usa Codex) pero Orca 1.4.312 no las selecciona por estado.
   - `sleeping` no existe en el contrato nativo; está disponible en las exportaciones 30 FPS, en la imagen todo-en-uno y en la preview.

La misma chuleta está en [`dist/COMO-IMPORTAR.txt`](dist/COMO-IMPORTAR.txt).

### ¿Por qué el bundle de Orca lleva 150 columnas y no 8?

El contrato **Codex** exige 8 columnas × 9 filas × celdas 192×208. Pero el importador de **Orca 1.4.312** calcula `columns = sheetWidth / frame.width` y `rows = sheetHeight / frame.height`, y acepta hasta **512 fotogramas por animación** y `row` hasta 256 (`pet-bundle-sprite-metadata.ts` y `pet-bundle-manifest-schema.ts`). Aprovechando eso, `dist/gizmo-orca-30fps.codex-pet` empaqueta cada clip 30 FPS completo en una fila de hasta 150 marcos (14400×936, por debajo del máximo WebP de 16383 px y de los 64 MB), con `frame` 96×104, `fps` 30 y duraciones reales 33/33/34 ms. Así **Orca reproduce 30 FPS de verdad con cambio de estado**, sin modificar Orca. Es un bundle específico de Orca; para Codex sigue usando `dist/gizmo.codex-pet`.

Si prefieres el formato clásico 8×9 en Orca (poses clave con holds, 0–8 columnas), importa `dist/gizmo-hd.codex-pet` o `dist/gizmo.codex-pet`.

### Mascota 30 FPS como imagen única (opcional)

La imagen **todo-en-uno** `dist/gizmo-all-30fps.png` (APNG) es la recomendada para **Upload your own…** porque incluye todos los estados; `dist/gizmo-all-30fps.webp` y `.gif` son alternativas del mismo bucle. Si solo quieres idle continuo, usa `dist/gizmo-idle-30fps.png` / `.webp`. Limitaciones reales de esa vía:

- No cambia con los estados de los agentes: siempre repite la secuencia completa en bucle.
- Orca la dibuja con un `<img>` normal, sin `image-rendering: pixelated`; a tamaños no enteros puede suavizarse.
- No hay que confundirla con el bundle reactivo: son entregables distintos.
- En Codex no se instala una imagen única: usa el bundle 8×9 `dist/gizmo.codex-pet`.

## Importar en Codex

El bundle estándar cumple el contrato Codex de 8 columnas × 9 filas y celdas 192×208. No se copió nada a tu carpeta de Codex; si quieres instalarlo, ejecuta (sin sobrescribir una mascota existente):

```powershell
# Windows PowerShell
$dest = Join-Path ($env:CODEX_HOME ?? (Join-Path $HOME ".codex")) "pets/gizmo"
if (Test-Path $dest) { Write-Host "Ya existe: $dest" } else { New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null; Copy-Item -Recurse "dist/gizmo.codex-pet" $dest }
```

```bash
# macOS / Linux
dest="${CODEX_HOME:-$HOME/.codex}/pets/gizmo"
[ -e "$dest" ] && echo "ya existe: $dest" || { mkdir -p "$(dirname "$dest")" && cp -R dist/gizmo.codex-pet "$dest"; }
```

Después elige **Gizmo** en *Settings → Appearance → Pets* o con `/pet`. El bundle de Orca 30 FPS no cumple el contrato 8×9 de Codex; para Codex usa `dist/gizmo.codex-pet`.

## Previsualización local

```bash
python scripts/preview_server.py --port 8765 --no-open
# abre http://127.0.0.1:8765/preview/
```

La preview funciona sin servicios externos ni CDN. Incluye:

- **10 estados** seleccionables manualmente con descripción y duración.
- **Tres modos:** `30 FPS` (todos los fotogramas reales), `Nativo Orca 8×9` (holds de `pet.json`) y `Orca Corner` (simulación de la mascota anclada abajo a la derecha de una ventana Orca con su bob CSS de 4 px).
- **Reproducir / pausar**, anterior/siguiente fotograma, reinicio, timeline con scrubber y **FPS ajustable de 1 a 60**.
- **Tamaño de visualización** de 60 a 360 px con presets 60/104/180/208.
- **Fondo claro, oscuro o transparente** (cuadrícula de transparencia).
- **Inspector de fotograma**: estado, índice, tiempo, hold, origen, celda nativa, FPS efectivos, resolución y comportamiento en Orca.
- **Spritesheet nativo 8×9** con cuadrícula, etiquetas de fila, celda/fila activa y clic para saltar a una fila.
- **Tira de inspección** con muestra de fotogramas clicables y **comparación de escalas**.
- Overlays opcionales de cuadrícula de píxeles lógicos 96×104 y margen de seguridad.
- Atajos: `Espacio` play/pausa, `←`/`→` fotograma, `R` reiniciar.
- Parámetros de URL para capturas reproducibles: `?state=review&mode=native&paused=1&bg=light&size=208&grid=1`.

### QA con Playwright

`scripts/qa_preview.js` recorre estados, modos, controles, spritesheet, simulación Orca y carga de APNG/WebP/GIF en Chromium; guarda capturas y `qa-results.json` en `docs/screenshots/`. Requiere Playwright y un Chromium local:

```bash
NODE_PATH="<ruta>/node_modules" \
PLAYWRIGHT_CHROMIUM_EXECUTABLE="<ruta>/chrome.exe" \
node scripts/qa_preview.js
```

Evidencias: [`docs/screenshots/preview-idle-30fps.png`](docs/screenshots/preview-idle-30fps.png), [`preview-native-waiting.png`](docs/screenshots/preview-native-waiting.png), [`preview-running-30fps.png`](docs/screenshots/preview-running-30fps.png), [`preview-review-light.png`](docs/screenshots/preview-review-light.png), [`preview-scales.png`](docs/screenshots/preview-scales.png), [`preview-orca-corner.png`](docs/screenshots/preview-orca-corner.png).

## Animaciones

| Estado | Clip 30 FPS | Bundle Orca 30 FPS | Bundle Codex 8×9 | Comportamiento |
|---|---|---|---|---|
| `idle` | 150 f · 5.0 s | fila 0 · 150 f | fila 0 · 8 poses · 5000 ms | Respiración, parpadeos, miradas, orejas y cabeza |
| `running` | 72 f · 2.4 s | fila 7 · 72 f | fila 7 · 8 poses · 2400 ms | Gizmo sentado escribiendo en un portátil |
| `waiting` | 90 f · 3.0 s | fila 6 · 90 f | fila 6 · 6 poses · 3000 ms | Cabeza inclinada, una oreja arriba, mirada curiosa |
| `review` | 60 f · 2.0 s | fila 8 · 60 f | fila 8 · 6 poses · 2000 ms | Sonrisa, salto, brazos arriba y regreso |
| `failed` | 72 f · 2.4 s | fila 5 · 72 f | fila 5 · 8 poses · 2400 ms | Orejas caídas, mirada baja, recuperación gradual |
| `sleeping` | 180 f · 6.0 s | — | — | Ojos cerrados, respiración lenta (solo 30 FPS) |
| `waving` | 36 f · 1.2 s | fila 3 · 36 f | fila 3 · 4 poses · 900 ms | Saludo con la patita; Orca no lo selecciona |
| `jumping` | 24 f · 0.8 s | fila 4 · 24 f | fila 4 · 8 poses · 800 ms | Salto de hover (anticipación, impulso, ápice, aterrizaje) |
| `running-right` | 24 f · 0.8 s | fila 1 · 24 f | fila 1 · 8 poses · 800 ms | Trote al arrastrar a la derecha |
| `running-left` | 24 f · 0.8 s | fila 2 · 24 f | fila 2 · 8 poses · 800 ms | Espejo exacto de `running-right` |

Detalles completos del motor, curvas y formato en [`docs/animation-system.md`](docs/animation-system.md). FPS y limitaciones del formato en [`docs/format-research.md`](docs/format-research.md).

Hoja de los 10 estados con fotogramas reales exportados:

![Estados de Gizmo](docs/state-contact-sheet.png)

## Dirección artística

Tres prototipos con el mismo rig: **A clásico**, **B chibi** y **C premium pixel art** (seleccionado). La comparativa con vistas a 384×416 y a tamaño real 192×208 está en [`prototypes/comparison_sheet.png`](prototypes/comparison_sheet.png). El proceso de iteraciones visuales y las decisiones de paleta/componentes están en [`docs/art-direction.md`](docs/art-direction.md).

- 96×104 lógicas → 192×208 (×2) → 384×416 (×4), nearest-neighbour, RGBA, sRGB.
- 51 colores: pelaje chocolate (8), crema/blanco (7), durazno (6), rosa (5), iris marrón oscuro (7), pupilas (2), nariz/boca (4), portátil (11), contorno (1).
- Píxeles duros (sin semitransparencia), sin RGB residual en alfa 0, contorno selectivo y grupos de píxeles (pixel clusters).
- 13 capas editables: `body`, `legs`, `arms`, `ear_left`, `ear_right`, `head`, `eyes`, `pupils`, `eyelids`, `mouth`, `shadows`, `fur_details`, `laptop`.
- Capas en [`assets/layers/layers_contact_sheet.png`](assets/layers/layers_contact_sheet.png).

## Estructura del proyecto

```text
gizmo-pet/
├─ references/              # repositorio calm-pets clonado y referencias (no se empaquetan)
├─ assets/
│  ├─ base/                 # personaje base lógico, 192×208 y HD
│  ├─ layers/               # 13 capas PNG (96×104 y @2x), layers.json, hoja de capas
│  └─ palette/              # gizmo_palette.json + gizmo_palette.png
├─ prototypes/              # prototipos A/B/C + comparison_sheet.png
├─ src/gizmo/               # config.py, raster.py, renderer.py, animation.py
├─ animations/
│  ├─ frames/<estado>/      # 732 PNG 192×208
│  ├─ apng/                 # 10 APNG 30 FPS exactos
│  ├─ webp/                 # 10 WebP animados lossless 30 FPS exactos
│  └─ gif/                  # 10 GIF de previsualización
├─ scripts/                 # build.py, validate.py, preview_server.py, qa_preview.js, state_contact_sheet.py
├─ tests/                   # pruebas unittest
├─ preview/                 # app HTML/CSS/JS local + data.js + assets copiados
├─ docs/                    # investigación, arte, animación, validación, capturas, hashes
├─ dist/                    # bundles .codex-pet (Orca 30 FPS, Codex, HD), idle 30 FPS, preview GIF, hojas PNG
├─ README.md
└─ PROGRESS.md
```

## Pruebas y validación

```bash
python -m unittest discover -s tests -v   # pruebas automatizadas
python scripts/validate.py                 # validación integral + informe
```

`scripts/validate.py` comprueba, entre otras cosas:

- Contrato `pet.json` de Orca 1.4.312 (esquema, límites, claves prohibidas, rutas seguras, filas/duraciones, `frame` presente para reproducción por manifiesto).
- Geometría de las hojas: estándar 1536×1872 (8×9 de 192×208), HD 3072×3744 (8×9 de 384×416) y Orca 30 FPS 14400×936 (150×9 de 96×104), con cabecera WebP legible por Orca.
- Reglas exactas del importador de Orca para el bundle ancho (`columns = width/frame.width`, `rows = height/frame.height`, `frames ≤ columns`, duraciones = frames, `fps` 30, fila < rows), y que cada celda usada tiene margen ≥2 px, las no usadas son transparentes y no hay contaminación entre celdas.
- Transparencia real, alfa binario, ausencia de fondos accidentales y de RGB residual en píxeles transparentes.
- Paleta exacta en todos los sprites, frames, capas, prototipos y medios; 51 colores dentro del presupuesto 32–64.
- 732 fotogramas 30 FPS; APNG y WebP con número exacto de fotogramas, retardos 33/33/34 ms y 30.000 FPS medios; GIF con duración total correcta; bucles continuos; `running-left` espejo exacto.
- Celdas del bundle Orca 30 FPS idénticas a los fotogramas exportados (downscale nearest) y espejo exacto en la fila `running-left`.
- Imagen todo-en-uno: APNG y WebP con 732 fotogramas, 24.400 ms, 30.000 FPS, orden de los 10 estados verificado (primero y último de cada estado) y GIF de respaldo con duración total 24.400 ms.
- `dist/COMO-IMPORTAR.txt` presente y coherente con los tres flujos de importación.
- Preview sin URLs externas, datos coherentes con el manifiesto y assets, y QA Playwright.
- Determinismo del render y coincidencia con `docs/artifact-hashes.json`.
- Validación independiente con el validador de `calm-pet-designer`: **PASS, 0 fallos y 0 avisos** en `gizmo.codex-pet --codex` y en `gizmo-hd.codex-pet`. El bundle de Orca 30 FPS no se pasa por ese validador porque exige el formato Codex 8×9; se valida contra las reglas reales del importador de Orca 1.4.312.

El informe generado está en [`docs/validation-report.md`](docs/validation-report.md) y [`docs/validation-report.json`](docs/validation-report.json).

## Limitaciones conocidas (honestas)

1. **Codex sigue limitado a 8×9.** El bundle estándar para Codex usa 8 poses clave por fila con holds; el 30 FPS real para Codex no es posible con ese contrato. Orca sí tiene 30 FPS mediante el bundle ancho `gizmo-orca-30fps.codex-pet`, y el diálogo «Pet image» permite la imagen única todo-en-uno `gizmo-all-30fps.png` (bucle sin reactividad).
2. **El bundle Orca 30 FPS es específico de Orca 1.4.312.** No cumple el contrato 8×9 de Codex y no se pasa por `calm-pet-designer`; su compatibilidad se valida replicando exactamente las reglas de `pet-bundle-import.ts` / `pet-bundle-sprite-metadata.ts` de esa versión.
3. **`sleeping` no existe en el contrato nativo.** Se ofrece en 30 FPS y preview; en modo nativo/Orca la preview lo indica y usa `idle` como referencia.
4. **Orca 1.4.312 nunca reproduce `waving` ni `failed`.** Las filas se rellenan para Codex/importación; la preview lo marca. Orca solo dispara `idle`, `running`, `waiting`, `review`, `jumping` y `running-left/right`.
5. **La imagen única animada no es reactiva.** Importar `gizmo-idle-30fps.*` en Orca da un bucle continuo sin cambio de estado y sin `pixelated` garantizado.
6. **Escalado en Orca.** Con celdas 96×104 y el deslizador de Orca en pasos de 10 px, los tamaños más cercanos a escalas enteras son 210 px (≈2.02×) y 310 px (≈2.98×); Orca usa `image-rendering: pixelated`. Para 8×9 el bundle estándar HD (384×416) a 208/104 es exacto si se prefiere.
7. **Hoja ancha en memoria.** La hoja de Orca 30 FPS mide 14400×936 (≈51,6 MB decodificada una vez, 86–88 KB en WebP lossless). Está por debajo del máximo WebP (16383 px) y del límite de archivo de Orca (64 MB), pero consume más memoria de imagen que el bundle 8×9; si tu equipo es muy limitado usa `gizmo-hd.codex-pet` (8×9) o la imagen única.
8. **Bob de Orca.** Orca añade ~4 px de bob CSS; los clips 30 FPS no añaden un bob global extra (salvo el salto intencional de `review`/`jumping` y el trote). Con `prefers-reduced-motion`, Orca pausa la animación.
9. **GIF.** Formato de 10 ms de resolución y fusión de frames idénticos por Pillow; se usa solo como preview. Los entregables exactos son APNG y WebP animado.
10. **Arte procedural.** El detalle es pixel art de 96×104; no hay vistas 3D ni perfil lateral. Los tres prototipos y las iteraciones están documentados.

## Créditos y referencias

- Formato e inspiración de contrato: [`plavjanik/calm-pets`](https://github.com/plavjanik/calm-pets) y su skill `calm-pet-designer`; código fuente de [`stablyai/orca`](https://github.com/stablyai/orca) (commit de Orca 1.4.312 `9e391d9`).
- Gizmo está inspirado en el personaje de *Gremlins*; este es un proyecto de fan art no oficial generado íntegramente por código. Las imágenes de referencia se usaron solo como guía visual de diseño y conservan sus licencias originales; no se incluyeron en `dist/` ni en los sprites.
- Todo el arte, animaciones, textos y scripts de este repositorio se generaron para este proyecto.

# PROGRESS — Proyecto Gizmo (mascota pixel art para Orca/Codex)

Registro de avance, decisiones y evidencias. Actualizado tras la ronda de rediseño artístico y el bundle Orca 30 FPS (2026-12-17).

## Estado general

- [x] Investigación del formato real de Orca 1.4.312 y Codex
- [x] Diagnóstico de por qué solo parecían funcionar el PNG y el WebP en Orca
- [x] Bundle nativo específico de Orca con **30 FPS reales por estado** (150 columnas × 9 filas)
- [x] Rediseño artístico guiado por las referencias del usuario (Gizmo clásico pixel art + chibi + pictórico)
- [x] Tres iteraciones visuales sobre el rediseño
- [x] Prototipos A/B/C + hoja comparativa + selección razonada (C)
- [x] Motor procedural por componentes y paleta de 51 colores
- [x] 10 estados animados a 30 FPS (732 fotogramas)
- [x] Bundles nativos Orca 30 FPS, Codex 8×9 y HD 8×9
- [x] Exportaciones APNG, WebP animado lossless, GIF de preview, frames PNG, hojas PNG
- [x] Previsualización local HTML/CSS/JS sin CDN, probada con Playwright
- [x] Validación integral + tests + validador independiente + reproducibilidad
- [x] Documentación, README y artefactos finales

## 1. Diagnóstico: por qué antes solo funcionaban el PNG y el WebP

- Orca local detectado: `C:\Users\usrTechsoft\AppData\Local\Programs\orca\Orca.exe`, versión **1.4.312** (`resources/app.asar.unpacked/out/package.json`, commit `9e391d93703592dabfb638e4a057bd48c2c52d3e`).
- Revisado el código real de Orca 1.4.312 (`git show 9e391d9:...` sobre `stablyai/orca`):
  - `PetStatusSegment.tsx`: el menú **Pet → Choose pet** tiene **Upload your own…** (imagen única) e **Import .codex-pet bundle…** (bundle reactivo).
  - **Upload your own…** (`pet:import`) acepta PNG/APNG, JPG, GIF, WebP y SVG, guarda `kind: 'image'` y `PetOverlay` lo dibuja como `<img>` normal: **bucle continuo, sin estados y sin `image-rendering: pixelated`**.
  - **Import .codex-pet bundle…** (`pet:importPetBundle`) importa carpeta con `pet.json` + hoja, calcula `columns = sheetWidth / frame.width`, `rows = sheetHeight / frame.height` y valida `row < rows`, `frames <= columns`, duraciones = frames, `defaultAnimation`.
  - El bundle estándar de Gizmo (8×9, 192×208) era válido para ese importador; el problema de uso era que el PNG/WebP se estaban cargando por **Upload your own…**, que no aporta animaciones por estado. Para el bundle hay que usar **Import .codex-pet bundle…**, seleccionar la carpeta `dist/gizmo-orca-30fps.codex-pet` (o su `pet.json`) y reiniciar Orca por completo.
- **Hallazgo para “más animaciones”:** el importador de Orca 1.4.312 no impone 8 columnas ni 9 filas; acepta hasta 512 frames por fila y `row` hasta 256. Limitado solo por el máximo WebP (16383 px de ancho). Se creó un bundle específico de Orca con filas anchas y clips completos a 30 FPS: `frame` 96×104, **150 columnas × 9 filas = 14400×936**, WebP lossless ≈ 86–88 KB, `fps: 30`, duraciones reales 33/33/34 ms.
- No se modificó Orca ni se instaló la mascota en el perfil del usuario sin autorización. Documentado en [`docs/format-research.md`](docs/format-research.md).

## 2. Rediseño artístico guiado por referencias

Referencias del usuario: lámina pixel art clásica de Gizmo, ilustración chibi abrazándose e ilustración pictórica de pie.

- **Paleta nueva (51 colores):** contorno `#140b0a`; marrón chocolate 8 tonos; crema/blanco 7; durazno 6; rosa 5; iris marrón oscuro 7; pupilas 2; nariz/boca 4; portátil 11.
- **Rasgos:** orejas enormes durazno con interior rosado/crema y pliegues; pelaje chocolate con clusters de píxeles; mejillas y vientre crema esponjosos con borde festoneado; ojos grandes redondos con esclerótica blanca, iris marrón oscuro en bandas limpias, pupila negra y tres brillos; párpado superior grueso con pestañas; nariz coral con brillo y fosas; boca por expresión (sonrisa, abierta con lengua y dos colmillos, curiosidad, triste, concentración, sueño); manitas y patitas crema con tres dedos y almohadillas rosadas.
- **Geometría:** 96×104 lógicas; cabeza ≈ 43.6×31.6; ojos 6.35×6.85; orejas 1.04×1.07 con anclas 35/61; cuerpo 15×15.2; saltos 4.6/4.4 px lógicos para conservar márgenes.
- **Iteraciones visuales:**
  1. Nueva silueta y paleta Gizmo; detección de iris ruidoso y orejas estrechas.
  2. Orejas ensanchadas, iris cel-shaded limpio, pupila/brillos más grandes, menos ruido en pelaje, manos/patitas mayores; detección de aro ocular tipo gafas y recorte de orejas en `failed`.
  3. Eliminación del aro oscuro inferior (párpado crema), iris al 88×90 %, ajuste de orejas/anclas y amplitudes de salto; revisión visual final en hoja comparativa, hoja de capas, hoja de estados y capturas reales de la preview.
- Prototipos A/B/C regenerados; seleccionada **C · Gizmo premium pixel art** (media ponderada 9.13).
- 13 capas editables actualizadas en `assets/layers/` (lógicas + @2x), con descripciones nuevas.
- Documentado en [`docs/art-direction.md`](docs/art-direction.md).

## 3. Animación y empaquetado

- Timeline 30 FPS (`src/gizmo/animation.py`): 10 clips, **732 fotogramas** totales (idle 150, running 72, waiting 90, review 60, failed 72, sleeping 180, waving 36, jumping 24, running-right 24, running-left 24 espejo exacto).
- **Bundle Orca 30 FPS** (`dist/gizmo-orca-30fps.codex-pet`): hoja 14400×936 = 150×9 celdas de 96×104; filas idle 150, running-right 24, running-left 24, waving 36, jumping 24, failed 72, waiting 90, running 72, review 60; 33/33/34 ms; WebP lossless. Es el bundle recomendado para importar en Orca 1.4.312.
- **Imagen única todo-en-uno** (`dist/gizmo-all-30fps.png` APNG 2.2 MB, `.webp` 1.2 MB lossless, `.gif` 3.1 MB): 192×208, 732 fotogramas, 24.400 ms, 30.000 FPS; secuencia idle→running→waiting→review→failed→sleeping→waving→jumping→running-right→running-left. Es la que funciona en el diálogo real del usuario («Pick pet» con filtro «Pet image», extensión PNG/WebP/GIF); no es reactiva, muestra todas las animaciones en bucle. Se añadió `dist/COMO-IMPORTAR.txt` con las tres vías (imagen única, bundle Orca reactivo, bundle Codex).
- **Bundle Codex estándar** (`dist/gizmo.codex-pet`): 8×9 celdas 192×208, hoja 1536×1872, poses clave con holds; `frame` explícito para Orca; `fps: 8` de reserva.
- **Bundle HD 8×9** (`dist/gizmo-hd.codex-pet`): celdas 384×416, hoja 3072×3744, ×2 nearest.
- Medios 30 FPS: APNG y WebP animado lossless con retardos 33/33/34 ms (30.000 FPS exactos, todos los frames); GIF de preview con 3/3/4 cs y holds fusionados conservando duración; 732 frames PNG 192×208; `gizmo-preview.gif` generado con idle 30 FPS completo (150 frames).
- Optimización: `build.py all` reutiliza los clips lógicos en memoria para empaquetar Orca; `build.py package` independiente reutiliza los PNG exportados (downscale nearest) sin re-renderizar 732 frames.
- Documentado en [`docs/animation-system.md`](docs/animation-system.md).

## 4. Preview y QA visual

- `preview/` actualizado con textos del nuevo bundle Orca 30 FPS y del nuevo arte; sigue sin CDN ni dependencias externas: 10 estados, modos 30 FPS / nativo 8×9 / Orca Corner, play/pausa, paso, scrubber, FPS 1–60, tamaños 60–360, fondos claro/oscuro/transparente, inspector, spritesheet 8×9, filmstrip, comparación de escalas, overlays de cuadrícula/margen, atajos.
- QA con Playwright (Chromium local) y capturas en `docs/screenshots/` regeneradas con el arte nuevo.
- Capturas: `preview-idle-30fps.png`, `preview-native-waiting.png`, `preview-running-30fps.png`, `preview-review-light.png`, `preview-sleeping-30fps.png`, `preview-scales.png`, `preview-orca-corner.png`, `qa-results.json`.

## 5. Validación y reproducibilidad

- `scripts/validate.py` ampliado con el grupo `orca30`: valida cabecera WebP (14400×936), reglas exactas del importador de Orca, celdas usadas con margen ≥2 px, no usadas transparentes, duraciones 33/33/34 y totales por estado, coincidencia de celdas con los frames 30 FPS exportados, espejo exacto running-left/right y paleta/alfa/residuo.
- Pruebas unitarias: `python -m unittest discover -s tests -v` (**23 tests**), incluidos `test_orca_wide_30fps_bundle_contract` y `test_all_states_single_image_media`.
- Validador independiente `calm-pet-designer`: `gizmo.codex-pet --codex` y `gizmo-hd.codex-pet` → **PASS, 0 fallos, 0 avisos**. El bundle Orca 30 FPS no se pasa por ese validador porque exige formato Codex 8×9; se valida contra las reglas reales del importador de Orca 1.4.312.
- Validación integral final: **PASS · 211/211 comprobaciones**, 0 fallos, 0 avisos, incluido el grupo `allstates` (APNG/WebP/GIF todo-en-uno y `COMO-IMPORTAR.txt`).
- QA Playwright: **38/38 checks**, incluidas cargas en Chromium de la APNG y WebP todo-en-uno.
- Reproducibilidad: dos ejecuciones completas de `python scripts/build.py all` y comparación de **833 hashes SHA-256** (`docs/artifact-hashes.json`) — 0 diferencias.
- Informe: [`docs/validation-report.md`](docs/validation-report.md), [`docs/validation-report.json`](docs/validation-report.json), hoja visual [`docs/state-contact-sheet.png`](docs/state-contact-sheet.png).

## 6. Entregables finales

- `dist/gizmo-orca-30fps.codex-pet/` — **bundle reactivo Orca 1.4.312 a 30 FPS reales** (recomendado para Orca).
- `dist/gizmo.codex-pet/` — bundle Codex/Orca 8×9 estándar (192×208).
- `dist/gizmo-hd.codex-pet/` — bundle HD 8×9 (384×416).
- `dist/gizmo-all-30fps.png` (APNG todo-en-uno), `dist/gizmo-all-30fps.webp`, `dist/gizmo-all-30fps.gif` y `dist/COMO-IMPORTAR.txt`.
- `dist/gizmo-idle-30fps.png` (APNG) y `dist/gizmo-idle-30fps.webp`.
- `dist/gizmo-preview.gif`, `dist/gizmo-spritesheet.png`, `dist/gizmo-spritesheet-hd.png`, `dist/gizmo-spritesheet-orca-30fps.png`.
- `animations/frames/`, `animations/apng/`, `animations/webp/`, `animations/gif/`.
- `assets/base/`, `assets/layers/`, `assets/palette/`, `prototypes/`.
- `preview/`, `scripts/`, `src/gizmo/`, `tests/`, `docs/`.
- `README.md` con pasos exactos de importación en Orca y Codex.

## 7. Limitaciones registradas

1. **Codex** sigue limitado al contrato 8×9 (poses clave con holds); el 30 FPS real está en el bundle específico de Orca y en APNG/WebP.
2. **Orca 1.4.312 solo dispara 7 nombres** (`idle`, `running`, `waiting`, `review`, `jumping`, `running-left`, `running-right`): `waving`/`failed` se rellenan para Codex y `sleeping` vive en 30 FPS/preview.
3. **El bundle Orca 30 FPS no cumple el contrato Codex 8×9** (150 columnas, 96×104) y no se pasa por `calm-pet-designer`; se valida contra el importador real de Orca 1.4.312.
4. **Escalado en Orca:** con celdas 96×104 y slider en pasos de 10, los tamaños más cercanos a 2×/3× son 210 y 310 px; Orca aplica `image-rendering: pixelated`.
5. **Hoja ancha en memoria:** 14400×936 decodifica ≈51.6 MB una vez; el archivo WebP lossless pesa ≈86–88 KB y está bajo el máximo WebP (16383 px) y el límite de 64 MB de Orca.
6. **Imagen única animada** en Orca (Upload your own… / diálogo «Pick pet·Pet image») no es reactiva y no garantiza `pixelated`; la imagen todo-en-uno `gizmo-all-30fps.png` muestra todos los estados en bucle, pero no cambia según los agentes. La reactividad requiere el bundle por **Import .codex-pet bundle…**.
7. **GIF** tiene resolución de 10 ms y fusiona frames idénticos; APNG/WebP son los formatos fluidos exactos.
8. **Integración final:** no se instaló la mascota en el perfil del usuario; se importa desde la UI de Orca con los pasos del README.

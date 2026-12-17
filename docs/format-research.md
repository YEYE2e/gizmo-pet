# Investigación del formato de mascotas — Orca 1.4.312 y Codex

Investigación realizada antes de implementar y actualizada tras añadir el bundle de Orca con filas anchas a 30 FPS. Fuentes primarias:

- Orca instalado localmente: `C:\Users\usrTechsoft\AppData\Local\Programs\orca\Orca.exe`, versión **1.4.312**, commit **`9e391d93703592dabfb638e4a057bd48c2c52d3e`** (`resources/app.asar.unpacked/out/package.json`).
- Código fuente de Orca en ese commit (`stablyai/orca` vía `git show 9e391d9:...`), en particular:
  - `src/main/ipc/pets/pet-bundle-manifest-schema.ts`
  - `src/main/ipc/pets/pet-bundle.ts`
  - `src/main/ipc/pets/pet-bundle-import.ts`
  - `src/main/ipc/pets/pet-bundle-spritesheet-source.ts`
  - `src/main/ipc/pets/pet-bundle-sprite-metadata.ts`
  - `src/main/ipc/pets/pet-image-formats.ts`
  - `src/main/ipc/pets/pet-import-size-limits.ts`
  - `src/main/ipc/pets/pet.ts`
  - `src/renderer/src/components/status-bar/PetStatusSegment.tsx`
  - `src/renderer/src/components/pet/PetOverlay.tsx`, `pet-agent-state.ts`, `sprite-animation-css.ts`, `usePetUrl.ts`, `pet-models.ts`
  - `src/shared/pets/pet-types.ts`, `codex-pet-sprite-defaults.ts`
- Repositorio `https://github.com/plavjanik/calm-pets`, skill `calm-pet-designer` y sus referencias (`format.md`, `calm-motion.md`, `styles.md`, `install.md`), más su validador `scripts/validate_pet.py`.
- Skill pública `openai/skills` → `hatch-pet` (contrato Codex de 9 estados y 192×208).

> La versión instalada manda. El repositorio `main` puede evolucionar; este documento describe el comportamiento verificado para **1.4.312**.

## 1. Resumen del contrato

| Aspecto | Orca 1.4.312 (bundle `.codex-pet`) | Codex (estándar) |
|---|---|---|
| Estructura | carpeta con `pet.json` + `spritesheet.webp` (o PNG) | carpeta con `pet.json` + `spritesheet.webp` |
| Rejilla | Se deriva de la hoja: `columns = width/frame.width`, `rows = height/frame.height` | **8 columnas × 9 filas** |
| Celda estándar | `frame` declarado (1–1024 px por lado); 192×208 o 384×416 | **192×208** (hoja 1536×1872) |
| Celdas anchas (Orca 30 FPS) | **96×104**, 150 columnas × 9 filas → hoja 14400×936 | No; Codex exige 8×9 |
| `frame` | **Obligatorio en la práctica** para que Orca use el manifiesto | No documentado como clave estándar; el validador `--codex` lo acepta |
| `fps` | número > 0 y ≤ **60** | 8 por defecto |
| Duraciones | `frameDurationsMs`: números > 0 y ≤ **60000**, longitud = `frames` | No documentado en Codex; Orca sí lo respeta |
| Frames por animación | 1–**512** (solo limitado por `columns` de la hoja) | 8 (ancho de la hoja) |
| Filas | `row` 0–**256** | 9 (filas 0–8) |
| Fondo | RGBA transparente, sin RGB residual en alfa 0 | RGBA transparente |
| Formatos de hoja | PNG, APNG, JPEG, GIF, WebP, SVG (SVG rechazado para rejilla); se recomienda WebP lossless | PNG/WebP; el estándar distribuido es WebP lossless |
| Tamaño máximo manifiesto | **64 KB** | — |
| Tamaño máximo hoja / imagen | **64 MB** | — |
| Symlinks | Rechazados (manifiesto y hoja) | — |
| Ruta de hoja | Relativa, sin `..`, sin raíz, sin letra de unidad, dentro del bundle | `spritesheet.webp` |
| CLI de mascotas | No existe; importación solo por UI | Gestión en `~/.codex/pets/` y `/pet` |

### Claves exactas de `pet.json` (Orca 1.4.312)

El esquema Zod es `.loose()` (acepta metadatos extra). Claves consumidas:

| Clave | Tipo / límite | Obligatoria | Comportamiento |
|---|---|---|---|
| `id` | string 1–128 | No | **Ignorada al importar**: Orca genera un UUID aleatorio para evitar colisiones y sobrescrituras |
| `displayName` | string 1–120 | No | Etiqueta visible (recortada a 40 unidades de código) |
| `description` | string ≤ 2000 | No | Metadato |
| `spritesheetPath` | string 1–255, relativa y segura | No (por defecto `spritesheet.webp`) | Debe permanecer dentro del bundle |
| `frame` | `{width, height}` enteros 1–1024 | No en Zod, **sí para reproducción por manifiesto** | Si falta y no hay animaciones, se aplican los valores Codex por defecto; si hay animaciones pero falta `frame`, Orca no construye `sprite` y cae en auto-detección |
| `fps` | número > 0 ≤ 60 | No (8 por defecto) | Solo se usa si no hay duraciones válidas por frame |
| `defaultAnimation` | string 1–64 | No | Si `animations` existe, debe existir esa clave |
| `animations` | mapa `nombre (1–64)` → `{row, frames, frameDurationsMs}` | No | `row` entero 0–256; `frames` 1–512; duraciones opcionales, positivas ≤ 60000, longitud = `frames` |

**No existen** `frameWidth`, `frameHeight` ni `columns` en el formato de Orca; las columnas se derivan de `ancho_hoja / frame.width`. El validador de `calm-pet-designer` marca esas claves como prohibidas.

## 2. Comportamiento real de Orca 1.4.312

### Carga e importación

1. `pet:importPetBundle` abre un selector de archivo/carpeta (`openFile`, `openDirectory`, `treatPackageAsDirectory`). Se puede seleccionar la carpeta del bundle, el propio `pet.json` o la hoja (usa `dirname`).
2. Valida tamaño de `pet.json` (≤ 64 KB), rechaza symlinks y parsea el JSON con el esquema anterior.
3. Resuelve la hoja de forma relativa, comprueba contención canónica, rechaza symlinks y SVG para rejilla, y limita a 64 MB.
4. `buildBundleSprite` solo se ejecuta si `manifest.frame` existe:
   - Lee dimensiones de la cabecera WebP (`VP8X`, `VP8L`, `VP8 `) o, si no es WebP, con `nativeImage`.
   - Exige que ancho y alto sean múltiplos exactos de `frame.width/height`.
   - Calcula `columns = ancho / frame.width`, `rows = alto / frame.height`.
   - Valida que cada `row < rows`, `frames <= columns`, duración con longitud igual a `frames`, y `defaultAnimation` presente.
5. Copia `spritesheet.webp` y `pet.json` a `%APPDATA%/orca/sidekicks/custom/<uuid>/`. El `id` del manifiesto nunca se usa como nombre de carpeta.

**Hallazgo clave 1:** `applyCodexPetDefaults` solo rellena `frame` por defecto cuando el manifiesto **no** tiene ni `frame` ni `animations`. Si un bundle declara `animations` pero omite `frame`, Orca no crea `sprite` y recurre a la auto-detección de bandas por transparencia, ignorando las animaciones declaradas. Por eso Gizmo declara siempre `frame`, también en el bundle estándar 192×208.

**Hallazgo clave 2 (más animaciones en Orca):** el importador **no** impone 8 columnas ni 9 filas. Acepta hasta 512 frames por fila y `row` hasta 256, y deriva las columnas de `sheetWidth / frame.width`. El límite real de ancho esel máximo de WebP: 16383 px. Por eso se puede crear un bundle específico de Orca con filas anchas y clips completos a 30 FPS: `frame` 96×104, 150 columnas × 9 filas = **14400×936** (por debajo de 16383), 86–88 KB en WebP lossless.

### Interfaz real de importación (por qué solo parecían funcionar PNG/WebP)

En `PetStatusSegment.tsx` (Orca 1.4.312), el menú **Pet** contiene:

- `Hide pet` / `Show pet`
- `Size` (slider 60–360, paso 10)
- **Choose pet** (submenú)
  - lista de mascotas incluidas (Claudino, OpenCode, Gremlin) y mascotas personalizadas
  - separador
  - **Upload your own…** → `pet:import`: acepta **una sola imagen** (PNG/APNG, JPG, GIF, WebP, SVG ≤64 MB) y la guarda como `kind: 'image'`.
  - **Import .codex-pet bundle…** → `pet:importPetBundle`: importa la carpeta con `pet.json` + hoja.

Consecuencias verificadas:

- Si usas **Upload your own…** con `gizmo-idle-30fps.png` o `.webp`, la mascota se muestra y se mueve, pero es una **imagen única**: no cambia de estado, no usa `sprite.animations` y se dibuja con `<img>` normal (sin `image-rendering: pixelated`). Por eso “solo funcionaban el PNG y el WebP”.
- Para las animaciones reactivas hay que usar **Pet → Choose pet → Import .codex-pet bundle…** y seleccionar `dist/gizmo-orca-30fps.codex-pet` (o su `pet.json`), y después **reiniciar Orca por completo**.
- La lista de mascotas personalizadas se guarda en `customPets` dentro del estado `ui` del perfil; el archivo se copia a `%APPDATA%/orca/sidekicks/custom/<uuid>/`.

### Reproducción y estados

`resolvePetAnimationName` en `pet-agent-state.ts` decide la animación:

| Estado / gesto | Animación seleccionada | Prioridad |
|---|---|---|
| Agente `blocked` o `waiting` | `waiting` | Máxima |
| Agente `working` (y `workingMode !== monitoring`) | `running` | Siguiente |
| Agente `done` sin reconocer (`unacknowledged`) | `review` | Siguiente |
| Ninguno de los anteriores | `idle` | Base |
| Hover (sin arrastrar) | `jumping` | Reemplaza la base |
| Arrastre horizontal (`deltaX ≥ 4` / `≤ -4`) | `running-right` / `running-left` | Mientras se arrastra |
| Arrastre vertical o umbral < 4 px | mantiene la animación base | — |

Consecuencias verificadas:

- Orca **nunca** selecciona `waving` ni `failed`: esas filas existen en el contrato 9 filas y las usa Codex, pero no se reproducen por estado en Orca 1.4.312.
- No existe una animación `sleeping` en el contrato nativo. Gizmo la ofrece en la exportación 30 FPS (APNG/WebP/GIF) y en la preview, no en los spritesheets nativos.
- Un nombre adicional en `animations` no se reproduce por estado: el renderer solo resuelve los siete nombres anteriores.
- La animación es un `div` con `background-image` y `background-position` animado por CSS (`steps()` o paradas `step-end` por duración); `image-rendering: pixelated`.
- Si hay duraciones por frame válidas, genera paradas `step-end` por porcentaje; si colapsan o no son válidas, cae a `steps(frames)` con `fps`. Con 150 paradas (33/33/34 ms) los porcentajes a 4 decimales son todos distintos y válidos.
- El renderer limita el tamaño con `scale = min(maxSize / frameWidth, maxSize / frameHeight)`; el tamaño de mascota va de **60 a 360 px** (por defecto **180**).
- Orca añade su propio **bob CSS** (`pet-bob`, 1.2 s, 0 → −4 px → 0), pausado al arrastrar o con `prefers-reduced-motion`; la animación se pausa si la ventana no está visible o en movimiento reducido.

### Formatos de imagen y mascota de imagen única

- `pet-image-formats.ts` reconoce `.png`, `.apng`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.svg`.
- El importador de imagen única (`pet:import`, menú "Upload your own…") acepta PNG, JPG, GIF, WebP y SVG (hasta 64 MB) y **no** valida dimensiones ni FPS. Los APNG van con extensión `.png`.
- Para una mascota de imagen única, `PetOverlay` renderiza un `<img>` normal (sin `image-rendering: pixelated`), por lo que Chromium reproduce animaciones GIF/APNG/WebP en bucle. **No hay reactividad a estados**.
- El diálogo de **Upload your own…** se titula **«Pick pet»** y muestra el filtro **«Pet image»** (extensiones png/jpg/jpeg/gif/webp/svg). No permite seleccionar una carpeta `.codex-pet`. El diálogo de **Import .codex-pet bundle…** se titula **«Pick a .codex-pet bundle»**, no tiene filtro de imágenes y selecciona carpetas/archivos del bundle.
- Para que ese diálogo de imagen única muestre **todas** las animaciones, Gizmo entrega además `dist/gizmo-all-30fps.png` (APNG), `dist/gizmo-all-30fps.webp` (WebP animado lossless) y `dist/gizmo-all-30fps.gif` (respaldo): una sola imagen de 192×208 con los 10 estados concatenados (732 fotogramas, 24.400 ms, 30.000 FPS) en bucle. Sigue siendo una imagen única: no cambia según el estado de los agentes, pero en ese diálogo se ve y se mueve como `gizmo-idle-30fps.png` (que el usuario ya comprobó que funciona).
- La hoja de un bundle se usa como textura de fondo en rejilla; no debe ser una imagen animada.

### Codificación y transparencia

- Las hojas WebP se leen por cabecera; el pipeline de carga de bundles de Orca aplica una eliminación de magenta (`keyMagenta`) a la hoja. La paleta de Gizmo no contiene magentas dominantes.
- El pipeline de Gizmo escribe **WebP lossless** con canal alfa exacto y limpia RGB de los píxeles transparentes, evitando halos.
- Para medios animados 30 FPS se usa APNG y WebP animado lossless con retardos 33/33/34 ms (30.000 FPS exactos de media) y todos los fotogramas. El GIF de previsualización usa retardos 3/3/4 cs; Pillow fusiona fotogramas idénticos consecutivos conservando la duración total.

## 3. Formato Codex

- Bundle `.codex-pet` con `pet.json` + `spritesheet.webp`.
- Hoja **8 columnas × 9 filas** de celdas **192×208** (1536×1872), sin fondos.
- Estados y filas: `idle` (0), `running-right` (1), `running-left` (2), `waving` (3), `jumping` (4), `failed` (5), `waiting` (6), `running` (7), `review` (8).
- Claves requeridas por Codex: `id`, `displayName`, `description`, `spritesheetPath`. Las claves de temporización de Orca (`frame`, `fps`, `animations`) son adicionales; el bundle estándar de Gizmo las incluye para funcionar también en Orca 1.4.312 y pasa el validador `--codex` de `calm-pet-designer`.
- Las hojas comunitarias "v2" con más filas o `spriteVersionNumber: 2` no forman parte de lo que acepta Orca 1.4.312. Gizmo se mantiene en 9 filas estándar para Codex.
- El bundle ancho de Orca (`gizmo-orca-30fps.codex-pet`) **no** es un bundle Codex: usa 150 columnas, celdas 96×104 y 30 FPS completos; se valida contra el importador de Orca 1.4.312, no contra el validador Codex 8×9.

## 4. FPS, duraciones y adaptación de Gizmo

- **FPS de renderizado 30** es la línea temporal interna de Gizmo: cada clip se muestrea cada 33.333 ms (732 fotogramas totales).
- Hay tres bundles nativos, cada uno con un contrato distinto:

| Bundle | Formato | Frames por fila | FPS nativo | Uso |
|---|---|---:|---:|---|
| `dist/gizmo-orca-30fps.codex-pet` | 150×9 celdas 96×104, hoja 14400×936 | idle 150, running-right 24, running-left 24, waving 36, jumping 24, failed 72, waiting 90, running 72, review 60 | **30 FPS reales** (33/33/34 ms) | **Orca 1.4.312 reactivo recomendado** |
| `dist/gizmo.codex-pet` | 8×9 celdas 192×208, hoja 1536×1872 | 4–8 poses clave con holds | 8 reserva; holds reales | Codex y Orca 8×9 |
| `dist/gizmo-hd.codex-pet` | 8×9 celdas 384×416, hoja 3072×3744 | igual que estándar | 8 reserva; holds reales | Orca 8×9 a 208/104 |

- **A. Bundle Orca 30 FPS:** clips completos con `frameDurationsMs` 33/33/34; Orca selecciona `idle`, `running`, `waiting`, `review`, `jumping`, `running-right` y `running-left`. La tasa de poses clave es 30 FPS reales; duraciones idle 5.0 s, running 2.4 s, waiting 3.0 s, review 2.0 s, failed 2.4 s, waving 1.2 s, jumping 0.8 s, running 0.8 s.
- **B. Bundle Codex / HD 8×9:** 9 filas × hasta 8 poses clave con holds; los estados calmados (`idle`, `waiting`, `review`) usan poses sostenidas con cambios pequeños y pasan `calm-pet-designer` con **0 fallos y 0 avisos**. Es la única opción compatible con el contrato 8×9 de Codex.
- **C. Medios fluidos 30 FPS:** `dist/gizmo-idle-30fps.png` (APNG), `dist/gizmo-idle-30fps.webp`, y todo `animations/{apng,webp}/<estado>` con 24–180 fotogramas por estado; 30.000 FPS efectivos verificados, transparencia real, 192×208. Se pueden importar en Orca como imagen única para un bucle continuo sin reactividad, o usar en preview/web.
- **D. Imagen única todo-en-uno:** `dist/gizmo-all-30fps.png` (APNG), `dist/gizmo-all-30fps.webp` (WebP animado lossless) y `dist/gizmo-all-30fps.gif` (respaldo) contienen los 10 estados en secuencia —idle, running, waiting, review, failed, sleeping, waving, jumping, running-right, running-left— con 732 fotogramas y 24.400 ms a 30.000 FPS. Es la opción que funciona en el diálogo **«Pick pet / Pet image»** de Orca (Upload your own…), que solo acepta archivos de imagen; muestra todas las animaciones en bucle, aunque no es reactiva a los estados. `dist/COMO-IMPORTAR.txt` explica en español las tres vías (imagen única, bundle Orca reactivo y bundle Codex).
- **GIF de previsualización:** no es el entregable de 30 FPS exactos: el formato GIF tiene resolución de 10 ms y Pillow combina frames idénticos; su duración total sí se conserva. Los entregables fluidos exactos son APNG y WebP animado.

## 5. Limitaciones reales que no se pueden evitar sin modificar Orca

1. Orca 1.4.312 solo dispara 7 nombres de animación (`idle`, `running`, `waiting`, `review`, `jumping`, `running-left`, `running-right`). No hay forma de que muestre `sleeping`, `waving` o `failed` por estado sin cambiar su código.
2. La importación de bundles es solo por UI; no hay CLI ni API para registrar una mascota, y hay que reiniciar Orca por completo tras importar.
3. El tamaño de mascota se controla con un slider de 60 a 360 en pasos de 10; con celdas 96×104 los tamaños más cercanos a 2×/3× son 210 y 310 px.
4. Orca añade su propio bob CSS de 4 px; los clips nativos no deben añadir otro bob global para no duplicarlo (Gizmo solo mueve el cuerpo con respiración/salto intencional).
5. El bundle ancho decodifica una imagen de 14400×936 (≈51,6 MB en RGBA) una vez; el archivo WebP es pequeño (≈86–88 KB), pero es más pesado en memoria que el bundle 8×9.
6. No se modificó Orca ni se instaló la mascota en el perfil del usuario sin autorización; la importación final la haces tú desde la UI con los pasos del README.
7. La imagen única todo-en-uno (`gizmo-all-30fps.png`) no puede reaccionar a los estados de los agentes: es una sola imagen en bucle. Para reactividad en Orca 1.4.312 hay que usar el bundle `gizmo-orca-30fps.codex-pet` mediante **Import .codex-pet bundle…**; para Codex, `gizmo.codex-pet`.

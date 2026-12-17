# Dirección artística — Gizmo, Mogwai pixel art

## 1. Brief y referencias

Gizmo se inspira en el Mogwai de *Gremlins*. El rediseño actual sigue las referencias visuales aportadas por el usuario (una lámina pixel art clásica de Gizmo, una ilustración chibi abrazándose y una ilustración pictórica de pie):

- **Orejas enormes, puntiagudas y muy expresivas**, con borde exterior durazno/crema, interior rosado‑melocotón, pliegues y base de pelaje marrón.
- **Pelaje marrón chocolate** con iluminación superior‑izquierda, sombra cálida inferior‑derecha y mechones en grupos de píxeles.
- **Mejillas, hocico y vientre crema/blanco esponjosos**, con borde festoneado y sombreado cálido.
- **Ojos grandes, redondos y brillantes**, con esclerótica blanca, iris marrón oscuro en bandas limpias, anillo limbal, pupila negra y tres brillos blancos.
- **Nariz coral pequeña** con brillo y fosas, filtro y boca según la emoción (sonrisa suave, abierta con lengua y colmillos, curiosidad, tristeza, concentración, sueño).
- **Manitas y patitas crema** con tres dedos y almohadillas rosadas; brazos y piernas cortos y redondeados.
- **Cabeza ligeramente sobredimensionada y cuerpo pequeño en pera**, con copete y mejillas peludas para una silueta reconocible incluso a 60 px.
- Estética **pixel art 16-bit premium**: paleta controlada, contorno selectivo oscuro (`#140b0a`), sombreado por grupos de colores, clusters y dithering muy contenido, sin antialiasing ni semitransparencia.

El arte se genera al 100 % por código con Python + Pillow + NumPy, sin APIs de pago ni modelos de imagen externos. Las referencias se usaron solo como guía de diseño; no se copiaron fondos, marcas de agua ni píxeles de las imágenes.

![Propuesta seleccionada C](../prototypes/prototype_C_premium.png)

## 2. Decisiones de diseño

| Elemento | Decisión |
|---|---|
| Resolución lógica | **96 × 104** px, píxeles duros |
| Exportación | **192 × 208** (×2 nearest) y **384 × 416** (×4 nearest para el bundle HD 8×9) |
| Bundle Orca 30 FPS | Celdas lógicas **96 × 104** en hoja 14400×936 (150 columnas × 9 filas) |
| Paleta | **51 colores sRGB** únicos en rampas coherentes |
| Fondo | Totalmente transparente; RGB = 0 en alfa 0, sin halos |
| Iluminación | Luz principal superior‑izquierda, sombra cálida inferior‑derecha; contorno oscuro selectivo de 1 px lógico y borde interior oscurecido en el lado inferior/derecho |
| Anclaje | Patas sobre la línea base lógica y ≈ 99–100 (borde inferior del sprite en y = 100); centro x = 48 |
| Ojos | Esclerótica blanca con sombra crema arriba, iris marrón oscuro (radio ≈ 0.88×0.90 del ojo), pupila ≈ 55–58 % del iris, brillo principal 1.45 px, brillo secundario 0.76 px y chispa 0.52 px; párpado superior grueso oscuro y pestañas exteriores; sin aro oscuro inferior para evitar efecto “gafas” |
| Orejas | Polígono en hoja ancha; rotación independiente por oreja (`ear_*_raise` + `twist`), escala por variante; interior erosionado 2 px, pliegues y base de pelaje |
| Boca / nariz | Nariz coral con contorno marrón, brillo y fosas; boca por expresión: `soft_smile`, `happy_open` (cavidad, lengua, dos colmillos), `focus`, `curious`, `sad`, `sleeping` |

### Rampas de paleta (51 colores)

- **Contorno (1):** `#140b0a`.
- **Marrón pelaje (8):** `#2a1612 → #c98a5b`.
- **Crema / blanco (7):** `#6b5948 → #ffffff` (`cream_0..cream_5` + `white`).
- **Durazno / tan (6):** `#6f4632 → #f7d6b1` (orejas, hocico, manos, patas).
- **Rosa (5):** `#7d3d3a → #f8c8bb` (interior de oreja, mejillas, almohadillas, lengua).
- **Iris marrón oscuro (7):** `#1c0d09 → #c77b3f`.
- **Pupilas (2):** `#080505`, `#18100e`.
- **Nariz / boca (4):** `mouth_0 #3f1716`, `nose #c9695f`, `nose_hi #f3a89b`, `tongue #e2837e`.
- **Portátil (11):** 6 grises azulados `tech_*`, 2 pantalla y 3 brillos menta `glow_*`.

Ningún color tiene dominancia magenta (Orca aplica una limpieza de magenta al cargar hojas de bundle). La paleta completa está en [`assets/palette/gizmo_palette.json`](../assets/palette/gizmo_palette.json) y visualmente en [`gizmo_palette.png`](../assets/palette/gizmo_palette.png).

## 3. Prototipos A / B / C

Se generaron tres variantes con el mismo rig procedural, la misma paleta y el mismo anclaje (`src/gizmo/config.py`, clase `Variant`):

| Criterio (peso) | A · Clásico | B · Chibi | C · Premium |
|---|---:|---:|---:|
| Fidelidad a Gizmo (30 %) | 8.7 | 7.7 | **9.3** |
| Calidad artística 16-bit (25 %) | 7.8 | 8.1 | **9.5** |
| Legibilidad a tamaño reducido (20 %) | 7.8 | 9.0 | **9.0** |
| Consistencia entre estados (15 %) | 8.2 | 8.5 | **9.0** |
| Facilidad de animación procedural (10 %) | 8.5 | 8.5 | **8.5** |
| **Media ponderada** | **8.24** | **8.23** | **9.13** |

- **A · Gizmo clásico:** cabeza 42×30.4 lógicas, ojos 5.9×6.2, orejas 1.02×1.04, cuerpo 14.4×14.8. Fiel y compacto; algo menos tierno.
- **B · Gizmo chibi:** cabeza 45.6×33.6 y ojos 6.8×7.3, cuerpo más estrecho (13.8×14.4), orejas 1.04×1.09. Muy adorable; los ojos dominan más la expresión.
- **C · Gizmo premium pixel art (seleccionada):** equilibrio entre las tres referencias: cabeza 43.6×31.6, ojos 6.35×6.85 con separación 19.2, orejas 1.04×1.07 (span visual ≈ 78 px lógicos con contorno), hocico 8.3×5.7, cuerpo 15.0×15.2 y vientre crema festoneado. Mejor puntuación global y mejor lectura a 60 px y 208 px.

Los tres PNG transparentes están en `prototypes/prototype_A_classic.png`, `prototype_B_chibi.png` y `prototype_C_premium.png`. La hoja comparativa con vistas ampliadas (384×416) y a tamaño real (192×208) sobre fondo oscuro y claro es:

![Comparativa A/B/C](../prototypes/comparison_sheet.png)

## 4. Personaje por componentes

El personaje no es un bitmap único: `GizmoRenderer` dibuja componentes independientes en un lienzo lógico 96×104 y los transforma por pose. Las capas editables se exportan en `assets/layers/` (96×104 y `@2x` 192×208), con orden y descripción en `layers.json`.

| Capa | Contenido |
|---|---|
| `body` | Torso marrón chocolate, vientre crema grande con borde festoneado, pecho y hombros peludos |
| `legs` | Piernas cortas marrones y patitas crema con tres dedos separados y almohadillas rosadas |
| `arms` | Brazos marrón chocolate y manitas crema con tres dedos orientados según el antebrazo; apertura controlada por `hand_open_*` |
| `ear_left` / `ear_right` | Oreja grande: borde durazno con degradado, interior rosado/crema erosionado, dos pliegues, base de pelaje marrón y motas de fluff crema |
| `head` | Cráneo marrón con copete, mejillas crema esponjosas, parches oculares crema/blanco, llama marrón frontal entre los ojos y hocico durazno |
| `eyes` | Esclerótica blanca, sombra superior crema, iris marrón oscuro en bandas limpias con anillo limbal y reflejo cálido inferior; sin pupilas ni brillos |
| `pupils` | Pupila negra con borde inferior `pupil_1` y tres brillos (blanco grande, blanco pequeño y chispa crema); se desplaza con la mirada |
| `eyelids` | Párpados cerrados de ejemplo: arco relajado hacia abajo, sombra de párpado crema y pestaña exterior; sin aro completo |
| `mouth` | Nariz coral con contorno, brillo y fosas; filtro y boca según la expresión; brillo de mentón |
| `shadows` | Oclusión ambiental interna: sombra bajo el mentón y costado del cuerpo, generada oscureciendo píxeles reales del cuerpo |
| `fur_details` | Trazos explícitos de pelaje: vientre, hombros, copete, mejillas |
| `laptop` | Portátil compacto con pantalla terminal, líneas de código que se desplazan y cursor parpadeante |

Hoja de contacto de capas: [`assets/layers/layers_contact_sheet.png`](../assets/layers/layers_contact_sheet.png).

## 5. Proceso de iteraciones visuales

Se hicieron tres iteraciones completas sobre el rediseño guiado por las referencias:

1. **Iteración 1 — nueva silueta Gizmo.** Se rehízo la paleta (marrón chocolate, durazno, crema y rosa), las orejas enormes con interior rosado, el vientre festoneado, las manitas y patitas con dedos y los ojos marrón oscuro. Revisión visual: el personaje ya se leía como Gizmo, pero las orejas quedaban algo estrechas y los ojos tenían demasiado ruido de textura en el iris.
2. **Iteración 2 — orejas, ojos y pelaje.** Se ensancharon las orejas y se ajustaron las anclas para evitar recortes; se limpió el iris (bandas cel‑shaded, sin ruido), se agrandó la pupila y los brillos, se redujo el ruido del pelaje y se agrandaron manos y patitas. Revisión visual: mucho más limpio y tierno, pero el aro oscuro completo alrededor de los ojos recordaba a unas gafas; además las orejas se recortaban en `failed`.
3. **Iteración 3 — expresión y encuadre.** Se eliminó el aro oscuro inferior (sustituido por un párpado crema suave), se mantuvo el párpado superior grueso con pestañas, se aumentó el iris al 88×90 % del ojo, se reajustaron las orejas a 1.04×1.07 con anclas 35/61 y se redujeron los saltos a 4.6/4.4 px lógicos para que todos los fotogramas conserven margen transparente. Revisión visual final en hoja comparativa, hoja de capas, hoja de estados y capturas de la preview real.

Los fotogramas clave de todos los estados se revisaron en [`docs/state-contact-sheet.png`](../docs/state-contact-sheet.png) y en la previsualización real con Playwright. Capturas en `docs/screenshots/`.

## 6. Limitaciones artísticas honestas

- A 96×104 lógicas, el detalle de pelaje es necesariamente clusters de pocos píxeles; el efecto “16-bit premium” proviene de la coherencia de luz, rampas, contorno y silueta, no de microtextura fotorrealista.
- Las poses son frontales (con ligeras inclinaciones, saltos y trote), no hay vistas 3D ni perfil lateral; encaja con el estilo de mascota de escritorio y la animación procedural por componentes.
- Las referencias pictóricas tienen mucho más detalle que un sprite de 96×104; el sprite traduce sus rasgos clave (orejas, proporciones, paleta, ojos, vientre, patitas) al lenguaje pixel art.
- En `running-left` se usa espejo exacto de `running-right` porque el personaje es simétrico y sin texto; el portátil solo aparece en `running`, no durante el arrastre.
- El fondo es transparente en todos los sprites; las hojas comparativas, de capas, de estados y las capturas de la preview sí tienen fondos de presentación porque son documentación, no recursos de la mascota.

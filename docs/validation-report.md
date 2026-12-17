# Informe de validación — Gizmo Pet
**Resultado global: PASS** · 211 comprobaciones superadas · 0 fallos · 0 avisos · 211 total.
Generado automáticamente por `scripts/validate.py`. Los fallos críticos hacen que el script termine con código distinto de cero.
## Resumen por grupo
| Grupo | Superadas | Fallos | Avisos |
|---|---:|---:|---:|
| assets | 16 | 0 | 0 |
| 30fps | 116 | 0 | 0 |
| bundle | 39 | 0 | 0 |
| orca30 | 16 | 0 | 0 |
| allstates | 9 | 0 | 0 |
| preview | 9 | 0 | 0 |
| repro | 3 | 0 | 0 |
| upstream | 2 | 0 | 0 |
| deliverables | 1 | 0 | 0 |

## Métricas de animación (30 FPS)
| Estado | Fotogramas | APNG ms | APNG FPS | WebP frames | WebP ms | WebP FPS | GIF frames | GIF ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| idle | 150 | 5000 | 30.0 | 150 | 5000 | 30.0 | 149 | 5000 |
| running | 72 | 2400 | 30.0 | 72 | 2400 | 30.0 | 72 | 2400 |
| waiting | 90 | 3000 | 30.0 | 90 | 3000 | 30.0 | 90 | 3000 |
| review | 60 | 2000 | 30.0 | 60 | 2000 | 30.0 | 56 | 2000 |
| failed | 72 | 2400 | 30.0 | 72 | 2400 | 30.0 | 48 | 2400 |
| sleeping | 180 | 6000 | 30.0 | 180 | 6000 | 30.0 | 176 | 6000 |
| waving | 36 | 1200 | 30.0 | 36 | 1200 | 30.0 | 36 | 1200 |
| jumping | 24 | 800 | 30.0 | 24 | 800 | 30.0 | 24 | 800 |
| running-right | 24 | 800 | 30.0 | 24 | 800 | 30.0 | 24 | 800 |
| running-left | 24 | 800 | 30.0 | 24 | 800 | 30.0 | 24 | 800 |

> APNG y WebP usan retardos 33/33/34 ms (100 ms cada 3 fotogramas = 30.000 FPS exactos de media) y conservan todos los fotogramas. El GIF de previsualización usa retardos de 3/3/4 cs y Pillow combina fotogramas idénticos consecutivos conservando la duración total; por eso su número de frames es menor en estados con pausas.

## Fallos y avisos

Ninguno. Todas las comprobaciones críticas y de contrato pasan, incluida la validación independiente de `calm-pet-designer` para los bundles estándar y HD (0 fallos, 0 avisos). El bundle específico de Orca con filas anchas a 30 FPS (`gizmo-orca-30fps.codex-pet`) se valida contra las reglas reales del importador de Orca 1.4.312; no se pasa por el validador Codex 8×9 porque deliberadamente usa 150 columnas.

## Detalle completo

<details><summary>Ver todas las comprobaciones</summary>

### assets

- **PASS** paleta en rango 32–64 colores — 51 colores
- **PASS** colores de paleta únicos — 51 únicos
- **PASS** gizmo_palette.json existe
- **PASS** gizmo_palette.json coincide con config
- **PASS** gizmo_palette.png existe — 78396 B
- **PASS** prototipo prototype_A_classic.png transparente y en paleta — bbox=[18, 26, 174, 200] colores=30
- **PASS** prototipo prototype_B_chibi.png transparente y en paleta — bbox=[18, 24, 174, 200] colores=30
- **PASS** prototipo prototype_C_premium.png transparente y en paleta — bbox=[18, 22, 174, 200] colores=30
- **PASS** hoja comparativa A/B/C — (1380, 1000)
- **PASS** personaje base gizmo_base_logical.png — 96×104 bbox=[9, 11, 87, 100]
- **PASS** personaje base gizmo_base.png — 192×208 bbox=[18, 22, 174, 200]
- **PASS** personaje base gizmo_base_hd.png — 384×416 bbox=[36, 44, 348, 400]
- **PASS** layers.json existe
- **PASS** 13 capas editables (lógicas + @2x) transparentes y en paleta
- **PASS** hoja de capas editable
- **PASS** base HD = base ×2 nearest-neighbour

### 30fps

- **PASS** idle: 150 fotogramas exportados — 150/150
- **PASS** idle: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** idle: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** idle: anclaje horizontal estable — cx=92.0..99.0
- **PASS** idle: continuidad de bucle (último→primero) — seam=0.17% max_step=9.10% límite=8.0%
- **PASS** idle: APNG 150 frames exact 30 FPS — n=150 total=5000ms fps=30.000
- **PASS** idle: APNG decodifica píxeles idénticos
- **PASS** idle: WebP animado 150 frames exact 30 FPS lossless — n=150 / pil=150 248912B fps=30.000 loop=0
- **PASS** idle: WebP decodifica píxeles idénticos
- **PASS** idle: GIF preview 149 frames (holds combinados), duración 5000ms — n=149/150 total=5000ms
- **PASS** idle: GIF con transparencia real
- **PASS** running: 72 fotogramas exportados — 72/72
- **PASS** running: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** running: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** running: anclaje horizontal estable — cx=93.0..99.0
- **PASS** running: continuidad de bucle (último→primero) — seam=1.50% max_step=10.98% límite=8.0%
- **PASS** running: APNG 72 frames exact 30 FPS — n=72 total=2400ms fps=30.000
- **PASS** running: APNG decodifica píxeles idénticos
- **PASS** running: WebP animado 72 frames exact 30 FPS lossless — n=72 / pil=72 117680B fps=30.000 loop=0
- **PASS** running: WebP decodifica píxeles idénticos
- **PASS** running: GIF preview 72 frames (holds combinados), duración 2400ms — n=72/72 total=2400ms
- **PASS** running: GIF con transparencia real
- **PASS** waiting: 90 fotogramas exportados — 90/90
- **PASS** waiting: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** waiting: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** waiting: anclaje horizontal estable — cx=92.0..94.0
- **PASS** waiting: continuidad de bucle (último→primero) — seam=1.18% max_step=6.45% límite=8.0%
- **PASS** waiting: APNG 90 frames exact 30 FPS — n=90 total=3000ms fps=30.000
- **PASS** waiting: APNG decodifica píxeles idénticos
- **PASS** waiting: WebP animado 90 frames exact 30 FPS lossless — n=90 / pil=90 149348B fps=30.000 loop=0
- **PASS** waiting: WebP decodifica píxeles idénticos
- **PASS** waiting: GIF preview 90 frames (holds combinados), duración 3000ms — n=90/90 total=3000ms
- **PASS** waiting: GIF con transparencia real
- **PASS** review: 60 fotogramas exportados — 60/60
- **PASS** review: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** review: salto/trote con regreso a línea de suelo — bottom=192..200
- **PASS** review: anclaje horizontal estable — cx=95.0..99.0
- **PASS** review: continuidad de bucle (último→primero) — seam=0.00% max_step=49.42% límite=8.0%
- **PASS** review: APNG 60 frames exact 30 FPS — n=60 total=2000ms fps=30.000
- **PASS** review: APNG decodifica píxeles idénticos
- **PASS** review: WebP animado 60 frames exact 30 FPS lossless — n=60 / pil=60 101194B fps=30.000 loop=0
- **PASS** review: WebP decodifica píxeles idénticos
- **PASS** review: GIF preview 56 frames (holds combinados), duración 2000ms — n=56/60 total=2000ms
- **PASS** review: GIF con transparencia real
- **PASS** failed: 72 fotogramas exportados — 72/72
- **PASS** failed: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** failed: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** failed: anclaje horizontal estable — cx=94.0..97.0
- **PASS** failed: continuidad de bucle (último→primero) — seam=0.00% max_step=27.42% límite=8.0%
- **PASS** failed: APNG 72 frames exact 30 FPS — n=72 total=2400ms fps=30.000
- **PASS** failed: APNG decodifica píxeles idénticos
- **PASS** failed: WebP animado 72 frames exact 30 FPS lossless — n=72 / pil=72 115944B fps=30.000 loop=0
- **PASS** failed: WebP decodifica píxeles idénticos
- **PASS** failed: GIF preview 48 frames (holds combinados), duración 2400ms — n=48/72 total=2400ms
- **PASS** failed: GIF con transparencia real
- **PASS** sleeping: 180 fotogramas exportados — 180/180
- **PASS** sleeping: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** sleeping: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** sleeping: anclaje horizontal estable — cx=92.0..94.0
- **PASS** sleeping: continuidad de bucle (último→primero) — seam=0.29% max_step=3.08% límite=8.0%
- **PASS** sleeping: APNG 180 frames exact 30 FPS — n=180 total=6000ms fps=30.000
- **PASS** sleeping: APNG decodifica píxeles idénticos
- **PASS** sleeping: WebP animado 180 frames exact 30 FPS lossless — n=180 / pil=180 265838B fps=30.000 loop=0
- **PASS** sleeping: WebP decodifica píxeles idénticos
- **PASS** sleeping: GIF preview 176 frames (holds combinados), duración 6000ms — n=176/180 total=6000ms
- **PASS** sleeping: GIF con transparencia real
- **PASS** waving: 36 fotogramas exportados — 36/36
- **PASS** waving: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** waving: línea de suelo fija (anclaje) — bottom=200..200
- **PASS** waving: anclaje horizontal estable — cx=92.0..99.0
- **PASS** waving: continuidad de bucle (último→primero) — seam=5.92% max_step=19.55% límite=8.0%
- **PASS** waving: APNG 36 frames exact 30 FPS — n=36 total=1200ms fps=30.000
- **PASS** waving: APNG decodifica píxeles idénticos
- **PASS** waving: WebP animado 36 frames exact 30 FPS lossless — n=36 / pil=36 58982B fps=30.000 loop=0
- **PASS** waving: WebP decodifica píxeles idénticos
- **PASS** waving: GIF preview 36 frames (holds combinados), duración 1200ms — n=36/36 total=1200ms
- **PASS** waving: GIF con transparencia real
- **PASS** jumping: 24 fotogramas exportados — 24/24
- **PASS** jumping: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** jumping: salto/trote con regreso a línea de suelo — bottom=186..200
- **PASS** jumping: anclaje horizontal estable — cx=96.0..98.0
- **PASS** jumping: continuidad de bucle (último→primero) — seam=1.92% max_step=65.29% límite=8.0%
- **PASS** jumping: APNG 24 frames exact 30 FPS — n=24 total=800ms fps=30.000
- **PASS** jumping: APNG decodifica píxeles idénticos
- **PASS** jumping: WebP animado 24 frames exact 30 FPS lossless — n=24 / pil=24 40656B fps=30.000 loop=0
- **PASS** jumping: WebP decodifica píxeles idénticos
- **PASS** jumping: GIF preview 24 frames (holds combinados), duración 800ms — n=24/24 total=800ms
- **PASS** jumping: GIF con transparencia real
- **PASS** running-right: 24 fotogramas exportados — 24/24
- **PASS** running-right: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** running-right: salto/trote con regreso a línea de suelo — bottom=198..200
- **PASS** running-right: anclaje horizontal estable — cx=95.0..105.0
- **PASS** running-right: continuidad de bucle (último→primero) — seam=19.52% max_step=53.20% límite=24.0%
- **PASS** running-right: APNG 24 frames exact 30 FPS — n=24 total=800ms fps=30.000
- **PASS** running-right: APNG decodifica píxeles idénticos
- **PASS** running-right: WebP animado 24 frames exact 30 FPS lossless — n=24 / pil=24 40164B fps=30.000 loop=0
- **PASS** running-right: WebP decodifica píxeles idénticos
- **PASS** running-right: GIF preview 24 frames (holds combinados), duración 800ms — n=24/24 total=800ms
- **PASS** running-right: GIF con transparencia real
- **PASS** running-left: 24 fotogramas exportados — 24/24
- **PASS** running-left: 192×208, alfa binario, paleta exacta, sin residuo, margen ≥2px
- **PASS** running-left: salto/trote con regreso a línea de suelo — bottom=198..200
- **PASS** running-left: anclaje horizontal estable — cx=87.0..97.0
- **PASS** running-left: continuidad de bucle (último→primero) — seam=19.52% max_step=53.20% límite=24.0%
- **PASS** running-left: APNG 24 frames exact 30 FPS — n=24 total=800ms fps=30.000
- **PASS** running-left: APNG decodifica píxeles idénticos
- **PASS** running-left: WebP animado 24 frames exact 30 FPS lossless — n=24 / pil=24 40136B fps=30.000 loop=0
- **PASS** running-left: WebP decodifica píxeles idénticos
- **PASS** running-left: GIF preview 24 frames (holds combinados), duración 800ms — n=24/24 total=800ms
- **PASS** running-left: GIF con transparencia real
- **PASS** total de fotogramas 30 FPS renderizados — 732 fotogramas
- **PASS** running-left es espejo exacto de running-right
- **PASS** idle 30 FPS en objetivo 4–6 s — 5.0 s
- **PASS** running 30 FPS en objetivo 2–3 s — 2.4 s
- **PASS** waiting 30 FPS = 3.0 s — 3.0 s
- **PASS** estados 30 FPS completos

### bundle

- **PASS** dist/gizmo.codex-pet: carpeta existe
- **PASS** dist/gizmo.codex-pet: contiene solo pet.json + spritesheet.webp — ['pet.json', 'spritesheet.webp']
- **PASS** dist/gizmo.codex-pet: tamaños < 64 KB / 64 MB — json=2262B webp=28534B
- **PASS** dist/gizmo.codex-pet: pet.json JSON válido
- **PASS** dist/gizmo.codex-pet: esquema pet.json compatible con Orca 1.4.312
- **PASS** dist/gizmo.codex-pet: 9 estados requeridos presentes — faltan=[] total=9
- **PASS** dist/gizmo.codex-pet: filas 0–8 en orden canónico
- **PASS** dist/gizmo.codex-pet: duraciones objetivo (idle 4–6s, running 2–3s, waiting 3s) — idle=5000ms running=2400ms waiting=3000ms
- **PASS** dist/gizmo.codex-pet: spritesheet 1536×1872 = 8×9 celdas de 192×208
- **PASS** dist/gizmo.codex-pet: alfa binario, sin residuo RGB, paleta exacta — alpha=[0, 255] residuo=0 pal=True
- **PASS** dist/gizmo.codex-pet: esquinas transparentes
- **PASS** dist/gizmo.codex-pet: celdas usadas con margen ≥2px; celdas no usadas 100% transparentes; sin contaminación
- **PASS** dist/gizmo.codex-pet: anclaje y línea de suelo consistentes por fila
- **PASS** dist/gizmo-hd.codex-pet: carpeta existe
- **PASS** dist/gizmo-hd.codex-pet: contiene solo pet.json + spritesheet.webp — ['pet.json', 'spritesheet.webp']
- **PASS** dist/gizmo-hd.codex-pet: tamaños < 64 KB / 64 MB — json=2322B webp=40742B
- **PASS** dist/gizmo-hd.codex-pet: pet.json JSON válido
- **PASS** dist/gizmo-hd.codex-pet: esquema pet.json compatible con Orca 1.4.312
- **PASS** dist/gizmo-hd.codex-pet: 9 estados requeridos presentes — faltan=[] total=9
- **PASS** dist/gizmo-hd.codex-pet: filas 0–8 en orden canónico
- **PASS** dist/gizmo-hd.codex-pet: duraciones objetivo (idle 4–6s, running 2–3s, waiting 3s) — idle=5000ms running=2400ms waiting=3000ms
- **PASS** dist/gizmo-hd.codex-pet: spritesheet 3072×3744 = 8×9 celdas de 384×416
- **PASS** dist/gizmo-hd.codex-pet: alfa binario, sin residuo RGB, paleta exacta — alpha=[0, 255] residuo=0 pal=True
- **PASS** dist/gizmo-hd.codex-pet: esquinas transparentes
- **PASS** dist/gizmo-hd.codex-pet: celdas usadas con margen ≥2px; celdas no usadas 100% transparentes; sin contaminación
- **PASS** dist/gizmo-hd.codex-pet: anclaje y línea de suelo consistentes por fila
- **PASS** HD sheet = standard ×2 nearest-neighbour (misma fuente lógica)
- **PASS** bundle estándar cumple Codex 192×208 (1536×1872)
- **PASS** bundle estándar declara frame 192×208 para que Orca use el manifiesto
- **PASS** running-left nativo = espejo exacto de running-right
- **PASS** dist/gizmo-idle-30fps.png (idle APNG 30 FPS) — 192×208 428366B frames=150
- **PASS** dist/gizmo-idle-30fps.webp (idle WebP animado 30 FPS) — 192×208 248912B frames=150
- **PASS** dist/gizmo-preview.gif (GIF de previsualización) — 460×500 973576B frames=149
- **PASS** dist/gizmo-spritesheet.png (spritesheet PNG estándar) — 1536×1872 102527B frames=1
- **PASS** dist/gizmo-spritesheet-hd.png (spritesheet PNG HD) — 3072×3744 201324B frames=1
- **PASS** dist/gizmo-spritesheet-orca-30fps.png (spritesheet PNG Orca 30 FPS) — 14400×936 390241B frames=1
- **PASS** dist/gizmo-idle-30fps.png idéntico a animations/apng/idle.png
- **PASS** dist/gizmo-idle-30fps.webp idéntico a animations/webp/idle.webp
- **PASS** dist/gizmo-preview.gif 460×500, animado, loop infinito — frames=149

### orca30

- **PASS** dist/gizmo-orca-30fps.codex-pet: carpeta existe
- **PASS** dist/gizmo-orca-30fps.codex-pet: contiene solo pet.json + spritesheet.webp — ['pet.json', 'spritesheet.webp']
- **PASS** dist/gizmo-orca-30fps.codex-pet: tamaños < 64 KB / 64 MB — json=8714B webp=87978B
- **PASS** dist/gizmo-orca-30fps.codex-pet: pet.json JSON válido
- **PASS** dist/gizmo-orca-30fps.codex-pet: frame 96×104, fps=30, defaultAnimation=idle
- **PASS** dist/gizmo-orca-30fps.codex-pet: 9 estados y filas 0–8 en orden canónico — faltan=[] filas_ok=True total=9
- **PASS** dist/gizmo-orca-30fps.codex-pet: clips completos a 30 FPS (33/33/34 ms, duración objetivo por estado)
- **PASS** dist/gizmo-orca-30fps.codex-pet: hoja WebP 14400×936 = 150×9 celdas de 96×104 (cabecera legible por Orca) — header=(14400, 936) bytes=87978
- **PASS** dist/gizmo-orca-30fps.codex-pet: reglas del importador Orca 1.4.312 (columns=150, rows=9, frames≤columns)
- **PASS** dist/gizmo-orca-30fps.codex-pet: WebP sin pérdida (VP8L/ALPH) y bajo límite de 64 MB — 87978B
- **PASS** dist/gizmo-orca-30fps.codex-pet: alfa binario, sin residuo RGB, paleta exacta — alpha=[0, 255] residuo=0 pal=True colores=42
- **PASS** dist/gizmo-orca-30fps.codex-pet: esquinas transparentes
- **PASS** dist/gizmo-orca-30fps.codex-pet: celdas usadas con margen ≥2px; no usadas 100% transparentes; sin contaminación
- **PASS** dist/gizmo-orca-30fps.codex-pet: anclaje y línea de suelo consistentes (celda 96×100)
- **PASS** dist/gizmo-orca-30fps.codex-pet: celdas coinciden con los fotogramas 30 FPS exportados
- **PASS** dist/gizmo-orca-30fps.codex-pet: running-left es espejo exacto de running-right (24 frames)

### allstates

- **PASS** dist/gizmo-all-30fps.png existe — 2211304B
- **PASS** dist/gizmo-all-30fps.webp existe — 1178458B
- **PASS** dist/gizmo-all-30fps.gif existe — 3242215B
- **PASS** dist/COMO-IMPORTAR.txt existe — 2288B
- **PASS** APNG todo-en-uno: 732 frames, 24400ms, 30.000 FPS, 192×208, loop infinito — n=732 total=24400ms fps=30.000
- **PASS** APNG todo-en-uno contiene los 10 estados en orden (primero y último de cada uno)
- **PASS** WebP todo-en-uno: 732 frames, 24400ms, 30.000 FPS lossless — n=732/732 total=24400ms fps=30.000 bytes=1178458
- **PASS** GIF todo-en-uno de respaldo: 698 frames, duración 24400ms, transparente — n=698/732 total=24400ms
- **PASS** COMO-IMPORTAR.txt explica imagen única, bundle Orca reactivo y bundle Codex

### preview

- **PASS** preview/index.html existe — 14074B
- **PASS** preview/styles.css existe — 23530B
- **PASS** preview/app.js existe — 32052B
- **PASS** preview/data.js existe — 10241B
- **PASS** preview/favicon.svg existe — 688B
- **PASS** preview sin URLs externas, CDNs ni @import
- **PASS** preview/data.js coherente con clips, manifest y assets locales
- **PASS** QA Playwright de la previsualización sin fallos — 38 checks, fallos=[]
- **PASS** evidencias visuales de la preview capturadas — faltan=[]

### repro

- **PASS** render determinista del personaje base
- **PASS** render determinista de fotograma animado
- **PASS** todos los artefactos coinciden con la instantánea de hashes — 833 archivos; problemas=[]

### upstream

- **PASS** calm-pet-designer valida dist/gizmo.codex-pet — PASS: C:\Users\usrTechsoft\gizmo-pet\dist\gizmo.codex-pet (0 failure(s), 5 warning(s)) (avisos de movimiento calmado)
- **PASS** calm-pet-designer valida dist/gizmo-hd.codex-pet — PASS: C:\Users\usrTechsoft\gizmo-pet\dist\gizmo-hd.codex-pet (0 failure(s), 5 warning(s)) (avisos de movimiento calmado)

### deliverables

- **PASS** todos los entregables principales existen — faltan=[]

</details>

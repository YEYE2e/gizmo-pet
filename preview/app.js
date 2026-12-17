/* Gizmo Pet Lab — local preview logic. No external calls, no frameworks. */
(() => {
  'use strict';

  const DATA = window.GIZMO_PREVIEW_DATA;
  if (!DATA) {
    document.body.insertAdjacentHTML('afterbegin', '<p style="padding:20px;color:#e07a6f">No se pudo cargar data.js. Ejecuta: python scripts/build.py preview</p>');
    return;
  }

  const $ = (id) => document.getElementById(id);
  const stateByName = new Map(DATA.states.map((s) => [s.name, s]));
  const stateByRow = new Map();
  for (const s of DATA.states) if (s.nativeRow !== null && s.nativeRow !== undefined) stateByRow.set(s.nativeRow, s);
  const rowNames = Object.keys(DATA.native.manifest.animations).sort((a, b) => DATA.native.manifest.animations[a].row - DATA.native.manifest.animations[b].row);

  // --- app state -----------------------------------------------------------
  const S = {
    state: 'idle',
    mode: 'smooth', // smooth | native | orca
    playing: true,
    fps: 30,
    frameIdx: 0,
    bg: 'dark',
    size: 192,
    sheetGrid: true,
    pixelGrid: false,
    safeArea: false,
    smoothAccum: 0,
    holdElapsedWall: 0,
    lastTs: 0,
  };

  // query parameters: useful for screenshots / reproducible visual checks
  try {
    const q = new URLSearchParams(location.search);
    if (q.has('state') && stateByName.has(q.get('state'))) S.state = q.get('state');
    if (['smooth', 'native', 'orca'].includes(q.get('mode'))) S.mode = q.get('mode');
    if (q.get('paused') === '1') S.playing = false;
    if (q.has('fps')) S.fps = Math.max(1, Math.min(60, parseInt(q.get('fps'), 10) || 30));
    if (q.has('frame')) S.frameIdx = Math.max(0, parseInt(q.get('frame'), 10) || 0);
    if (['light', 'dark', 'transparent'].includes(q.get('bg'))) S.bg = q.get('bg');
    if (q.has('size')) S.size = Math.max(60, Math.min(360, parseInt(q.get('size'), 10) || 192));
    if (q.get('grid') === '0') S.sheetGrid = false;
    if (q.get('pixelgrid') === '1') S.pixelGrid = true;
    if (q.get('safe') === '1') S.safeArea = true;
  } catch (_) { /* ignore */ }

  // --- image loading -------------------------------------------------------
  const imageCache = new Map();
  let nativeImg = null;

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error('No se pudo cargar ' + src));
      img.src = src;
    });
  }
  function ensureImage(src) {
    if (!imageCache.has(src)) imageCache.set(src, loadImage(src));
    return imageCache.get(src);
  }
  async function ensureStateImage(state) {
    return ensureImage(state.sheet.file);
  }

  // --- DOM helpers ---------------------------------------------------------
  function el(tag, className, text) {
    const n = document.createElement(tag);
    if (className) n.className = className;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function selectedState() { return stateByName.get(S.state) || DATA.states[0]; }

  function nativeInfoFor(state) {
    if (state.nativeRow === null || state.nativeRow === undefined) return null;
    const rowName = rowNames.find((n) => DATA.native.manifest.animations[n].row === state.nativeRow);
    if (!rowName) return null;
    const anim = DATA.native.manifest.animations[rowName];
    return { row: state.nativeRow, rowName, frames: anim.frames, durations: anim.frameDurationsMs.slice() };
  }

  function currentNativeInfo() {
    const st = selectedState();
    let info = nativeInfoFor(st);
    let fallback = false;
    if (!info) {
      const idle = stateByName.get('idle');
      info = nativeInfoFor(idle);
      fallback = true;
    }
    const playable = DATA.native.playableInOrca.includes(st.name);
    return { ...info, fallback, playable, hasNativeRow: info.nativeRowFallback !== true && nativeInfoFor(st) !== null };
  }

  // --- frame descriptors ---------------------------------------------------
  function getFrameInfo() {
    const st = selectedState();
    if (S.mode === 'smooth') {
      const n = st.frames;
      const idx = ((S.frameIdx % n) + n) % n;
      const nat = nativeInfoFor(st);
      let cell = null;
      if (nat) {
        const col = Math.min(nat.frames - 1, Math.floor((idx / n) * nat.frames));
        cell = { row: nat.row, col };
      }
      return {
        mode: 'smooth',
        state: st,
        n,
        idx,
        holdMs: 1000 / S.fps,
        sourceHoldMs: 1000 / DATA.timelineFps,
        tSec: (idx / n) * st.durationS,
        delayText: (1000 / S.fps).toFixed(2) + ' ms',
        source: 'timeline 30 FPS (preview)',
        cell,
        fallback: false,
        nativeInfo: nat,
      };
    }
    const info = currentNativeInfo();
    const n = info.frames;
    const idx = ((S.frameIdx % n) + n) % n;
    const hold = info.durations[idx];
    let tMs = 0;
    for (let i = 0; i < idx; i++) tMs += info.durations[i];
    return {
      mode: S.mode,
      state: st,
      n,
      idx,
      holdMs: hold,
      sourceHoldMs: hold,
      tSec: tMs / 1000,
      delayText: hold + ' ms' + (info.fallback ? ' (idle)' : ''),
      source: info.fallback
        ? 'fallback: fila nativa idle'
        : S.mode === 'native' ? 'manifiesto pet.json (holds reales)' : 'simulación Orca 1.4.312 (manifiesto)',
      cell: { row: info.row, col: idx },
      fallback: info.fallback,
      nativeInfo: info,
    };
  }

  // --- drawing -------------------------------------------------------------
  async function drawCurrentFrame(canvas, info) {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (info.mode === 'smooth') {
      const img = await ensureStateImage(info.state);
      const sheet = info.state.sheet;
      const col = info.idx % sheet.cols;
      const row = Math.floor(info.idx / sheet.cols);
      ctx.drawImage(img, col * sheet.frameW, row * sheet.frameH, sheet.frameW, sheet.frameH, 0, 0, canvas.width, canvas.height);
    } else {
      if (!nativeImg) nativeImg = await ensureImage(DATA.native.sheet);
      const cw = DATA.native.cell[0];
      const ch = DATA.native.cell[1];
      ctx.drawImage(nativeImg, info.cell.col * cw, info.cell.row * ch, cw, ch, 0, 0, canvas.width, canvas.height);
    }
  }

  let drawSeq = 0;
  async function renderFrame() {
    const token = ++drawSeq;
    const info = getFrameInfo();
    if (token !== drawSeq) return;

    // Stage / Orca canvases
    if (S.mode !== 'orca') {
      await drawCurrentFrame($('stageCanvas'), info);
    } else {
      await drawCurrentFrame($('orcaPetCanvas'), info);
    }
    if (token !== drawSeq) return;

    // Scale comparison canvases
    const scaleCanvases = document.querySelectorAll('#scaleStrip canvas');
    // all draw from the same source; run back-to-back
    if (S.mode === 'smooth') {
      const img = await ensureStateImage(info.state);
      if (token !== drawSeq) return;
      const sheet = info.state.sheet;
      const sx = (info.idx % sheet.cols) * sheet.frameW;
      const sy = Math.floor(info.idx / sheet.cols) * sheet.frameH;
      scaleCanvases.forEach((c) => {
        const ctx = c.getContext('2d');
        ctx.imageSmoothingEnabled = false;
        ctx.clearRect(0, 0, c.width, c.height);
        ctx.drawImage(img, sx, sy, sheet.frameW, sheet.frameH, 0, 0, c.width, c.height);
      });
    } else {
      if (!nativeImg) nativeImg = await ensureImage(DATA.native.sheet);
      if (token !== drawSeq) return;
      const cw = DATA.native.cell[0], ch = DATA.native.cell[1];
      const sx = info.cell.col * cw, sy = info.cell.row * ch;
      scaleCanvases.forEach((c) => {
        const ctx = c.getContext('2d');
        ctx.imageSmoothingEnabled = false;
        ctx.clearRect(0, 0, c.width, c.height);
        ctx.drawImage(nativeImg, sx, sy, cw, ch, 0, 0, c.width, c.height);
      });
    }

    updateHud(info);
    updateInspector(info);
    updateFilmstripActive(info.idx);
    drawSheet(info);
    updateOrcaChrome(info);
    positionOverlays();
  }

  // --- HUD / inspector -----------------------------------------------------
  function pad(n, width) { return String(n).padStart(width, '0'); }

  function updateHud(info) {
    $('hudFrame').textContent = `F ${pad(info.idx, 3)} / ${info.n}`;
    $('hudTime').textContent = `t ${info.tSec.toFixed(3)} s`;
    $('hudMode').textContent = S.mode === 'smooth' ? '30 FPS' : S.mode === 'native' ? 'NATIVO' : 'ORCA';
    $('frameReadout').textContent = `F ${pad(info.idx, 3)} / ${info.n}`;
    $('timeReadout').textContent = `${info.tSec.toFixed(3)} s`;
    const range = $('frameRange');
    range.max = String(info.n - 1);
    range.value = String(Math.min(info.idx, info.n - 1));
  }

  function updateInspector(info) {
    const st = info.state;
    const nat = info.nativeInfo;
    $('inspectorMode').textContent = S.mode === 'smooth' ? '30 FPS' : S.mode === 'native' ? 'NATIVO' : 'ORCA';
    $('stateDescription').textContent = st.description;
    $('infoState').textContent = st.name;
    $('infoFrame').textContent = `${info.idx} / ${info.n - 1}`;
    $('infoTime').textContent = `${info.tSec.toFixed(3)} s`;
    $('infoDelay').textContent = info.delayText;
    $('infoSource').textContent = info.source;
    $('infoCell').textContent = info.cell ? `fila ${info.cell.row} · col ${info.cell.col}` : 'sin fila nativa';
    $('infoClip').textContent = S.mode === 'smooth'
      ? `${st.durationS.toFixed(3)} s · ${st.frames} fotogramas`
      : `${nat.rowName} · ${nat.frames} poses clave`;
    const effectiveFps = S.mode === 'smooth' ? S.fps : (1000 / (info.holdMs * (30 / S.fps)));
    $('infoFps').textContent = `${effectiveFps.toFixed(2)} FPS${S.mode !== 'smooth' && S.fps !== 30 ? ' (tempo)' : ''}`;
    $('infoRes').textContent = '96×104 → 192×208';
    let orcaText = '';
    if (S.mode === 'orca') {
      orcaText = info.fallback ? 'estado no nativo → idle' : info.cell ? `overlay fila ${info.cell.row}` : '—';
    } else if (nat) {
      const playable = DATA.native.playableInOrca.includes(st.name);
      orcaText = playable ? 'fila seleccionable' : 'fila existe · no auto';
    } else {
      orcaText = 'solo exportación 30 FPS';
    }
    $('infoOrca').textContent = orcaText;
    $('stageStateLabel').textContent = st.label;
    $('stageModeLabel').textContent = S.mode === 'smooth'
      ? 'timeline 30 FPS · 33.333 ms por fotograma fuente'
      : S.mode === 'native'
        ? 'spritesheet nativo 8×9 · holds de pet.json'
        : `simulación Orca ${DATA.native.orcaVersion} · mascota anclada abajo a la derecha`;
    $('stateDescription').title = st.description;
  }

  function updateStageVisibility() {
    const isOrca = S.mode === 'orca';
    $('stage').hidden = isOrca;
    $('orcaMock').hidden = !isOrca;
    $('stageWrap').style.display = isOrca ? 'block' : 'block';
    document.querySelectorAll('#modeTabs button').forEach((b) => {
      const on = b.dataset.mode === S.mode;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $('stage').className = `stage bg-${S.bg}`;
    const notice = $('stageNotice');
    const info = getFrameInfo();
    if (S.mode === 'native' && info.fallback) {
      notice.hidden = false;
      notice.textContent = `"${info.state.label}" no existe en el contrato nativo 8×9: no hay fila para este estado. Se muestra "idle" como referencia. Cambia al modo 30 FPS para ver la animación completa (APNG/WebP).`;
    } else if (S.mode === 'native' && info.cell && !DATA.native.playableInOrca.includes(info.state.name)) {
      notice.hidden = false;
      notice.textContent = `La fila "${info.nativeInfo.rowName}" existe en el bundle y la usa Codex, pero Orca ${DATA.native.orcaVersion} no la selecciona automáticamente (solo idle, running, waiting, review, jumping y running-left/right).`;
    } else {
      notice.hidden = true;
    }
    $('orcaPetCanvas').classList.toggle('is-bobbing', S.mode === 'orca' && S.playing);
  }

  function updateOrcaChrome(info) {
    if (S.mode !== 'orca') return;
    const label = $('orcaPetLabel');
    const st = info.state;
    label.classList.toggle('warn', info.fallback || !DATA.native.playableInOrca.includes(st.name));
    if (info.fallback) {
      label.textContent = `pet overlay · ${st.name} no existe en nativo → Orca muestra idle`;
    } else if (!DATA.native.playableInOrca.includes(st.name)) {
      label.textContent = `pet overlay · ${st.name} · fila nativa (no auto-seleccionada por Orca)`;
    } else {
      label.textContent = `pet overlay · ${st.name} · size 180 (default) · bob CSS 4 px`;
    }
    $('orcaPetCanvas').classList.toggle('is-bobbing', S.playing);
  }

  // --- spritesheet overview ------------------------------------------------
  async function drawSheet(info) {
    const canvas = $('sheetCanvas');
    if (!canvas) return;
    if (!nativeImg) nativeImg = await ensureImage(DATA.native.sheet);
    const ctx = canvas.getContext('2d');
    const W = canvas.width, H = canvas.height;
    const cw = W / DATA.native.cols; // 96
    const ch = H / DATA.native.rows; // 104
    ctx.clearRect(0, 0, W, H);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(nativeImg, 0, 0, W, H);
    ctx.imageSmoothingEnabled = true;

    if (S.sheetGrid) {
      // subtle grid
      ctx.save();
      ctx.lineWidth = 1;
      for (let c = 0; c <= DATA.native.cols; c++) {
        const x = Math.round(c * cw) + 0.5;
        ctx.strokeStyle = c === 0 || c === DATA.native.cols ? 'rgba(224,164,86,0.4)' : 'rgba(255,255,255,0.13)';
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
      }
      for (let r = 0; r <= DATA.native.rows; r++) {
        const y = Math.round(r * ch) + 0.5;
        ctx.strokeStyle = r === 0 || r === DATA.native.rows ? 'rgba(224,164,86,0.4)' : 'rgba(255,255,255,0.13)';
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
      }
      ctx.restore();
    }

    // active row / cell highlight
    if (info.cell) {
      const { row, col } = info.cell;
      const x = col * cw, y = row * ch;
      if (S.sheetGrid) {
        ctx.fillStyle = 'rgba(87,201,182,0.10)';
        ctx.fillRect(0, y, W, ch);
      }
      ctx.fillStyle = 'rgba(224,164,86,0.16)';
      ctx.fillRect(x, y, cw, ch);
      ctx.save();
      ctx.strokeStyle = '#f0c27d';
      ctx.lineWidth = 2.5;
      ctx.strokeRect(x + 1.5, y + 1.5, cw - 3, ch - 3);
      ctx.restore();
    }

    // row labels (0..8)
    ctx.save();
    ctx.font = '600 11px ui-monospace, Menlo, Consolas, monospace';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    for (let r = 0; r < DATA.native.rows; r++) {
      const label = String(r);
      const st = stateByRow.get(r);
      const active = info.cell && info.cell.row === r;
      const y = r * ch + 12;
      const text = `${label}`;
      const tw = 15;
      ctx.fillStyle = active ? 'rgba(224,164,86,0.92)' : 'rgba(8,13,20,0.78)';
      ctx.beginPath();
      ctx.roundRect(3, y - 8, tw, 16, 4);
      ctx.fill();
      ctx.fillStyle = active ? '#20170c' : '#d7e2ec';
      ctx.fillText(text, 8, y + 0.5);
    }
    ctx.restore();
  }

  // --- filmstrip ------------------------------------------------------------
  let filmItems = [];

  function sampleIndices(n, maxSamples) {
    if (n <= maxSamples) return Array.from({ length: n }, (_, i) => i);
    const out = new Set();
    for (let i = 0; i < maxSamples; i++) out.add(Math.round((i * (n - 1)) / (maxSamples - 1)));
    return Array.from(out).sort((a, b) => a - b);
  }

  async function rebuildFilmstrip() {
    const strip = $('filmstrip');
    strip.innerHTML = '';
    filmItems = [];
    const info = getFrameInfo();
    let img, cols, frameW, frameH, n;
    if (S.mode === 'smooth') {
      img = await ensureStateImage(info.state);
      cols = info.state.sheet.cols;
      frameW = info.state.sheet.frameW;
      frameH = info.state.sheet.frameH;
      n = info.state.frames;
    } else {
      if (!nativeImg) nativeImg = await ensureImage(DATA.native.sheet);
      img = nativeImg;
      cols = DATA.native.cols;
      frameW = DATA.native.cell[0];
      frameH = DATA.native.cell[1];
      n = info.n;
    }
    if (!img) return;
    const idxs = sampleIndices(n, S.mode === 'smooth' ? 14 : 8);
    $('filmstripHint').textContent = S.mode === 'smooth'
      ? `Muestra de ${idxs.length} de ${n} fotogramas · clic para inspeccionar`
      : `${n} poses clave del manifiesto · clic para inspeccionar`;
    for (const i of idxs) {
      const item = el('button', 'film-item');
      item.type = 'button';
      item.dataset.frame = String(i);
      item.title = `Ir al fotograma ${i}`;
      const c = document.createElement('canvas');
      c.width = 48; c.height = 52;
      const ctx = c.getContext('2d');
      ctx.imageSmoothingEnabled = false;
      let sx, sy;
      if (S.mode === 'smooth') {
        sx = (i % cols) * frameW;
        sy = Math.floor(i / cols) * frameH;
      } else {
        sx = info.cell.col * frameW; // overwritten below per native frame; use row/col by i
        sy = info.cell.row * frameH;
        // for native, column is the frame index i within the active row
        const row = info.cell.row;
        sx = (i % DATA.native.cols) * frameW;
        sy = row * frameH;
      }
      ctx.drawImage(img, sx, sy, frameW, frameH, 0, 0, c.width, c.height);
      item.appendChild(c);
      item.appendChild(el('span', null, `F${pad(i, 2)}`));
      item.addEventListener('click', () => {
        S.playing = false;
        setFrame(i);
      });
      strip.appendChild(item);
      filmItems.push({ idx: i, el: item });
    }
    updateFilmstripActive(info.idx);
  }

  function updateFilmstripActive(idx) {
    for (const it of filmItems) it.el.classList.toggle('is-active', it.idx === idx);
  }

  // --- scale strip ----------------------------------------------------------
  function buildScaleStrip() {
    const strip = $('scaleStrip');
    strip.innerHTML = '';
    for (const scale of DATA.scales) {
      const item = el('div', 'scale-item');
      const box = el('div', 'scale-box');
      const c = document.createElement('canvas');
      c.width = 192; c.height = 208;
      c.style.width = scale + 'px';
      c.style.height = Math.round((scale * 208) / 192) + 'px';
      c.setAttribute('aria-label', `Gizmo a ${scale} píxeles`);
      box.appendChild(c);
      item.appendChild(box);
      item.appendChild(el('b', null, `${scale} px`));
      strip.appendChild(item);
    }
  }

  // --- overlays / size ------------------------------------------------------
  function positionOverlays() {
    const canvas = $('stageCanvas');
    const stage = $('stage');
    const pg = $('pixelGridOverlay');
    const sa = $('safeAreaOverlay');
    if (!canvas || !stage) return;
    const pw = canvas.clientWidth;
    const ph = canvas.clientHeight;
    if (!pw || !ph) return;
    const sr = stage.getBoundingClientRect();
    const cr = canvas.getBoundingClientRect();
    const left = cr.left - sr.left;
    const top = cr.top - sr.top;
    pg.classList.toggle('is-on', S.pixelGrid);
    pg.style.left = left + 'px';
    pg.style.top = top + 'px';
    pg.style.width = pw + 'px';
    pg.style.height = ph + 'px';
    // logical safe margin: 2 logical pixels on each side (96x104)
    const mx = (pw * 2) / 96;
    const my = (ph * 2) / 104;
    sa.classList.toggle('is-on', S.safeArea);
    sa.style.left = (left + mx) + 'px';
    sa.style.top = (top + my) + 'px';
    sa.style.width = (pw - 2 * mx) + 'px';
    sa.style.height = (ph - 2 * my) + 'px';
  }

  function applySize() {
    const w = S.size;
    const h = Math.round((w * 208) / 192);
    const canvas = $('stageCanvas');
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    $('sizeOut').textContent = w + ' px';
    const range = $('sizeRange');
    range.value = String(w);
    document.querySelectorAll('#sizePresets button').forEach((b) => {
      b.classList.toggle('is-active', parseInt(b.dataset.size, 10) === w);
    });
    requestAnimationFrame(positionOverlays);
  }

  // --- controls -------------------------------------------------------------
  function setBg(bg) {
    S.bg = bg;
    document.querySelectorAll('#bgControl button').forEach((b) => b.classList.toggle('is-active', b.dataset.bg === bg));
    $('stage').className = `stage bg-${bg}`;
  }

  function setFps(value) {
    let v = Number(value);
    if (!Number.isFinite(v)) v = 30;
    v = Math.max(1, Math.min(60, Math.round(v)));
    S.fps = v;
    $('fpsRange').value = String(v);
    $('fpsNumber').value = String(v);
    if (S.mode === 'smooth') {
      $('fpsHint').textContent = '1–60 · timeline 30 FPS';
    } else {
      const tempo = 30 / v;
      $('fpsHint').textContent = v === 30
        ? '30 = tiempo real (holds del manifiesto)'
        : `holds × ${tempo.toFixed(2)} · 30 = tiempo real`;
    }
    if (!S.playing) renderFrame();
    else updateInspector(getFrameInfo());
  }

  function resetClock() {
    S.smoothAccum = 0;
    S.holdElapsedWall = 0;
  }

  function setFrame(idx) {
    const info = getFrameInfo();
    S.frameIdx = Math.max(0, Math.min(info.n - 1, idx));
    resetClock();
    renderFrame();
  }

  function stepFrame(delta) {
    S.playing = false;
    updatePlayButton();
    const info = getFrameInfo();
    S.frameIdx = ((info.idx + delta) % info.n + info.n) % info.n;
    resetClock();
    renderFrame();
  }

  function updatePlayButton() {
    const btn = $('playBtn');
    btn.textContent = S.playing ? '❚❚ Pausa' : '▶ Reproducir';
    btn.setAttribute('aria-label', S.playing ? 'Pausar animación' : 'Reproducir animación');
    $('orcaPetCanvas').classList.toggle('is-bobbing', S.mode === 'orca' && S.playing);
  }

  function togglePlay() {
    S.playing = !S.playing;
    if (S.playing) resetClock();
    updatePlayButton();
  }

  function updateStateButtons() {
    document.querySelectorAll('.state-btn').forEach((b) => {
      const on = b.dataset.state === S.state;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  let syncSeq = 0;
  async function syncCurrent() {
    const token = ++syncSeq;
    const info = getFrameInfo();
    // clamp frame index for the new source
    S.frameIdx = Math.min(S.frameIdx, info.n - 1);
    try {
      await ensureImage(DATA.native.sheet);
      nativeImg = await ensureImage(DATA.native.sheet);
      if (S.mode === 'smooth') await ensureStateImage(info.state);
    } catch (err) {
      showError(err);
      return;
    }
    if (token !== syncSeq) return;
    updateStageVisibility();
    await rebuildFilmstrip();
    if (token !== syncSeq) return;
    await renderFrame();
    updatePlayButton();
  }

  function selectState(name) {
    if (!stateByName.has(name)) return;
    S.state = name;
    S.frameIdx = 0;
    resetClock();
    updateStateButtons();
    updateStageVisibility();
    syncCurrent();
  }
  function setMode(mode) {
    if (!['smooth', 'native', 'orca'].includes(mode)) return;
    S.mode = mode;
    S.frameIdx = 0;
    resetClock();
    updateStageVisibility();
    if (mode !== 'smooth') setFps(S.fps);
    else $('fpsHint').textContent = '1–60 · timeline 30 FPS';
    syncCurrent();
  }
  function restart() {
    S.frameIdx = 0;
    resetClock();
    renderFrame();
  }

  function showError(err) {
    console.error(err);
    const notice = $('stageNotice');
    notice.hidden = false;
    notice.textContent = 'Error cargando recursos locales: ' + err.message + '. Ejecuta "python scripts/build.py all" y sirve la carpeta con "python scripts/preview_server.py".';
  }

  // --- build static UI ------------------------------------------------------
  function buildStateList() {
    const list = $('stateList');
    $('stateCount').textContent = `${DATA.states.length} estados`;
    DATA.states.forEach((st, i) => {
      const btn = el('button', 'state-btn');
      btn.type = 'button';
      btn.dataset.state = st.name;
      btn.title = st.description;
      btn.setAttribute('role', 'listitem');
      btn.appendChild(el('span', 'state-idx', String(i + 1).padStart(2, '0')));
      const main = el('span', 'state-main');
      main.appendChild(el('span', 'state-name', st.label));
      main.appendChild(el('span', 'state-meta', `${st.frames} f · ${st.durationS.toFixed(1)} s`));
      btn.appendChild(main);
      const tags = el('span', 'state-tags');
      const playable = DATA.native.playableInOrca.includes(st.name);
      if (playable) tags.appendChild(el('span', 'tag tag-orca', 'ORCA'));
      if (st.inCodexContract && !playable) tags.appendChild(el('span', 'tag tag-codex', 'CODEX'));
      if (!st.nativePlayable || st.name === 'sleeping') tags.appendChild(el('span', 'tag tag-fps', '30FPS'));
      btn.appendChild(tags);
      btn.addEventListener('click', () => selectState(st.name));
      list.appendChild(btn);
    });
  }

  function buildPalette() {
    const strip = $('paletteStrip');
    $('paletteCount').textContent = `${DATA.palette.length} colores`;
    for (const hex of DATA.palette) {
      const sw = el('span', 'palette-swatch');
      sw.style.background = hex;
      sw.title = hex.toUpperCase();
      strip.appendChild(sw);
    }
  }

  function bindControls() {
    $('playBtn').addEventListener('click', togglePlay);
    $('prevBtn').addEventListener('click', () => stepFrame(-1));
    $('nextBtn').addEventListener('click', () => stepFrame(1));
    $('restartBtn').addEventListener('click', restart);
    $('frameRange').addEventListener('input', (e) => {
      S.playing = false;
      updatePlayButton();
      setFrame(parseInt(e.target.value, 10) || 0);
    });
    $('fpsRange').addEventListener('input', (e) => setFps(e.target.value));
    $('fpsNumber').addEventListener('change', (e) => setFps(e.target.value));
    $('sizeRange').addEventListener('input', (e) => { S.size = parseInt(e.target.value, 10) || 192; applySize(); });
    $('sizePresets').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-size]');
      if (!b) return;
      S.size = parseInt(b.dataset.size, 10);
      applySize();
    });
    $('bgControl').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-bg]');
      if (b) setBg(b.dataset.bg);
    });
    $('modeTabs').addEventListener('click', (e) => {
      const b = e.target.closest('button[data-mode]');
      if (b) setMode(b.dataset.mode);
    });
    $('sheetGridToggle').addEventListener('change', (e) => {
      S.sheetGrid = e.target.checked;
      drawSheet(getFrameInfo());
    });
    $('pixelGridToggle').addEventListener('change', (e) => {
      S.pixelGrid = e.target.checked;
      positionOverlays();
    });
    $('safeAreaToggle').addEventListener('change', (e) => {
      S.safeArea = e.target.checked;
      positionOverlays();
    });
    $('sheetCanvas').addEventListener('click', (e) => {
      const canvas = $('sheetCanvas');
      const r = canvas.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * canvas.width;
      const y = ((e.clientY - r.top) / r.height) * canvas.height;
      const row = Math.max(0, Math.min(DATA.native.rows - 1, Math.floor(y / (canvas.height / DATA.native.rows))));
      const col = Math.max(0, Math.min(DATA.native.cols - 1, Math.floor(x / (canvas.width / DATA.native.cols))));
      const st = stateByRow.get(row);
      if (!st) return;
      const anim = DATA.native.manifest.animations[nativeInfoFor(st).rowName];
      if (col >= anim.frames) return;
      if (S.mode !== 'native') {
        S.mode = 'native';
        S.frameIdx = Math.min(col, anim.frames - 1);
        resetClock();
        updateStageVisibility();
        $('fpsHint').textContent = S.fps === 30 ? '30 = tiempo real (holds del manifiesto)' : `holds × ${(30 / S.fps).toFixed(2)} · 30 = tiempo real`;
      }
      S.state = st.name;
      S.playing = false;
      S.frameIdx = Math.min(col, anim.frames - 1);
      resetClock();
      updateStateButtons();
      updatePlayButton();
      syncCurrent();
    });
    window.addEventListener('resize', () => requestAnimationFrame(positionOverlays));
    window.addEventListener('keydown', (e) => {
      const tag = (e.target && e.target.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); stepFrame(-1); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); stepFrame(1); }
      else if (e.key.toLowerCase() === 'r') { e.preventDefault(); restart(); }
    });
  }

  // --- animation loop -------------------------------------------------------
  function tick(ts) {
    const dt = S.lastTs ? Math.min(120, ts - S.lastTs) : 16.667;
    S.lastTs = ts;
    let changed = false;
    if (S.playing) {
      if (S.mode === 'smooth') {
        const st = selectedState();
        S.smoothAccum += (dt / 1000) * S.fps;
        while (S.smoothAccum >= 1) {
          S.smoothAccum -= 1;
          S.frameIdx = (S.frameIdx + 1) % st.frames;
          changed = true;
        }
      } else {
        let remaining = S.holdElapsedWall + dt;
        const tempo = 30 / S.fps;
        let guard = 0;
        while (guard++ < 40) {
          const info = getFrameInfo();
          const holdWall = info.holdMs * tempo;
          if (remaining >= holdWall) {
            remaining -= holdWall;
            S.frameIdx = (S.frameIdx + 1) % info.n;
            changed = true;
          } else break;
        }
        S.holdElapsedWall = remaining;
      }
    }
    if (changed) renderFrame();
    requestAnimationFrame(tick);
  }

  async function init() {
    buildStateList();
    buildPalette();
    buildScaleStrip();
    bindControls();
    $('bgControl').querySelectorAll('button').forEach((b) => b.classList.toggle('is-active', b.dataset.bg === S.bg));
    $('sheetGridToggle').checked = S.sheetGrid;
    $('pixelGridToggle').checked = S.pixelGrid;
    $('safeAreaToggle').checked = S.safeArea;
    updateStageVisibility();
    updateStateButtons();
    setModeInstantUI();
    try {
      nativeImg = await ensureImage(DATA.native.sheet);
      if (S.mode === 'smooth') await ensureStateImage(selectedState());
      else await ensureImage(DATA.native.sheet);
    } catch (err) {
      showError(err);
    }
    const info = getFrameInfo();
    S.frameIdx = Math.min(S.frameIdx, info.n - 1);
    applySize();
    setBg(S.bg);
    setFps(S.fps);
    updatePlayButton();
    await syncCurrent();
    requestAnimationFrame(tick);
  }

  function setModeInstantUI() {
    document.querySelectorAll('#modeTabs button').forEach((b) => {
      const on = b.dataset.mode === S.mode;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    $('stage').hidden = S.mode === 'orca';
    $('orcaMock').hidden = S.mode !== 'orca';
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

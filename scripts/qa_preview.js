#!/usr/bin/env node
/*
 * Optional Playwright QA for the local preview.
 * Requires Playwright on NODE_PATH (or `npm i -D playwright`) and Chromium installed.
 *
 *   python scripts/preview_server.py --port 8765 --no-open &
 *   NODE_PATH=<playwright node_modules> node scripts/qa_preview.js
 *
 * Captures screenshots into docs/screenshots/ and fails on console errors or
 * broken interactions. No network access beyond 127.0.0.1 is needed.
 */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const BASE = process.env.PREVIEW_URL || 'http://127.0.0.1:8765/preview/';
const OUT = path.resolve(__dirname, '..', 'docs', 'screenshots');
fs.mkdirSync(OUT, { recursive: true });

const results = [];
function check(name, cond, detail = '') {
  results.push({ name, ok: !!cond, detail });
  if (!cond) console.error(`FAIL  ${name} ${detail}`);
  else console.log(`ok    ${name}${detail ? ' — ' + detail : ''}`);
}

(async () => {
  const launchOpts = { headless: true };
  if (process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE) launchOpts.executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE;
  const browser = await chromium.launch(launchOpts);
  const context = await browser.newContext({ viewport: { width: 1600, height: 1100 }, deviceScaleFactor: 1 });
  const page = await context.newPage();
  const consoleErrors = [];
  const pageErrors = [];
  const failedRequests = [];
  page.on('console', (msg) => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });
  page.on('pageerror', (err) => pageErrors.push(String(err)));
  page.on('requestfailed', (req) => failedRequests.push(`${req.url()} :: ${req.failure() && req.failure().errorText}`));
  const httpErrors = [];
  page.on('response', (res) => { if (res.status() >= 400) httpErrors.push(`${res.status()} ${res.url()}`); });

  await page.goto(BASE, { waitUntil: 'load' });
  await page.waitForSelector('.state-btn');
  await page.waitForFunction(() => document.querySelectorAll('.state-btn').length === 10);
  await page.waitForFunction(() => {
    const c = document.getElementById('stageCanvas');
    if (!c) return false;
    const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
    let n = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
    return n > 500;
  }, null, { timeout: 10000 });
  await page.waitForTimeout(400);

  check('10 estados listados', await page.locator('.state-btn').count() === 10);
  check('escenario con píxeles visibles', true);
  check('data.js carga timeline 30 FPS', (await page.evaluate(() => window.GIZMO_PREVIEW_DATA.timelineFps)) === 30);

  check('paleta de 51 colores renderizada', await page.locator('.palette-swatch').count() === 51);

  // 1. Idle 30 FPS screenshot
  await page.screenshot({ path: path.join(OUT, 'preview-idle-30fps.png') });

  // 2. State switch + transport
  await page.locator('.state-btn[data-state="waiting"]').click();
  await page.waitForFunction(() => document.getElementById('infoState').textContent === 'waiting');
  check('cambio a waiting', (await page.textContent('#infoClip')).includes('90 fotogramas'), await page.textContent('#infoClip'));
  await page.locator('#playBtn').click();
  const pausedLabel = await page.textContent('#playBtn');
  check('botón pausa cambia a Reproducir', pausedLabel.includes('Reproducir'), pausedLabel.trim());
  const beforeFrame = await page.textContent('#hudFrame');
  await page.locator('#nextBtn').click();
  const afterFrame = await page.textContent('#hudFrame');
  check('avanzar fotograma', beforeFrame !== afterFrame, `${beforeFrame} -> ${afterFrame}`);
  await page.locator('#restartBtn').click();
  check('reiniciar a fotograma 0', (await page.textContent('#hudFrame')).startsWith('F 000'));
  await page.locator('#frameRange').evaluate((el) => { el.value = '45'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  check('scrubber a fotograma 45', (await page.textContent('#frameRange')).value === '45' || (await page.inputValue('#frameRange')) === '45', await page.inputValue('#frameRange'));

  // 3. FPS control
  await page.locator('#fpsNumber').fill('60');
  await page.locator('#fpsNumber').dispatchEvent('change');
  check('FPS 60 aplicado', (await page.inputValue('#fpsNumber')) === '60', await page.textContent('#infoFps'));
  check('duración 16.67 ms a 60 FPS', (await page.textContent('#infoDelay')).includes('16.67'), await page.textContent('#infoDelay'));
  await page.locator('#fpsNumber').fill('1');
  await page.locator('#fpsNumber').dispatchEvent('change');
  check('FPS 1 aplicado', (await page.inputValue('#fpsNumber')) === '1', await page.textContent('#infoFps'));
  await page.locator('#fpsNumber').fill('30');
  await page.locator('#fpsNumber').dispatchEvent('change');

  // 4. Background / size / overlays
  await page.locator('#bgControl button[data-bg="light"]').click();
  check('fondo claro', (await page.getAttribute('#stage', 'class')).includes('bg-light'));
  await page.locator('#bgControl button[data-bg="transparent"]').click();
  check('fondo transparente', (await page.getAttribute('#stage', 'class')).includes('bg-transparent'));
  await page.locator('#bgControl button[data-bg="dark"]').click();
  await page.locator('#sizePresets button[data-size="208"]').click();
  check('tamaño 208 px', await page.evaluate(() => getComputedStyle(document.getElementById('stageCanvas')).width === '208px'), await page.evaluate(() => getComputedStyle(document.getElementById('stageCanvas')).width));
  await page.locator('#sizePresets button[data-size="360"]').click();
  check('tamaño 360 px', await page.evaluate(() => getComputedStyle(document.getElementById('stageCanvas')).width === '360px'));
  await page.locator('#sizePresets button[data-size="192"]').click();
  await page.locator('#pixelGridToggle').check();
  check('cuadrícula de píxeles visible', await page.locator('#pixelGridOverlay.is-on').count() === 1);
  await page.locator('#safeAreaToggle').check();
  check('margen de seguridad visible', await page.locator('#safeAreaOverlay.is-on').count() === 1);
  await page.locator('#pixelGridToggle').uncheck();
  await page.locator('#safeAreaToggle').uncheck();

  // 5. Native mode + native sprite for waiting
  await page.locator('.mode-tabs button[data-mode="native"]').click();
  await page.waitForFunction(() => document.getElementById('hudMode').textContent === 'NATIVO');
  await page.waitForTimeout(150);
  check('modo nativo activo', (await page.textContent('#hudMode')) === 'NATIVO');
  check('waiting nativo fila 6', (await page.textContent('#infoCell')).startsWith('fila 6'), await page.textContent('#infoCell'));
  check('avisos nativos ocultos para waiting', await page.locator('#stageNotice').isHidden());
  await page.screenshot({ path: path.join(OUT, 'preview-native-waiting.png') });

  // 6. Sleeping: only 30 FPS; native fallback notice
  await page.locator('.state-btn[data-state="sleeping"]').click();
  await page.waitForFunction(() => document.getElementById('infoState').textContent === 'sleeping');
  await page.waitForTimeout(150);
  check('aviso sleeping sin fila nativa', await page.locator('#stageNotice').isVisible(), (await page.textContent('#stageNotice')).slice(0, 80));
  await page.locator('.mode-tabs button[data-mode="smooth"]').click();
  await page.waitForFunction(() => document.getElementById('hudMode').textContent === '30 FPS');
  check('sleeping en 30 FPS tiene 180 fotogramas', (await page.textContent('#infoClip')).includes('180 fotogramas'), await page.textContent('#infoClip'));
  await page.locator('#frameRange').evaluate((el) => { el.value = '45'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.screenshot({ path: path.join(OUT, 'preview-sleeping-30fps.png') });

  // 7. Driving state: running at laptop
  await page.locator('.state-btn[data-state="running"]').click();
  await page.waitForFunction(() => document.getElementById('infoState').textContent === 'running');
  await page.locator('#frameRange').evaluate((el) => { el.value = '20'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForTimeout(200);
  await page.screenshot({ path: path.join(OUT, 'preview-running-30fps.png') });

  // 8. Light background + scale strip
  await page.locator('.state-btn[data-state="review"]').click();
  await page.waitForFunction(() => document.getElementById('infoState').textContent === 'review');
  await page.locator('#bgControl button[data-bg="light"]').click();
  await page.locator('#frameRange').evaluate((el) => { el.value = '17'; el.dispatchEvent(new Event('input', { bubbles: true })); });
  await page.waitForTimeout(250);
  await page.screenshot({ path: path.join(OUT, 'preview-review-light.png') });
  await page.locator('#bgControl button[data-bg="dark"]').click();

  // 8b. Dedicated scale comparison screenshot
  await page.locator('.scales-panel').scrollIntoViewIfNeeded();
  await page.waitForTimeout(150);
  await page.screenshot({ path: path.join(OUT, 'preview-scales.png') });
  check('comparación de escalas visible', await page.locator('#scaleStrip .scale-item').count() === 4, `${await page.locator('#scaleStrip .scale-item').count()} escalas`);
  await page.evaluate(() => window.scrollTo(0, 0));

  // 9. Sheet click jumps to native row (review = row 8)
  const box = await page.locator('#sheetCanvas').boundingBox();
  const clickX = box.x + box.width * (2.5 / 8);
  const clickY = box.y + box.height * (8.5 / 9);
  await page.locator('#sheetCanvas').click({ position: { x: clickX - box.x, y: clickY - box.y } });
  await page.waitForFunction(() => document.getElementById('hudMode').textContent === 'NATIVO' && document.getElementById('infoState').textContent === 'review', null, { timeout: 5000 });
  check('clic en spritesheet selecciona review nativo', (await page.textContent('#infoCell')).startsWith('fila 8'), await page.textContent('#infoCell'));

  // 10. Orca corner simulation
  await page.locator('.mode-tabs button[data-mode="orca"]').click();
  await page.waitForFunction(() => document.getElementById('orcaMock') && !document.getElementById('orcaMock').hidden);
  await page.waitForFunction(() => document.getElementById('hudMode').textContent === 'ORCA');
  await page.locator('.state-btn[data-state="running"]').click();
  await page.waitForFunction(() => document.getElementById('infoState').textContent === 'running');
  await page.waitForTimeout(500);
  check('simulación Orca visible', await page.locator('#orcaMock').isVisible());
  check('mascota Orca dibujada', await page.evaluate(() => {
    const c = document.getElementById('orcaPetCanvas'); const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++; return n > 500;
  }));
  check('Orca usa fila 7 (running)', (await page.textContent('#infoCell')).startsWith('fila 7'), await page.textContent('#infoCell'));
  await page.screenshot({ path: path.join(OUT, 'preview-orca-corner.png') });

  // 11. Orca fallback label for sleeping
  await page.locator('.state-btn[data-state="sleeping"]').click();
  await page.waitForTimeout(200);
  check('Orca avisa fallback sleeping', (await page.textContent('#orcaPetLabel')).includes('no existe en nativo'), await page.textContent('#orcaPetLabel'));
  await page.locator('.mode-tabs button[data-mode="smooth"]').click();
  await page.locator('.state-btn[data-state="idle"]').click();

  // 12. Verify animated WebP and APNG actually load/animate in Chromium
  await page.setContent(`<!doctype html><html><body style="margin:0;background:#111">
    <img id="w30" src="http://127.0.0.1:8765/dist/gizmo-idle-30fps.webp" style="image-rendering:pixelated">
    <img id="p30" src="http://127.0.0.1:8765/dist/gizmo-idle-30fps.png" style="image-rendering:pixelated">
    <img id="pvw" src="http://127.0.0.1:8765/dist/gizmo-preview.gif" style="image-rendering:pixelated">
    <img id="pall" src="http://127.0.0.1:8765/dist/gizmo-all-30fps.png" style="image-rendering:pixelated">
    <img id="wall" src="http://127.0.0.1:8765/dist/gizmo-all-30fps.webp" style="image-rendering:pixelated">
  </body></html>`, { waitUntil: 'load' });
  const media = await page.evaluate(async () => {
    const out = {};
    for (const id of ['w30', 'p30', 'pvw', 'pall', 'wall']) {
      const im = document.getElementById(id);
      try { await im.decode(); } catch (e) { out[id] = { error: String(e) }; continue; }
      out[id] = { w: im.naturalWidth, h: im.naturalHeight, complete: im.complete };
    }
    return out;
  });
  check('WebP animado 30fps carga en Chromium (192×208)', media.w30 && media.w30.w === 192 && media.w30.h === 208, JSON.stringify(media.w30));
  check('APNG 30fps carga en Chromium (192×208)', media.p30 && media.p30.w === 192 && media.p30.h === 208, JSON.stringify(media.p30));
  check('APNG todo-en-uno carga en Chromium (192×208)', media.pall && media.pall.w === 192 && media.pall.h === 208, JSON.stringify(media.pall));
  check('WebP todo-en-uno carga en Chromium (192×208)', media.wall && media.wall.w === 192 && media.wall.h === 208, JSON.stringify(media.wall));
  check('GIF preview carga en Chromium (460×500)', media.pvw && media.pvw.w === 460 && media.pvw.h === 500, JSON.stringify(media.pvw));

  check('sin errores de consola', consoleErrors.length === 0, consoleErrors.join(' | '));
  check('sin excepciones de página', pageErrors.length === 0, pageErrors.join(' | '));
  check('sin peticiones fallidas', failedRequests.length === 0, failedRequests.join(' | '));
  check('sin respuestas HTTP 4xx/5xx', httpErrors.length === 0, httpErrors.join(' | '));

  await browser.close();
  const failed = results.filter((r) => !r.ok);
  fs.writeFileSync(path.join(OUT, 'qa-results.json'), JSON.stringify({ url: BASE, checks: results, consoleErrors, pageErrors, failedRequests, httpErrors }, null, 2) + '\n');
  console.log(`\n${results.length - failed.length}/${results.length} checks passed; screenshots in docs/screenshots/`);
  process.exit(failed.length ? 1 : 0);
})().catch((err) => { console.error(err); process.exit(2); });

// Records demo.html into docs/*.gif (English) and docs/zh/*.gif (Chinese).
//   node docs/demo/record.mjs              all four GIFs
//   node docs/demo/record.mjs --still DIR  one PNG every 3 seconds, to check the layout
// Needs Microsoft Edge (or set BROWSER to a Chromium path) and ffmpeg on PATH. No npm packages.
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url)), docs = path.dirname(here);
const still = process.argv[2] === '--still' ? path.resolve(process.argv[3]) : null;
const FPS = 16, W = 880, H = 560, SCALE = 1.5;
const browser = process.env.BROWSER || ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].find(p => fs.existsSync(p));
const tmp = fs.mkdtempSync(path.join(process.env.DEMO_TMP || os.tmpdir(), 'handoff-demo-'));
const sleep = ms => new Promise(r => setTimeout(r, ms));

const port = 9300 + Math.floor(Math.random() * 500);
const proc = spawn(browser, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${path.join(tmp, 'profile')}`,
  '--no-first-run', '--hide-scrollbars', 'about:blank'], { stdio: 'ignore' });
let page;
for (let i = 0; i < 60 && !page; i++) {
  try { page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'); } catch { }
  if (!page) await sleep(250);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let id = 0;
const pending = new Map();
ws.addEventListener('message', e => { const m = JSON.parse(e.data); pending.get(m.id)?.(m); pending.delete(m.id); });
const send = (method, params = {}) => new Promise(r => { pending.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async expression => {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails));
  return r.result.result.value;
};

try {
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: SCALE, mobile: false });
  for (const lang of ['en', 'zh']) for (const scene of ['switch', 'relay']) {
    await send('Page.navigate', { url: `${pathToFileURL(path.join(here, 'demo.html'))}?scene=${scene}&lang=${lang}&t=0` });
    await sleep(600);
    await run('document.fonts.ready.then(() => 1)');
    const end = await run('DURATION'), dir = still || path.join(tmp, `${lang}-${scene}`);
    fs.mkdirSync(dir, { recursive: true });
    const step = still ? 3 : 1 / FPS;
    for (let i = 0; i * step < end; i++) {
      const t = still ? i * step + 2.5 : i * step;
      // Content must never run into the input box.
      const over = await run(`render(${t}); [...document.querySelectorAll('.win')].some(w => w.querySelector('.body').getBoundingClientRect().bottom > w.querySelector('.in').getBoundingClientRect().top)`);
      if (over && !i) console.warn(`${lang} ${scene}: text overlaps the input box`);
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      fs.writeFileSync(path.join(dir, (still ? `${lang}-${scene}-` : '') + String(i).padStart(4, '0') + '.png'), Buffer.from(shot.result.data, 'base64'));
    }
    if (still) continue;
    const out = path.join(docs, lang === 'zh' ? 'zh' : '', `${scene}.gif`);
    fs.mkdirSync(path.dirname(out), { recursive: true });
    const r = spawnSync('ffmpeg', ['-y', '-v', 'error', '-framerate', String(FPS), '-i', path.join(dir, '%04d.png'), '-filter_complex',
      '[0]split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=none:diff_mode=rectangle', '-loop', '0', out], { stdio: 'inherit' });
    if (r.status) throw new Error('ffmpeg failed');
    console.log(`${path.relative(docs, out)}  ${end}s  ${(fs.statSync(out).size / 1024).toFixed(0)} KB`);
  }
} finally {
  ws.close();
  proc.kill();
  await sleep(800);
  try { fs.rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); } catch { console.warn(`Could not delete ${tmp}`); }
}
process.exit(0);

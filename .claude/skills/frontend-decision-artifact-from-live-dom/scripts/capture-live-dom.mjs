// Read-only capture of live Eventar pages for a decision Artifact.
// Usage: node capture-live-dom.mjs <out-dir> <path> [<path> ...]
// Env: BASE_URL (default http://localhost:3100), PW_REQUIRE_FROM (a directory whose node_modules holds playwright).
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';

const require = createRequire(process.env.PW_REQUIRE_FROM ?? import.meta.url);
const { chromium } = require('playwright');
const [outDir, ...paths] = process.argv.slice(2);
const base = process.env.BASE_URL ?? 'http://localhost:3100';
fs.mkdirSync(outDir, { recursive: true });

const browser = await chromium.launch({ channel: 'chrome', headless: true });
for (const p of paths) {
  const ctx = await browser.newContext({ viewport: { width: 375, height: 760 }, reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  await page.routeWebSocket(/realtime/, (ws) => ws.close());
  await page.goto(base + p, { waitUntil: 'networkidle' });
  await page.waitForTimeout(900);
  const d = await page.evaluate(() => {
    const body = document.body.cloneNode(true);
    body.querySelectorAll('script,next-route-announcer,template,nextjs-portal').forEach((n) => n.remove());
    body.querySelectorAll('input,textarea').forEach((e) => e.setAttribute('value', e.value));
    let css = '';
    for (const s of document.styleSheets) {
      try {
        for (const r of s.cssRules) {
          let t = r.cssText;
          if (r.type === 5) t = t.replace(/url\("([^"]+)"\)/g, (m, u) => 'url("' + new URL(u, s.href || location.href).href + '")');
          css += t + '\n';
        }
      } catch {}
    }
    return { html: body.innerHTML, htmlClass: document.documentElement.className, bodyClass: document.body.className, css };
  });
  fs.writeFileSync(path.join(outDir, p.replace(/\W+/g, '_') + '.json'), JSON.stringify(d));
  console.log(p, d.html.length, 'chars');
  await ctx.close();
}
await browser.close();

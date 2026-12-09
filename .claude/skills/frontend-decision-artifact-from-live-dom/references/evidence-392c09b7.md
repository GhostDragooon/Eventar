const browser = await chromium.launch({ channel: 'chrome', headless: true });
for (const [name, who, path] of pages) {
  const c = await browser.newContext({ viewport: { width: 1100, height: 900 }, reducedMotion: 'reduce' });
  if (who !== 'anon') await c.addCookies(JSON.parse(fs.readFileSync(S + (who === 'att' ? 'rt-cookie-att.json' : 'rt-cookie.json'))).cookies.map((k) => ({ ...k, domain: 'localhost', path: '/' })));
  const p = await c.newPage();
  await p.routeWebSocket(/realtime/, (ws) => ws.close());
  await p.goto(B + path, { waitUntil: 'networkidle' });
  await p.waitForTimeout(900);
  const d = await p.evaluate(() => {
    const body = document.body.cloneNode(true);
    body.querySelectorAll('script,next-route-announcer,template').forEach((n) => n.remove());
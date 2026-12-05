const { chromium } = require('playwright');
const W = 1440, H = 900;
const STILL = process.argv[2] === 'still';
(async () => {
  const b = await chromium.launch();
  const w = await b.newPage({ viewport: { width: W, height: H } });
  await w.goto('http://localhost:8502', { waitUntil: 'networkidle' });
  await w.waitForFunction(() => !document.body.innerText.includes('Grok is reading'), null, { timeout: 400000 });
  await w.close();
  const ctx = await b.newContext(STILL ? { viewport: { width: W, height: H } } :
    { viewport: { width: W, height: H }, recordVideo: { dir: '/tmp/claude-0/s/437043793757/scratchpad/vid2', size: { width: W, height: H } } });
  const p = await ctx.newPage();
  const tStart = Date.now();
  // black cover while the page loads, so the video starts clean
  await p.addInitScript(() => { const s = document.createElement('style'); s.textContent = 'html{background:#05080f}'; document.documentElement.appendChild(s); });
  await p.goto('http://localhost:8502', { waitUntil: 'networkidle' });
  await p.waitForFunction(() => document.body.innerText.includes('reports read'), null, { timeout: 400000 });
  await p.addStyleTag({ content: `
    .stApp{transform-origin:0 0;transition:transform 1s cubic-bezier(.65,0,.35,1)}
    #dim{position:fixed;inset:0;z-index:2147483640;pointer-events:none;transition:opacity .6s;opacity:0}
    #cap{position:fixed;left:0;right:0;bottom:0;z-index:2147483647;padding:70px 80px 46px;text-align:left;
      background:linear-gradient(to top,rgba(3,6,12,.97) 55%,rgba(3,6,12,0));color:#fff;transition:opacity .4s;opacity:0;pointer-events:none}
    #cap b{display:block;font:700 44px/1.2 Inter,Segoe UI,Arial,sans-serif;letter-spacing:-.01em}
    #cap span{display:block;font:400 24px/1.4 Inter,Segoe UI,Arial,sans-serif;color:#9fc3dd;margin-top:10px}
    #card{position:fixed;inset:0;z-index:2147483647;background:radial-gradient(circle at 30% 20%,#0d2236,#04070d 70%);
      display:flex;flex-direction:column;align-items:flex-start;justify-content:center;padding:0 140px;color:#fff;
      font-family:Inter,Segoe UI,Arial,sans-serif;transition:opacity .7s;pointer-events:none}
    #card h1{font-size:64px;line-height:1.15;margin:0;font-weight:800;letter-spacing:-.02em;max-width:1100px}
    #card h1 em{font-style:normal;color:#4fc3f7}
    #card p{font-size:26px;color:#8fb1c9;margin:26px 0 0}` });
  const t0 = (Date.now() - tStart) / 1000;
  const sleep = ms => p.waitForTimeout(ms);
  const card = (html) => p.evaluate(h => { let c = document.getElementById('card'); if (!c) { c = document.createElement('div'); c.id = 'card'; document.documentElement.appendChild(c); } c.innerHTML = h; c.style.opacity = 1; }, html);
  const hideCard = () => p.evaluate(() => { const c = document.getElementById('card'); if (c) c.style.opacity = 0; });
  const cap = (t, s = '') => p.evaluate(([t, s]) => { let c = document.getElementById('cap'); if (!c) { c = document.createElement('div'); c.id = 'cap'; document.documentElement.appendChild(c); }
    c.innerHTML = `<b>${t}</b>` + (s ? `<span>${s}</span>` : ''); c.style.opacity = t ? 1 : 0; }, [t, s]);
  const scrollTop = () => p.evaluate(() => document.querySelectorAll('*').forEach(e => { if (e.scrollTop > 0) e.scrollTop = 0; }));
  // zoom the whole app so box (viewport coords) fills the screen above the caption, and dim everything else
  const focus = async (boxes, maxS = 2.2) => {
    const bb = boxes.reduce((a, c) => ({ x1: Math.min(a.x1, c.x), y1: Math.min(a.y1, c.y), x2: Math.max(a.x2, c.x + c.width), y2: Math.max(a.y2, c.y + c.height) }),
      { x1: 1e9, y1: 1e9, x2: -1e9, y2: -1e9 });
    const pad = 18, x = bb.x1 - pad, y = bb.y1 - pad, w = bb.x2 - bb.x1 + 2 * pad, h = bb.y2 - bb.y1 + 2 * pad;
    const availH = H - 230, s = Math.min(maxS, (W * 0.86) / w, (availH * 0.9) / h);
    const tx = W / 2 - (x + w / 2) * s, ty = availH / 2 - (y + h / 2) * s;
    await p.evaluate(([tx, ty, s, x, y, w, h]) => {
      document.querySelector('.stApp').style.transform = `translate(${tx}px,${ty}px) scale(${s})`;
      let d = document.getElementById('dim'); if (!d) { d = document.createElement('div'); d.id = 'dim'; document.documentElement.appendChild(d); }
      const X = x * s + tx, Y = y * s + ty, Wd = w * s, Hd = h * s;
      d.style.background = `linear-gradient(#000,#000) 0 0/100% ${Y}px no-repeat, linear-gradient(#000,#000) 0 ${Y + Hd}px/100% 100% no-repeat,
        linear-gradient(#000,#000) 0 ${Y}px/${X}px ${Hd}px no-repeat, linear-gradient(#000,#000) ${X + Wd}px ${Y}px/100% ${Hd}px no-repeat`;
      d.style.opacity = 0.62;
    }, [tx, ty, s, x, y, w, h]);
    await sleep(1100);
  };
  const unfocus = async () => { await p.evaluate(() => { document.querySelector('.stApp').style.transform = ''; const d = document.getElementById('dim'); if (d) d.style.opacity = 0; }); await sleep(1400); };
  const box = async (loc) => loc.boundingBox();

  // 0 — title
  await card('<h1>Bridge inspection reports pile up<br>faster than engineers can <em>act on them.</em></h1><p>Drawbridge · MassDOT Bridges track</p>');
  if (!STILL) await sleep(4000);
  await hideCard(); await sleep(700);

  // 1 — the inbox
  await cap('Grok read all 99 reports overnight.', 'And checked every finding against the work orders.');
  await sleep(3000);
  await focus([await box(p.getByText('reports read overnight').first()), await box(p.getByText('urgent findings never acted').first())], 2.6);
  await cap('24 urgent findings nobody acted on.', 'Ranked most urgent first.');
  if (STILL) await p.screenshot({ path: '/tmp/claude-0/s/437043793757/scratchpad/still1.png' });
  await sleep(3200);
  await unfocus();

  // 2 — one bridge
  await cap('One of them: I-90 in Boston.', '66,000 vehicles a day · simulated report from the hackathon data');
  const item = p.getByText('B-16-061', { exact: false }).first();
  await focus([await box(item)], 2.2); await sleep(500); await unfocus();
  await item.click(); await sleep(2600);
  await focus([await box(p.getByText('Load path compromised.').first())], 2.1);
  await cap('The inspector: “Load path compromised.”', 'Still rated Fair. 12 work orders since, all routine. No repair.');
  if (STILL) await p.screenshot({ path: '/tmp/claude-0/s/437043793757/scratchpad/still2.png' });
  await sleep(5200);
  await unfocus();

  // 3 — Grok drafts
  await cap('Ask Grok to draft the fix.', '');
  await p.getByRole('button', { name: /Ask Grok/ }).first().click(); await sleep(1500);
  await p.getByRole('button', { name: 'Draft a work order for B-16-061' }).click();
  await p.waitForFunction(() => document.body.innerText.includes('Tools used'), null, { timeout: 90000 });
  await sleep(500);
  const ans = p.locator('[data-testid="stChatMessage"]').last();
  { const a = await box(ans), t = await box(ans.getByText(/^Title:/).first()), c = await box(ans.getByText(/^Cost:/).first());
    await focus([{ x: a.x + 30, y: t.y, width: Math.min(a.width - 40, 820), height: c.y + c.height - t.y }], 1.9); }
  await cap('A ready work order, in seconds.', 'Contractor · Dec 7–21 · $86,000 from real 2026 MassDOT bids · status PENDING');
  if (STILL) await p.screenshot({ path: '/tmp/claude-0/s/437043793757/scratchpad/still3.png' });
  await sleep(5500);
  await unfocus();

  // 4 — engineer decides
  await cap('', '');
  await p.getByText('Act now', { exact: false }).first().click(); await sleep(1500);
  await p.getByText('B-16-061', { exact: false }).first().click(); await sleep(2000);
  const ap = p.getByRole('button', { name: /Approve/ }).first();
  await focus([await box(ap)], 2.6);
  await cap('Only the engineer approves.', '');
  await sleep(2200);
  await unfocus();
  await ap.click(); await sleep(1800);
  await focus([await box(p.getByText(/Decided/).first())], 2.6);
  await cap('Signed and logged.', 'Every question, draft and decision is in the audit trail.');
  if (STILL) await p.screenshot({ path: '/tmp/claude-0/s/437043793757/scratchpad/still4.png' });
  await sleep(3200);
  await unfocus();

  // 5 — end
  await cap('', '');
  await card('<h1>Draw<em>bridge</em></h1><p>Reads every report. Catches what slipped. The engineer decides.</p>');
  await sleep(4200);
  const total = (Date.now() - tStart) / 1000;
  await ctx.close(); await b.close();
  console.log(JSON.stringify({ t0, total }));
})();

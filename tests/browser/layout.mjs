// Browser check of the rendered pages (optional; needs Node and Playwright's Chromium).
//   python3 -m village -c examples/demo-household/village.yaml build --out dist
//   node tests/browser/layout.mjs dist
// For the full page, the card and the public card, at widths from 320 to 1600px:
//   no JavaScript errors, no registered boxes overlap, real name tags do not overlap each other,
//   one hit area per agent on stage, hover and keyboard focus both show that agent's card.
import { chromium } from "playwright";
import { pathToFileURL } from "node:url";
import path from "node:path";
import fs from "node:fs";

const dist = path.resolve(process.argv[2] || "dist");
const pages = ["village.html", "village-card.html", "public/village-card.html"];
const widths = [320, 768, 1166, 1600];
const fail = [];
const browser = await chromium.launch();
for (const f of pages) {
  const file = path.join(dist, f);
  if (!fs.existsSync(file)) { fail.push(`${f}: missing (run village build first)`); continue; }
  for (const w of widths) {
    const page = await browser.newPage({ viewport: { width: w, height: 900 } });
    const errs = [];
    page.on("pageerror", (e) => errs.push(String(e)));
    page.on("console", (m) => { if (m.type() === "error") errs.push(m.text()); });
    await page.goto(pathToFileURL(file).href);
    await page.waitForFunction(() => window.__ready === true, null, { timeout: 5000 });
    const where = `${f} @${w}px`;
    if (errs.length) fail.push(`${where}: JS errors: ${errs.join(" | ")}`);
    const ov = await page.evaluate(() => window.__overlaps());
    if (ov.length) fail.push(`${where}: boxes overlap: ${ov.join(", ")}`);
    const tagClash = await page.evaluate(() => {
      const r = [...document.querySelectorAll(".tag")].map((t) => [t.dataset.id, t.getBoundingClientRect()]);
      const out = [];
      for (let i = 0; i < r.length; i++) for (let j = i + 1; j < r.length; j++) {
        const a = r[i][1], b = r[j][1];
        if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push(r[i][0] + " x " + r[j][0]);
      }
      return out;
    });
    if (tagClash.length) fail.push(`${where}: name tags overlap: ${tagClash.join(", ")}`);
    const n = await page.evaluate(() => [document.querySelectorAll(".hit").length, JSON.parse(document.getElementById("village-data").textContent).dris.length]);
    if (n[0] !== n[1]) fail.push(`${where}: ${n[0]} hit areas for ${n[1]} agents`);
    const ids = await page.evaluate(() => [...document.querySelectorAll(".hit")].map((b) => b.dataset.id));
    const last = ids[ids.length - 1];
    await page.hover(`.hit[data-id="${last}"]`);
    const name = await page.evaluate(() => {
      const full = document.body.dataset.mode === "full";
      const el = full ? document.querySelector("#panel-card .n") : document.querySelector("#tip.on .n");
      return el ? el.textContent : null;
    });
    const want = await page.evaluate((id) => JSON.parse(document.getElementById("village-data").textContent).dris.find((d) => d.id === id).name, last);
    if (name !== want) fail.push(`${where}: hover on ${last} showed ${name}`);
    await page.mouse.move(0, 0);
    await page.focus(`.hit[data-id="${ids[0]}"]`);
    const focused = await page.evaluate(() => { const el = document.querySelector(document.body.dataset.mode === "full" ? "#panel-card .n" : "#tip.on .n"); return el && el.textContent; });
    if (!focused) fail.push(`${where}: keyboard focus showed no card`);
    if (f.startsWith("public")) {
      const leak = await page.evaluate(() => document.body.innerText.match(/\d|https?:|@/));
      if (leak) fail.push(`${where}: public card shows "${leak[0]}"`);
    }
    await page.close();
  }
}
await browser.close();
if (fail.length) { console.error(fail.join("\n")); process.exit(1); }
console.log(`browser layout: OK (${pages.length} pages x ${widths.length} widths)`);

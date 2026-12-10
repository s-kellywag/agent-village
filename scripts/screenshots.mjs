// Take the README screenshots from a built demo: node scripts/screenshots.mjs <dist dir> <out dir>
// Headless Chromium through Playwright; reduced motion so every shot is the same frame.
import { chromium } from "playwright";
import { pathToFileURL } from "node:url";
import path from "node:path";

const dist = path.resolve(process.argv[2] || "dist");
const out = path.resolve(process.argv[3] || "docs/screenshots");
const page = (f) => pathToFileURL(path.join(dist, f)).href;

const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1166, height: 900 }, deviceScaleFactor: 2, reducedMotion: "reduce" });
const p = await ctx.newPage();
await p.goto(page("village.html"));
await p.waitForFunction(() => window.__ready === true);
await p.screenshot({ path: path.join(out, "village-full.png"), fullPage: true });
await p.locator(".grid").screenshot({ path: path.join(out, "village-scene.png") });
await p.hover('.hit[data-id="money"]');
await p.locator(".grid").screenshot({ path: path.join(out, "village-hover-overloaded.png") });

const c = await browser.newContext({ viewport: { width: 640, height: 360 }, deviceScaleFactor: 2, reducedMotion: "reduce" });
const cp = await c.newPage();
await cp.goto(page("public/village-card.html"));
await cp.waitForFunction(() => window.__ready === true);
await cp.hover('.hit[data-id="ops"]');
await cp.screenshot({ path: path.join(out, "public-card.png") });
await browser.close();
console.log("screenshots written to " + out);

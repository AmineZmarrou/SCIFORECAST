// Test de fumée de l'interface dans un vrai navigateur (Chrome installé, sans affichage).
// Usage : node e2e/smoke.mjs <chemin du .env> [dossier de sortie]   (UI_BASE=http://127.0.0.1:8078 par défaut)
// Le jeton est lu dans .env et n'est jamais affiché. Aucun traitement réel n'est lancé (session pilote figée).
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright";

const token = readFileSync(process.argv[2], "utf8").match(/^SCIFORECAST_API_TOKEN=(.+)$/m)[1].trim();
const out = process.argv[3] ?? "e2e-out";
mkdirSync(out, { recursive: true });
const SID = "20261207T192859Z-f44a6e";
const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const chrome = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({ executablePath: chrome });
const ctx = await browser.newContext({ acceptDownloads: true, viewport: { width: 1280, height: 900 } });
const page = await ctx.newPage();
const errors = [];
const urls = [];
let failed = 0;
page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
page.on("request", (r) => urls.push(r.url()));
const ok = (cond, msg) => { console.log(`${cond ? "OK   " : "ECHEC"} ${msg}`); if (!cond) failed++; };

// 1. sans jeton : refus explicite
await page.goto(`${base}/sessions/${SID}/papers`);
await page.click('button:has-text("Rapport PDF")');
await page.waitForSelector(".report-buttons .warn-text", { timeout: 15000 });
ok((await page.locator(".report-buttons .warn-text").innerText()).includes("jeton"), "PDF refusé sans jeton");

// 2. avec jeton : toutes les pages
await page.fill('input[type="password"]', token);
await page.click('button:has-text("Enregistrer")');
await page.waitForLoadState("networkidle");
const checks = [
  ["/", "table tbody tr", "sessions"],
  [`/sessions/${SID}/papers`, "table tbody tr", "articles"],
  [`/sessions/${SID}/papers/W2995523160`, ".claim", "affirmations de la fiche"],
  [`/sessions/${SID}/synthesis`, "article.card", "thèmes"],
  [`/sessions/${SID}/forecasts`, ".recharts-surface", "graphiques"],
  [`/sessions/${SID}/pipeline`, 'fieldset input[type="checkbox"]', "étapes"],
  ["/search", "form.form", "formulaire"],
];
for (const [path, sel, what] of checks) {
  await page.goto(base + path);
  try {
    await page.waitForSelector(sel, { timeout: 15000 });
    ok(true, `${path} : ${await page.locator(sel).count()} ${what}`);
  } catch {
    ok(false, `${path} : ${what} introuvables`);
  }
}

// 3. téléchargement du PDF
await page.goto(`${base}/sessions/${SID}/papers`);
const [dl] = await Promise.all([page.waitForEvent("download", { timeout: 30000 }),
                                page.click('button:has-text("Rapport PDF")')]);
const pdfPath = join(out, "rapport.pdf");
await dl.saveAs(pdfPath);
ok(readFileSync(pdfPath).subarray(0, 5).toString() === "%PDF-", `PDF téléchargé (${readFileSync(pdfPath).length} octets)`);

// 4. traitements : la session pilote est figée
await page.goto(`${base}/sessions/${SID}/pipeline`);
await page.click('button:has-text("Lancer")');
await page.waitForSelector('[role="alert"]', { timeout: 15000 });
ok((await page.locator('[role="alert"]').innerText()).includes("figée"), "traitement refusé sur la session pilote (409)");

// 5. sécurité : jeton absent des URL et du HTML
ok(!urls.some((u) => u.includes(token)), "jeton absent des URL");
ok(!(await page.content()).includes(token), "jeton absent du HTML");
ok(errors.length === 0, `erreurs JavaScript : ${errors.length ? errors.join(" | ") : "aucune"}`);
await page.screenshot({ path: join(out, "pipeline.png") });
await browser.close();
console.log(failed ? `${failed} échec(s)` : "Tout est passé.");
process.exit(failed ? 1 : 0);

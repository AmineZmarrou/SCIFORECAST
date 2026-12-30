// Test de fumée de l'interface dans un vrai navigateur (Chrome installé, sans affichage).
// Usage : node e2e/smoke.mjs <chemin du .env> [dossier de sortie]   (UI_BASE=http://127.0.0.1:8078 par défaut)
// Session testée : SMOKE_SESSION, sinon la session pilote si elle existe, sinon la plus récente. Les vérifications
// impossibles avec les données présentes (aucune session, pas de fiche, session non figée) sont SAUTÉES.
// Le jeton est lu dans .env et n'est jamais affiché. Aucun traitement réel n'est lancé.
import { mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright";

const token = readFileSync(process.argv[2], "utf8").match(/^SCIFORECAST_API_TOKEN=(.+)$/m)[1].trim();
const out = process.argv[3] ?? "e2e-out";
mkdirSync(out, { recursive: true });
const PILOT = "20261207T192859Z-f44a6e";  // session auditée, figée (refus 409 des traitements)
const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const apiGet = async (path) => {
  const r = await fetch(`${base}/api${path}`, { headers: { Authorization: `Bearer ${token}` } });
  return r.ok ? r.json() : null;
};
const sessions = (await apiGet("/research-sessions")) ?? [];
const SID = process.env.SMOKE_SESSION ?? (sessions.some((s) => s.id === PILOT) ? PILOT : sessions[0]?.id);
const withFiche = SID ? (await apiGet(`/sessions/${SID}/papers?has_fiche=true&limit=1`))?.items?.[0]?.openalex_id : null;
const firstPaper = SID ? (await apiGet(`/sessions/${SID}/papers?limit=1`))?.items?.[0]?.openalex_id : null;
const hasSynthesis = SID ? (await apiGet(`/sessions/${SID}/synthesis`)) !== null : false;
console.log(`Session testée : ${SID ?? "aucune (base vide)"}`);
const chrome = process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const browser = await chromium.launch({ executablePath: chrome });
const ctx = await browser.newContext({ acceptDownloads: true, viewport: { width: 1280, height: 900 } });
const page = await ctx.newPage();
const errors = [];
const urls = [];
let failed = 0;
page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
page.on("request", (r) => urls.push(r.url()));
let skipped = 0;
const ok = (cond, msg) => { console.log(`${cond ? "OK   " : "ECHEC"} ${msg}`); if (!cond) failed++; };
const skip = (msg) => { console.log(`SAUTÉ ${msg}`); skipped++; };

// Pour une session de recette complète avec historique suffisant et relecture activée.
const strict = process.env.SMOKE_STRICT === "1";
if (strict) {
  ok(Boolean(SID && firstPaper && withFiche && hasSynthesis), "session complète disponible");
  const path = "/sessions/" + SID;
  const corpus = (await apiGet(path + "/papers?limit=100"))?.items ?? [];
  const papers = (await apiGet(path + "/papers?has_fiche=true&limit=100"))?.items ?? [];
  const ids = new Set(corpus.map(p => p.openalex_id));
  ok(ids.size === corpus.length && papers.length >= 2, corpus.length + " articles distincts, " + papers.length + " fiches");
  const claims = new Set();
  for (const p of papers) {
    const f = (await apiGet("/papers/" + p.openalex_id + "/analysis?session_id=" + SID))?.fiche;
    const statements = Object.values(f?.content ?? {}).flat().filter(Boolean);
    ok(ids.has(p.openalex_id) && f?.paper_id === p.openalex_id && f?.critic_status === "done"
      && f.content_level === "abstract"
      && statements.length > 0 && statements.every(c => c.statement?.trim() && c.chunk_ids?.length
        && c.quotes?.length && c.quotes.every(q => q.trim())),
      p.openalex_id + " — " + statements.length + " affirmations avec citations et relecture");
    statements.forEach((_, i) => claims.add(p.openalex_id + "#" + String(i+1).padStart(2, "0")));
  }
  const syn = (await apiGet(path + "/synthesis"))?.synthesis;
  const themes = syn?.themes ?? [];
  const sentences = themes.flatMap(t => [...t.summary, ...t.shared_points, ...t.gaps, ...(t.contributions ?? [])]);
  const relations = [...(syn?.cross_relations ?? []), ...themes.flatMap(t => t.relations)];
  const refs = [...sentences.flatMap(s => s.claim_ids), ...relations.flatMap(r => [...r.side_a, ...r.side_b])];
  ok(themes.length > 0 && sentences.length > 0 && sentences.every(s => s.text?.trim() && s.claim_ids?.length)
    && refs.every(id => claims.has(id)) && new Set(refs.map(id => id.split("#")[0])).size >= 2,
    themes.length + " thèmes, " + sentences.length + " phrases, références issues de plusieurs articles");
  const d = await apiGet(path + "/forecasts");
  ok(d.series.every(p => p.share === null || (p.counts.ai > 0 &&
    Math.abs(p.counts.xai_in_ai / p.counts.ai - p.share) < 1e-10)), "parts conformes aux comptages");
  ok(d.forecast.every(p => p.error_count >= 8 || (p.low === null && p.high === null)),
    "aucun intervalle sans historique suffisant");
  const last = d?.series.filter(p => p.complete).at(-1);
  ok(d?.same_query && last && d.forecast.length > 0 && d.forecast.every((p, i) =>
    p.year > new Date().getFullYear() && p.year > last.year && (i === 0 || p.year === d.forecast[i-1].year + 1) && Number.isFinite(p.value) && p.value >= 0 && p.value <= 1
    && (p.low === null && p.high === null || p.low !== null && p.high !== null
      && p.low >= 0 && p.low <= p.value && p.value <= p.high && p.high <= 1)),
    "requête identique, années consécutives, parts et intervalles cohérents");
  ok(d?.evaluation?.length >= 2 && d.evaluation.every(r => r.n > 0 && Number.isFinite(r.mae)
    && r.mae >= 0 && r.in_interval <= r.with_interval && r.with_interval <= r.n), "évaluation historique non vide");
}

// 1. sans jeton : refus explicite
if (SID) {
  await page.goto(`${base}/sessions/${SID}/papers`);
  await page.click('button:has-text("Rapport PDF")');
  await page.waitForSelector(".report-buttons .warn-text", { timeout: 15000 });
  ok((await page.locator(".report-buttons .warn-text").innerText()).includes("jeton"), "PDF refusé sans jeton");
} else {
  await page.goto(base);
  skip("PDF refusé sans jeton (aucune session)");
}

// 2. avec jeton : toutes les pages
await page.fill('input[type="password"]', token);
await page.click('button:has-text("Enregistrer")');
await page.waitForLoadState("networkidle");
const checks = [
  sessions.length ? ["/", "table tbody tr", "sessions"] : ["/", "text=Aucune session", "message « Aucune session »"],
  ["/search", "form.form", "formulaire"],
];
if (SID) {
  checks.push([`/sessions/${SID}/papers`, "table tbody tr", "articles"],
              [`/sessions/${SID}/forecasts`, ".recharts-surface", "graphiques"],
              [`/sessions/${SID}/pipeline`, 'fieldset input[type="checkbox"]', "étapes"]);
  if (firstPaper) checks.push([`/sessions/${SID}/papers/${firstPaper}`, ".abstract", "résumé de l'article (avant traitement)"]);
  if (withFiche) checks.push([`/sessions/${SID}/papers/${withFiche}`, ".claim", "affirmations de la fiche"]);
  else skip("page d'une fiche (aucune fiche dans la session)");
  if (hasSynthesis) checks.push([`/sessions/${SID}/synthesis`, "article.card", "thèmes"]);
  else skip("page de la synthèse (pas de synthèse)");
} else {
  skip("pages d'une session (aucune session)");
}
for (const [path, sel, what] of checks) {
  await page.goto(base + path);
  try {
    await page.waitForSelector(sel, { timeout: 15000 });
    if (strict && path.endsWith("/synthesis"))
      ok(!(await page.content()).includes("Synthèse produite automatiquement et non auditée"), "ancien avertissement absent");
    if (strict && path.endsWith("/synthesis") && await page.getByText("synthesis-v6", {exact:true}).count()) {
      const proofs = page.getByText("Voir les extraits des résumés", {exact:true});
      if (await proofs.count()) {
        await proofs.first().click();
        ok(await page.locator("article details[open] blockquote").first().isVisible(), "citation du résumé accessible");
      } else {
        ok(await page.getByText("Extraits par article", {exact:true}).isVisible(), "restitution littérale signalée");
      }
    }
    if (strict && path.endsWith("/forecasts")) {
      ok(await page.getByText("Prévisions rejouées sur les années passées").isVisible(), "évaluation affichée");
      const { series } = await apiGet(path);
      const annual = page.locator("details").filter({hasText: "Vérifier les données annuelles"});
      await annual.locator("summary").click();
      ok(await annual.locator("tbody tr").count() === series.length, "toutes les années sont consultables");
      const branches = page.locator(".chart .recharts-reference-line-line");
      ok(await branches.count() >= 1, "liaison vers la projection visible");
      const partial = series.at(-1);
      if (!partial.complete && partial.comparison) {
        const panel = page.getByRole("region", {name:"Données provisoires"});
        ok(await panel.locator("tbody tr").count() === 3 && !(await page.locator(".chart").innerText()).includes("Observation provisoire"),
          "comparaison à dates égales à part du graphique annuel");
      }
      const years = await page.locator("table").filter({hasText: "Part prévue"})
        .locator("tbody tr td:first-child").allTextContents();
      ok(years.length > 0 && years.every(y => Number(y) > new Date().getFullYear()),
        "années futures du tableau : " + years.join(", "));
    }
    if (strict && path.includes("/papers/"))
      ok(await page.getByText("Relecture effectuée", { exact: true }).isVisible(), "statut de relecture affiché");
    ok(true, `${path} : ${await page.locator(sel).count()} ${what}`);
  } catch {
    ok(false, `${path} : ${what} introuvables`);
  }
}

// 3. téléchargement du PDF
if (SID) {
  await page.goto(`${base}/sessions/${SID}/papers`);
  const [dl] = await Promise.all([page.waitForEvent("download", { timeout: 30000 }),
                                  page.click('button:has-text("Rapport PDF")')]);
  const pdfPath = join(out, "rapport.pdf");
  await dl.saveAs(pdfPath);
  ok(readFileSync(pdfPath).subarray(0, 5).toString() === "%PDF-", `PDF téléchargé (${readFileSync(pdfPath).length} octets)`);
} else {
  skip("rapport PDF (aucune session)");
}

// 4. traitements : la session pilote est figée (seule session où « Lancer » ne lance rien)
if (SID === PILOT) {
  await page.goto(`${base}/sessions/${SID}/pipeline`);
  await page.click('button:has-text("Lancer")');
  await page.waitForSelector('[role="alert"]', { timeout: 15000 });
  ok((await page.locator('[role="alert"]').innerText()).includes("figée"), "traitement refusé sur la session pilote (409)");
} else {
  skip("refus 409 d'une session figée (session pilote absente)");
}

// 5. sécurité : jeton absent des URL et du HTML
ok(!urls.some((u) => u.includes(token)), "jeton absent des URL");
ok(!(await page.content()).includes(token), "jeton absent du HTML");
ok(errors.length === 0, `erreurs JavaScript : ${errors.length ? errors.join(" | ") : "aucune"}`);
await page.screenshot({ path: join(out, "dernier-ecran.png") });
await browser.close();
const note = skipped ? ` (${skipped} vérification(s) sautée(s) faute de données)` : "";
console.log(failed ? `${failed} échec(s)${note}` : `Tout est passé${note}.`);
process.exit(failed ? 1 : 0);

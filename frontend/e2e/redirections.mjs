// node frontend/e2e/redirections.mjs — API simulée, aucune collecte ni requête payante.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const sid = "20261230T000000Z-123456";
const study = base + "/sessions/" + sid;
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(6500);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  const items = [1, 2].map(rank => ({
    rank, title: "Article " + rank, openalex_id: "W" + rank, cited_by_count: 5, has_fiche: true,
  }));
  let job;
  let sequence = 0;
  const start = kind => job = {
    id: String(++sequence), session_id: sid, kind, status: "running",
    created_at: new Date().toISOString(), progress: [], errors: [],
  };
  await page.route("**/api/**", async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname.slice(4);
    const reply = json => route.fulfill({ json });
    if (path === "/auth/me") return reply({ email: "admin@example.org", role: "admin" });
    if (path === "/research-sessions") return reply(req.method() === "POST" ? start("collect") :
      [{ id: sid, query: "Test", retained: 2, started_at: "2026-12-30" }]);
    if (path === "/research-sessions/" + sid) return reply({
      session: { filters: { query: "Test" }, stats: { retained: 2 }, rules_version: 2 }, jobs: job ? [job] : [],
    });
    if (path.endsWith("/progress")) return reply({});
    if (path.endsWith("/papers")) return reply({ items, total: 2, session_total: 2, with_fiche: 2 });
    if (path.endsWith("/selection-check")) return reply(null);
    if (path.endsWith("/pipeline")) return reply(start("pipeline"));
    if (path.endsWith("/cancel")) job.status = "cancelled";
    if (path.startsWith("/jobs/")) return reply(job);
    if (path.endsWith("/synthesis")) return reply({ synthesis: { version: "Synthèse prête", themes: [], cross_relations: [] } });
    if (path.endsWith("/forecasts")) return reply({
      same_query: true, forecast: [], series: [], baseline_forecast: [], scores: [], notes: [],
    });
    return reply({});
  });

  const click = name => page.getByRole("button", { name, exact: true }).click();
  const visible = text => page.getByText(text, { exact: true }).first().waitFor();
  const launch = async (...omit) => {
    await page.goto(study + "/pipeline");
    for (const index of omit) await page.locator('fieldset input[type="checkbox"]').nth(index).uncheck();
    await click("Lancer");
    await visible("En cours");
  };

  await page.goto(base + "/search");
  await click("Lancer la recherche");
  await visible("running");
  job.status = "completed";
  await page.waitForURL(study + "/papers");
  await visible("Article 1");

  await launch(2);
  assert.equal(page.url(), study + "/papers");
  await page.reload();
  await visible("En cours");
  job.status = "completed";
  await visible("Article 1");
  await page.locator("thead input").check();
  await click("Générer la synthèse");
  await page.waitForURL(study + "/synthesis");
  await visible("En cours");
  assert.equal(await page.getByText("Synthèse prête").count(), 0);
  job.status = "completed";
  await visible("Synthèse prête");

  await launch(0, 1);
  assert.equal(page.url(), study + "/forecasts");
  job.status = "completed";
  await page.locator(".chart").waitFor();
  await launch();
  assert.equal(page.url(), study + "/papers");
  job.progress = ["2/3 fiches scientifiques : terminé", "3/3 tendances et mots-clés : en cours"];
  await visible("Article 1");
  job.status = "completed";
  await page.waitForURL(study + "/forecasts");
  await page.locator(".chart").waitFor();

  await launch();
  await click("Annuler");
  await visible("Annulé");
  await launch();
  job.status = "partial";
  job.errors = ["Tendances indisponibles"];
  await visible("Tendances indisponibles");
  assert.equal(await page.locator(".chart").count(), 0);
  await launch();
  await page.getByRole("link", { name: "Synthèse", exact: true }).click();
  await visible("Synthèse prête");
  job.status = "completed";
  await page.waitForTimeout(1800);
  assert.equal(page.url(), study + "/synthesis");
  assert.deepEqual(errors, []);
  console.log("OK — recherche, fiches, synthèse, tendances, étapes combinées, actualisation, annulation, erreur et navigation manuelle.");
} finally {
  await browser.close();
}

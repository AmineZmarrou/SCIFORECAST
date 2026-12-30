// node frontend/e2e/selection.mjs .env
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";

const token = readFileSync(process.argv[2], "utf8").match(/^SCIFORECAST_API_TOKEN=(.+)$/m)[1].trim();
const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const sessions = await (await fetch(base + "/api/research-sessions", {
  headers: { Authorization: "Bearer " + token },
})).json();
const sid = process.env.SMOKE_SESSION ?? sessions[0].id;
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
});
try {
  const page = await browser.newPage();
  await page.route(base + "/api/**", route => route.continue({
    headers: { ...route.request().headers(), Authorization: "Bearer " + token },
  }));
  // Simuler une page pleine sans modifier le corpus.
  await page.route(base + "/api/sessions/*/papers?*", async route => {
    const response = await route.fetch({ headers: { Authorization: "Bearer " + token } });
    const data = await response.json();
    const items = Array.from({length: 25}, (_, i) => ({
      ...data.items[0], rank: i + 1, openalex_id: "W" + (10000 + i), title: "Article " + (i + 1),
    }));
    await route.fulfill({ json: {...data, items, total: 25, session_total: 25} });
  });
  await page.route("**/selection-check?*", route => route.fulfill({json: null}));
  await page.goto(base + "/sessions/" + sid + "/papers");
  const header = page.locator('thead input[type="checkbox"]');
  const checked = page.locator('tbody input:checked');
  await header.click();
  assert.equal(await checked.count(), 20);
  assert.equal(await header.isEnabled(), true, "La case doit rester active à la limite");
  assert.equal(await header.evaluate(el => el.indeterminate), true);
  await header.click();
  assert.equal(await checked.count(), 0);
  await page.locator('tbody input[type="checkbox"]').first().click();
  assert.equal(await checked.count(), 1);
  await header.click();
  assert.equal(await checked.count(), 20);
  await page.getByRole("button", {name: "Tout désélectionner"}).click();
  await page.reload();
  await header.waitFor();
  assert.equal(await checked.count(), 0);
  console.log("OK : sélection de 20 sur 25, désélection par case et bouton, rechargement.");
} finally {
  await browser.close();
}

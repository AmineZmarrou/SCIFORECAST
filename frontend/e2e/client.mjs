// Vérification en lecture seule avec un compte client de test existant et au moins une étude.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const email = process.env.TEST_CLIENT_EMAIL;
const password = process.env.TEST_CLIENT_PASSWORD;
assert(email && password, "Définir TEST_CLIENT_EMAIL et TEST_CLIENT_PASSWORD");
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto(base);
  await page.fill('input[name="email"]', email);
  await page.fill('input[name="password"]', password);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.getByRole("heading", { name: "Fiches de lecture" }).waitFor();
  const study = page.url().split("/papers")[0];
  assert.deepEqual(await page.locator("nav a").allTextContents(), ["Fiches", "Synthèse", "Tendances et prévisions"]);
  assert.equal(await page.getByText("Rapport (JSON)").count(), 0);
  for (const [label, path] of [["Synthèse", "synthesis"], ["Tendances et prévisions", "forecasts"]]) {
    await page.getByRole("link", { name: label }).click();
    await page.waitForURL(study + "/" + path);
    await page.locator("main h1, main .box[role=status]").first().waitFor();
  }
  await page.setViewportSize({ width: 360, height: 800 });
  await page.waitForFunction(() => document.body.scrollWidth <= window.innerWidth, undefined, { timeout: 3000 });
  for (const path of [base + "/clients", study + "/pipeline"]) {
    await page.goto(path);
    await page.getByRole("heading", { name: "Fiches de lecture" }).waitFor();
  }
  await page.getByRole("button", { name: "Déconnexion" }).click();
  await page.getByRole("button", { name: "Se connecter" }).waitFor();
  await page.reload();
  await page.getByRole("button", { name: "Se connecter" }).waitFor();
  assert.deepEqual(errors, []);
  console.log("Parcours client vérifié.");
} finally {
  await browser.close();
}

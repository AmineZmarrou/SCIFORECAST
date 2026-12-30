// Gestion des comptes avec une API simulée, sans modification des comptes réels.
import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = process.env.UI_BASE ?? "http://127.0.0.1:8078";
const browser = await chromium.launch({
  executablePath: process.env.CHROME_PATH ?? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
});
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", err => errors.push(err.message));
  const clients = Array.from({ length: 12 }, (_, i) => ({
    id: String(i), email: "lecteur" + (i + 1) + "@example.org", active: i !== 1,
  }));
  const writes = [];
  await page.route("**/api/**", route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const reply = json => route.fulfill({ json });
    if (req.method() !== "GET") {
      writes.push(req.method() + " " + path);
      if (req.method() !== "PATCH") return route.abort();
      const client = clients.find(c => path === "/api/auth/clients/" + c.id);
      client.active = req.postDataJSON().active;
      return reply({ active: client.active });
    }
    if (path === "/api/auth/me") return reply({ email: "admin@example.org", role: "admin" });
    if (path === "/api/auth/clients") return reply(clients);
    return reply([]);
  });
  const click = name => page.getByRole("button", { name, exact: true }).click();
  const search = page.getByRole("searchbox");
  const visible = email => page.getByText(email, { exact: true }).waitFor();
  await page.goto(base + "/clients");
  await page.getByRole("heading", { name: "Gestion des clients" }).waitFor();
  await visible(clients[0].email);
  assert.equal(await page.getByText("Nouveau client").count(), 0);
  assert.equal(await page.locator("input[type=password]").count(), 0);
  await click("Suivant");
  await visible(clients[11].email);
  await search.fill("LECTEUR1@");
  await visible(clients[0].email);
  await click("Suspendre");
  await click("Annuler");
  assert.deepEqual(writes, []);
  await click("Suspendre");
  await click("Confirmer la suspension");
  await click("Réactiver");
  await page.getByRole("status").filter({ hasText: "réactivé" }).waitFor();
  assert.deepEqual(writes, ["PATCH /api/auth/clients/0", "PATCH /api/auth/clients/0"]);
  await search.clear();
  await page.getByRole("button", { name: /^Suspendus/ }).click();
  await visible(clients[1].email);
  assert.equal(await page.locator("tbody tr").count(), 1);
  await search.fill("absent");
  await page.getByText(/Aucun compte ne correspond/).waitFor();
  await search.clear();
  await page.getByRole("button", { name: /^Tous/ }).click();
  await page.setViewportSize({ width: 360, height: 780 });
  await page.getByRole("button", { name: "Suspendre", exact: true }).first().click();
  await page.getByText("Confirmer la suspension", { exact: true }).waitFor();
  assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
  console.log("Gestion des clients vérifiée sur ordinateur et mobile.");
} finally {
  await browser.close();
}

import assert from "node:assert/strict";
import { chromium } from "playwright";

const base = "https://tara.test";
const password = process.env.TARA_DEMO_PASSWORD;
const problems = [];
const browser = await chromium.launch();

async function openSession(viewport) {
  const context = await browser.newContext({ ignoreHTTPSErrors: true, viewport, locale: "ru-RU" });
  const page = await context.newPage();
  page.on("console", (m) => {
    if (m.type() === "error") problems.push(`${page.url()}: ${m.text()}`);
  });
  page.on("pageerror", (e) => problems.push(`${page.url()}: ${e.message}`));
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) =>
      console.error(`CSP violation: ${e.violatedDirective} ${e.blockedURI}`),
    );
  });
  return page;
}

async function login(page, username) {
  await page.goto(`${base}/login/`);
  await page.fill("input[name=username]", username);
  await page.fill("input[name=password]", password);
  await page.click("button[type=submit]");
  await page.waitForLoadState("networkidle");
}

async function shoot(page, name) {
  await page.screenshot({ path: `shots/${name}.png`, fullPage: true });
}

const manager = await openSession({ width: 1280, height: 900 });
await manager.goto(`${base}/login/`);
await shoot(manager, "01-login");
await login(manager, "manager");
assert.equal(new URL(manager.url()).pathname, "/dashboard/");

const managerPages = [
  ["02-dashboard", "/dashboard/"],
  ["03-customers", "/customers/"],
  ["04-kegs", "/kegs/"],
  ["05-losses", "/losses/"],
  ["06-route", "/route/"],
  ["07-labels", "/kegs/labels/"],
];
for (const [name, path] of managerPages) {
  const response = await manager.goto(base + path);
  assert.equal(response.status(), 200, path);
  await shoot(manager, name);
}

await manager.goto(`${base}/kegs/?where=customer`);
const kegUrl = await manager.locator("table a[href^='/k/']").first().getAttribute("href");
await manager.goto(base + kegUrl);
await shoot(manager, "08-keg");
manager.once("dialog", (dialog) => dialog.accept());
await manager.click("text=Списать как потерянную");
await manager.waitForLoadState("networkidle");
await assert.doesNotReject(manager.locator(".flash__item--success").waitFor());
assert.match(await manager.locator(".keg__where").textContent(), /Списана/);

const driver = await openSession({ width: 390, height: 844 });
await login(driver, "driver");
assert.equal(new URL(driver.url()).pathname, "/driver/");
await shoot(driver, "20-driver");

await driver.click(".stop a >> nth=0");
await driver.waitForLoadState("networkidle");
const held = (await driver.locator(".chip a").allTextContents()).map((n) => n.replace("№", ""));
await driver.fill("textarea[name=returned]", held.slice(0, 2).join(" "));
await shoot(driver, "21-visit");
await driver.click("text=Сохранить визит");
await driver.waitForLoadState("networkidle");
assert.match(await driver.locator(".flash__item--success").textContent(), /забрали 2/);
await shoot(driver, "22-after-visit");

const forbidden = await driver.goto(`${base}/dashboard/`);
assert.equal(forbidden.status(), 403);
problems.splice(0, problems.length, ...problems.filter((p) => !p.includes("status of 403")));

await browser.close();
assert.deepEqual(problems, [], "console errors or CSP violations");
console.log("e2e: ok");

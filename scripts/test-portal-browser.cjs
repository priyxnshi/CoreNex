const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright-core");
const axe = require.resolve("axe-core/axe.min.js");

const base = process.env.CORENEX_PORTAL_BASE || "http://127.0.0.1:18052";
const browserPath = process.env.CORENEX_BROWSER_PATH;
const password = process.env.CORENEX_PORTAL_TEST_PASSWORD;
const screenshots = process.env.CORENEX_PORTAL_SCREENSHOTS;
const out = process.env.CORENEX_PORTAL_RESULT;
const widths = [320, 375, 768, 1024, 1440];
const pages = [
  "/",
  "/about",
  "/insights",
  "/skill-demand",
  "/forecasts",
  "/skill-gaps",
  "/institutions",
  "/students",
  "/research",
  "/methodology",
  "/accessibility",
  "/sitemap",
  "/contact",
  "/help",
  "/privacy",
  "/terms",
  "/sign-in",
];
const roles = ["student", "institution", "policymaker", "administrator"];

async function main() {
  assert(
    browserPath && password,
    "Set the browser executable and the disposable account password.",
  );
  const browser = await chromium.launch({
    executablePath: browserPath,
    headless: true,
    args: ["--no-first-run", "--disable-extensions"],
  });
  const failures = [],
    viewportChecks = [],
    accessibility = [],
    consoleErrors = [],
    journeys = [];
  if (screenshots) fs.mkdirSync(screenshots, { recursive: true });

  async function use(page, route, width) {
    await page.setViewportSize({ width, height: width <= 768 ? 900 : 1050 });
    const response = await page.goto(base + route, {
      waitUntil: "networkidle",
    });
    assert.equal(response.status(), 200, route);
    const result = await page.evaluate(() => ({
      widths: [
        document.documentElement.clientWidth,
        document.documentElement.scrollWidth,
      ],
      h1: document.querySelectorAll("h1").length,
      scope: document.querySelector("main")?.id,
    }));
    viewportChecks.push({ route, width, ...result });
    if (
      result.widths[1] > result.widths[0] + 1 ||
      result.h1 !== 1 ||
      result.scope !== "main-content"
    )
      failures.push(result);
  }

  async function scan(page, name) {
    const script = `${base}/__portal_qa/axe.js`;
    const serve = (route) =>
      route.fulfill({ path: axe, contentType: "text/javascript" });
    await page.route(script, serve);
    try {
      await page.addScriptTag({ url: script });
    } finally {
      await page.unroute(script, serve);
    }
    const issues = await page.evaluate(async () =>
      (
        await axe.run({
          runOnly: {
            type: "tag",
            values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
          },
        })
      ).violations.map((item) => ({
        id: item.id,
        impact: item.impact,
        targets: item.nodes.map((row) => row.target),
      })),
    );
    accessibility.push({ name, issues });
  }

  async function shot(page, name, fullPage = true) {
    if (screenshots)
      await page.screenshot({
        path: path.join(screenshots, name + ".png"),
        fullPage,
        animations: "disabled",
      });
  }

  function errors(page) {
    page.setDefaultTimeout(12500);
    page.on("pageerror", (error) => consoleErrors.push(error.message));
  }

  async function login(page, role) {
    await use(page, "/sign-in", 1440);
    await page.getByLabel("Username").fill(`portal_${role}`);
    await page.getByLabel("Password").fill(password);
    await Promise.all([
      page.waitForURL(`**/workspace/${role}`),
      page.getByRole("button", { name: "Sign in", exact: false }).click(),
    ]);
    await page.waitForLoadState("networkidle");
  }

  try {
    const publicContext = await browser.newContext({ acceptDownloads: true });
    const page = await publicContext.newPage();
    errors(page);
    for (const width of widths) {
      for (const route of width === 1440
        ? pages
        : ["/", "/skill-demand", "/insights", "/sign-in"]) {
        await use(page, route, width);
      }
    }
    await use(page, "/", 1440);
    await scan(page, "Home desktop");
    await shot(page, "home-desktop");
    await page.keyboard.press("Tab");
    assert.equal(
      await page.evaluate(() => document.activeElement.textContent.trim()),
      "Skip to main content",
    );
    await page.keyboard.press("Enter");
    assert.equal(
      await page.evaluate(() => document.activeElement.id),
      "main-content",
    );
    await use(page, "/", 375);
    await shot(page, "home-mobile");
    await page.getByRole("button", { name: "Menu" }).click();
    assert.equal(
      await page
        .getByRole("button", { name: "Menu" })
        .getAttribute("aria-expanded"),
      "true",
    );
    await page
      .getByRole("navigation", { name: "Primary navigation" })
      .getByText("Skill Demand", { exact: true })
      .focus();
    await page.keyboard.press("Escape");
    assert.equal(
      await page
        .getByRole("button", { name: "Menu" })
        .getAttribute("aria-expanded"),
      "false",
    );
    await page.getByRole("link", { name: "हिन्दी" }).click();
    assert.equal(await page.locator("html").getAttribute("lang"), "hi");
    assert.match(await page.locator("h1").innerText(), /भारत/);
    await page.getByRole("button", { name: "उच्च कंट्रास्ट" }).click();
    await scan(page, "Hindi high-contrast home");
    assert.equal(
      await page.locator("html").getAttribute("data-contrast"),
      "high",
    );
    await page.getByRole("button", { name: "उच्च कंट्रास्ट" }).click();
    await page.getByRole("link", { name: "English", exact: true }).click();
    await use(page, "/", 320);
    for (let i = 0; i < 5; i++)
      await page.getByRole("button", { name: "Increase text size" }).click();
    assert.equal(await page.locator("html").getAttribute("data-scale"), "5");
    const resized = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    if (resized > 1)
      failures.push({
        route: "/",
        width: 320,
        textScale: "200%",
        horizontalOverflow: resized,
        elements: await page.evaluate(() =>
          [...document.querySelectorAll("body *")]
            .filter((el) => el.getBoundingClientRect().right > innerWidth + 1)
            .slice(0, 12)
            .map((el) => [
              el.tagName,
              el.className,
              Math.round(el.getBoundingClientRect().right),
            ]),
        ),
      });
    await page.getByRole("button", { name: "Reset text size" }).click();
    await use(page, "/skill-demand", 1440);
    await scan(page, "Skill demand explorer");
    await shot(page, "skill-demand-desktop");
    await page.getByRole("link", { name: "Next →" }).click();
    assert.match(await page.locator(".pagination").innerText(), /Page 2 of/);
    await page.getByLabel("Skill", { exact: true }).fill("Python");
    await page.getByRole("button", { name: "Apply filters" }).click();
    assert.match(await page.locator("#results").innerText(), /1 results/);
    const csv = page.waitForEvent("download");
    await page.getByRole("link", { name: "Download CSV" }).click();
    assert.match((await csv).suggestedFilename(), /corenex-skills-.*\.csv/);
    await page.getByRole("link", { name: "Clear filters" }).click();
    assert.match(await page.locator("#results").innerText(), /76 results/);
    await use(page, "/research", 1440);
    await page.getByLabel("Search reports").fill("forecast");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    assert.equal(await page.locator("main .linked-list li").count(), 1);
    for (const [route, name] of [
      ["/about", "about"],
      ["/insights", "labour-market-insights"],
      ["/forecasts", "forecasts"],
      ["/skill-gaps", "skill-gap-analysis"],
      ["/institutions", "institutions"],
      ["/students", "student-resources"],
      ["/research", "research-and-reports"],
      ["/methodology", "methodology"],
    ]) {
      await use(page, route, 1440);
      await shot(page, name);
    }
    await publicContext.close();

    for (const role of roles) {
      const context = await browser.newContext({ acceptDownloads: true });
      const workspace = await context.newPage();
      errors(workspace);
      await login(workspace, role);
      for (const width of widths)
        await use(workspace, "/workspace/" + role, width);
      await scan(workspace, role + " workspace");
      if (role === "student") {
        const occupation = workspace.getByLabel("Target occupation");
        const developer = occupation
          .locator("option")
          .filter({ hasText: /software developer/i });
        await developer.waitFor({ state: "attached", timeout: 10000 });
        await occupation.selectOption(await developer.getAttribute("value"));
        await workspace
          .getByRole("button", { name: "View occupation skills" })
          .click();
        await workspace
          .getByRole("searchbox", { name: "Filter linked occupation skills" })
          .fill("C++");
        const add = workspace.getByRole("button", {
          name: "Add C++ to profile",
          exact: true,
        });
        await add.click();
        await workspace.getByRole("button", { name: "Save profile" }).click();
        await workspace.getByText("Profile saved.", { exact: true }).waitFor();
        await workspace
          .getByRole("row")
          .filter({
            has: workspace.getByRole("rowheader", { name: "C++", exact: true }),
          })
          .getByText("Saved", { exact: true })
          .waitFor();
        await workspace.locator("#market-output").selectOption("students");
        await workspace
          .getByRole("button", { name: "Analyse evidence" })
          .click();
        await workspace.locator("#market-results .empty").waitFor();
        journeys.push(
          "Student selected the software-developer occupation, saved a skill, and requested learning recommendations.",
        );
      } else if (role === "institution") {
        await workspace
          .getByRole("button", { name: "Load curriculum" })
          .click();
        await workspace
          .locator("#curriculum-results")
          .getByRole("rowheader", { name: "C++", exact: true })
          .waitFor();
        const report = workspace.waitForEvent("download");
        await workspace
          .locator("#curriculum-results")
          .getByRole("button", { name: "Download JSON" })
          .click();
        assert.equal(
          (await report).suggestedFilename(),
          "curriculum-evidence.json",
        );
        await workspace.locator("#market-output").selectOption("institutions");
        await workspace
          .getByRole("button", { name: "Analyse evidence" })
          .click();
        await workspace.locator("#market-results .empty").waitFor();
        await workspace
          .getByLabel("Open a syllabus text file (.txt)")
          .setInputFiles({
            name: "approved-qa-syllabus.txt",
            mimeType: "text/plain",
            buffer: Buffer.from(
              "Course outline: Students learn C++ through programming assignments and data structures.\n",
            ),
          });
        await workspace
          .getByText("Loaded locally. Review the text", { exact: false })
          .waitFor();
        const extracted = workspace.waitForResponse(
          (response) =>
            response.url().includes("/portal-api/action/extract") &&
            response.request().method() === "POST",
          { timeout: 65000 },
        );
        await workspace
          .getByRole("button", { name: "Extract and map skills" })
          .click();
        assert.equal((await extracted).status(), 200);
        await workspace.locator("#extraction-results table").waitFor();
        journeys.push(
          "Institution opened the scoped IISc curriculum, exported evidence, extracted syllabus skills, and requested curriculum gaps.",
        );
      } else if (role === "policymaker") {
        await workspace.locator("#region-results table").waitFor();
        await workspace.getByLabel("State or region").selectOption("IN-KA");
        const occupation = workspace.locator("#market-occupation");
        const developer = occupation
          .locator("option")
          .filter({ hasText: /software developer/i });
        await developer.waitFor({ state: "attached", timeout: 10000 });
        await occupation.selectOption(await developer.getAttribute("value"));
        await workspace.locator("#market-skill").selectOption({ label: "C++" });
        await workspace
          .getByRole("button", { name: "Analyse evidence" })
          .click();
        await workspace
          .getByText("Forecast unavailable", { exact: true })
          .waitFor();
        await workspace.locator("#market-output").selectOption("shortages");
        await workspace
          .getByRole("button", { name: "Analyse evidence" })
          .click();
        await workspace.locator("#market-results .empty").waitFor();
        journeys.push(
          "Policymaker inspected regional inventory and requested Karnataka forecasts and shortages.",
        );
      } else {
        await workspace
          .getByText("Latest validated warehouse release", { exact: true })
          .waitFor();
        await workspace.getByRole("button", { name: "Create account" }).click();
        await workspace.getByRole("dialog").waitFor();
        await workspace.keyboard.press("Escape");
        assert.equal(await workspace.getByRole("dialog").isVisible(), false);
        await workspace.getByRole("button", { name: "Create account" }).click();
        const qaUser = `qa_portal_${Date.now()}`;
        await workspace.getByLabel("Username", { exact: true }).fill(qaUser);
        await workspace.getByLabel("Initial password").fill(password);
        await workspace.getByRole("button", { name: "Save account" }).click();
        await workspace
          .getByRole("rowheader", { name: qaUser, exact: true })
          .waitFor();
        workspace.once("dialog", (dialog) => dialog.accept());
        await workspace
          .getByRole("button", { name: `Disable ${qaUser}` })
          .click();
        await workspace
          .getByRole("row")
          .filter({ hasText: qaUser })
          .getByText("Disabled", { exact: true })
          .waitFor();
        journeys.push(
          "Administrator inspected operations and model metrics, then created and disabled a disposable account with an audit record.",
        );
      }
      await shot(workspace, `${role}-workspace`);
      if (role === "student") {
        await workspace
          .getByRole("button", { name: "Run demonstration" })
          .click();
        await workspace.locator("#demo-results canvas").waitFor();
        await scan(workspace, "Student workspace with synthetic chart");
        await shot(workspace, "demonstration-chart", true);
      }
      await context.close();
    }
  } catch (error) {
    failures.push({ journeyError: String(error) });
    throw error;
  } finally {
    await browser.close();
    if (out)
      fs.writeFileSync(
        out,
        JSON.stringify(
          { viewportChecks, accessibility, consoleErrors, journeys, failures },
          null,
          2,
        ),
      );
  }
  console.log(
    JSON.stringify(
      {
        viewportChecks: viewportChecks.length,
        accessibility,
        consoleErrors,
        journeys,
        failures,
      },
      null,
      2,
    ),
  );
  assert(
    !failures.length &&
      !consoleErrors.length &&
      accessibility.every((row) => !row.issues.length),
    "Browser quality checks reported failures.",
  );
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

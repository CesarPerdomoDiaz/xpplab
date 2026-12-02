import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { checkFirstModel } from "./check_first_model.mjs";

const [url, modules, artifacts] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const { source: axe } = require("axe-core");
await fs.mkdir(artifacts, { recursive: true });

async function setPalette(page, scheme) {
    await page.locator("body").evaluate(async (body, value) => {
        body.setAttribute("data-md-color-scheme", value);
        // Wait until the site's palette transitions finish before measuring contrast.
        await new Promise(resolve => requestAnimationFrame(resolve));
        const transitions = document.getAnimations().filter(animation => animation instanceof CSSTransition);
        await Promise.allSettled(transitions.map(animation => animation.finished));
    }, scheme);
}

for (const [name, engine, options, viewport] of [
    ["chrome", chromium, { channel: "chrome" }, { width: 1366, height: 900 }],
    ["firefox", firefox, {}, { width: 393, height: 850 }],
]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(12000);
        await checkFirstModel(page, url, artifacts, name);
        const failures = [];
        page.on("pageerror", error => failures.push(error.message));
        await page.goto(url);
        const panel = page.locator("#xpplab-browser");
        const status = panel.getByRole("status");
        await panel.getByRole("button", { name: "Run simulation" }).press("Enter");
        await status.filter({ hasText: "401 samples" }).waitFor({ timeout: 12000 });
        let downloaded = page.waitForEvent("download");
        await panel.getByRole("button", { name: "Export CSV" }).click();
        const csv = await fs.readFile(await (await downloaded).path(), "utf8");
        const [header, ...rows] = csv.trim().split("\n");
        assert.equal(header, "T,X,Y");
        assert.equal(rows.length, 401);
        let maxError = 0;
        for (const row of rows) {
            const [t, x, y] = row.split(",").map(Number);
            maxError = Math.max(maxError, Math.abs(x - Math.cos(t)), Math.abs(y + Math.sin(t)));
        }
        assert.ok(maxError < 1e-5, `harmonic solution error ${maxError}`);
        await panel.screenshot({ path: path.join(artifacts, `${name}-harmonic.png`) });

        await page.addScriptTag({ content: axe });
        const palette = await page.locator("body").getAttribute("data-md-color-scheme");
        for (const scheme of ["default", "slate"]) {
            await setPalette(page, scheme);
            const violations = await panel.evaluate(async section => {
                const report = await window.axe.run(section, {
                    runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                });
                return report.violations.map(rule => ({
                    rule: rule.id, targets: rule.nodes.map(node => node.target),
                }));
            });
            assert.deepEqual(violations, [], `${name} accessibility violations in ${scheme}`);
        }
        await setPalette(page, palette);

        await panel.getByRole("combobox", { name: "Model", exact: true }).selectOption("pendulum");
        await panel.getByLabel("damping", { exact: true }).fill("0.3");
        await panel.getByLabel("Method").selectOption("cvode");
        downloaded = page.waitForEvent("download");
        await panel.getByRole("button", { name: "Download model" }).click();
        const ode = await fs.readFile(await (await downloaded).path(), "utf8");
        assert.match(ode, /^par damping=0\.3$/m);
        assert.match(ode, /,meth=cvode,/);

        await panel.evaluate(section => {
            section.querySelector("form").requestSubmit();
            section.querySelector('button[name="cancel"]').click();
        });
        await status.filter({ hasText: "Simulation cancelled." }).waitFor();
        await panel.getByRole("button", { name: "Run simulation" }).click();
        await status.filter({ hasText: "401 samples · Nonlinear pendulum" }).waitFor({ timeout: 12000 });
        const bounds = await panel.boundingBox();
        assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= viewport.width + 1);
        await panel.screenshot({ path: path.join(artifacts, `${name}-pendulum.png`) });

        await panel.getByLabel("Time step").fill("0.0001");
        await panel.getByRole("button", { name: "Run simulation" }).click();
        await status.filter({ hasText: "Use at least one" }).waitFor();
        const localTraffic = [];
        page.context().on("request", request => {
            if (request.method() !== "GET" || request.url().includes("local-source-marker")) {
                localTraffic.push(request.url());
            }
        });
        await panel.getByRole("combobox", { name: "Model", exact: true }).selectOption("custom");
        await panel.getByLabel("End time").fill("2");
        await panel.getByLabel("Time step").fill("0.05");
        await panel.getByLabel("Method").selectOption("rungekutta");
        const local = Buffer.from("# local-source-marker\r\nx'=-rate*x\r\npar rate=.5\r\ninit x=2\r\naux dbl=2*x\r\n@ total=60,dt=.5\r\ndone\r\n");
        const upload = panel.getByLabel("Open a local ODE file");
        await upload.setInputFiles({ name: "example.ode", mimeType: "text/plain", buffer: local });
        await status.filter({ hasText: "The file is open locally" }).waitFor();
        const inspect = panel.getByRole("button", { name: "Inspect model" });
        await inspect.click();
        await status.filter({ hasText: "The model loaded successfully" }).waitFor();
        assert.match(await panel.locator("[data-model-values]").innerText(), /rate = 0\.5/i);
        assert.match(await panel.locator("[data-model-values]").innerText(), /X = 2/i);
        const run = panel.getByRole("button", { name: "Run simulation" });
        await run.click();
        await status.filter({ hasText: "41 samples · Local model" }).waitFor();
        assert.equal(await panel.locator("[data-orbit]").isVisible(), false);
        downloaded = page.waitForEvent("download");
        await panel.getByRole("button", { name: "Export CSV" }).click();
        const [localHeader, ...localRows] = (await fs.readFile(await (await downloaded).path(), "utf8")).trim().split("\n");
        assert.equal(localHeader, "T,X,DBL");
        assert.equal(localRows.length, 41);
        for (const row of localRows) {
            const [t, x, dbl] = row.split(",").map(Number);
            assert.ok(Math.abs(x - 2 * Math.exp(-0.5 * t)) < 2e-5);
            assert.equal(dbl, 2 * x);
        }
        downloaded = page.waitForEvent("download");
        await panel.getByRole("button", { name: "Download model" }).click();
        const exported = await fs.readFile(await (await downloaded).path(), "utf8");
        assert.match(exported, /total=2,dt=0\.05/);
        assert.doesNotMatch(exported, /total=60/);
        const text = panel.getByLabel("ODE source", { exact: true });
        await text.fill("#include https://example.invalid/local-source-marker\nx'=0\ndone\n");
        await inspect.click();
        await status.filter({ hasText: "Includes are unavailable" }).waitFor();
        await text.fill("table a support.tab\nx'=a(t)\ndone\n");
        await inspect.click();
        await status.filter({ hasText: "Supporting files" }).waitFor();
        await text.fill("x'=missing_symbol\ndone\n");
        await inspect.click();
        await status.filter({ hasText: /error|parse|line|expression|symbol|load/i }).waitFor();
        await upload.setInputFiles({ name: "oversized.ode", mimeType: "text/plain", buffer: Buffer.alloc(17000) });
        await status.filter({ hasText: "exceeds 16 KiB" }).waitFor();
        await text.fill(exported);
        await run.click();
        await status.filter({ hasText: "41 samples · Local model" }).waitFor();
        assert.deepEqual(localTraffic, []);
        assert.deepEqual(failures, []);
        console.log(`${name} passed CVODE, downloads, limits and both themes with harmonic error ${maxError}`);
    } finally {
        await browser.close();
    }
}

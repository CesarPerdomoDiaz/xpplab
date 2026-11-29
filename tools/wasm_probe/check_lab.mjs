import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [url, modules, artifacts] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
await fs.mkdir(artifacts, { recursive: true });

for (const [name, engine, options, viewport] of [
    ["chrome", chromium, { channel: "chrome" }, { width: 1366, height: 900 }],
    ["firefox", firefox, {}, { width: 393, height: 850 }],
]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(12000);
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
        assert.deepEqual(failures, []);
        console.log(`${name}: harmonic error ${maxError}, CVODE restart, both downloads and step limit passed`);
    } finally {
        await browser.close();
    }
}

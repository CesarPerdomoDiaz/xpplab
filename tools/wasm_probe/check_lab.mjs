import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { checkEquilibrium } from "./check_equilibrium.mjs";
import { checkNullclines } from "./check_nullclines.mjs";
import { checkPhaseField } from "./check_phase_field.mjs";
import { checkSimulationReplay } from "./check_simulation_replay.mjs";
import { checkAxisImport } from "./check_axis_import.mjs";
import { checkWilsonCowan } from "./check_wilson_cowan.mjs";
import { checkFirstModel } from "./check_first_model.mjs";
import { checkGeneLesson } from "./check_gene_lab.mjs";
import { checkStationary } from "./check_stationary.mjs";
import { checkMaps } from "./check_maps.mjs";
import { checkCobweb } from "./check_cobweb.mjs";

const [url, modules, artifacts, scope] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const { source: axe } = require("axe-core");
await fs.mkdir(artifacts, { recursive: true });

async function setPalette(page, scheme) {
    await page.locator("#xpplab-browser").evaluate(async (panel, value) => {
        document.body.setAttribute("data-md-color-scheme", value);
        // Include inherited backgrounds. Firefox can suspend transitions in a closed menu.
        await new Promise(resolve => requestAnimationFrame(resolve));
        const transitions = document.getAnimations().filter(animation => {
            const target = animation.effect?.target;
            return animation instanceof CSSTransition && target instanceof Element
                && (panel.contains(target) || target.contains(panel));
        });
        await Promise.allSettled(transitions.map(animation => animation.finished));
    }, scheme);
}

async function downloadText(page, button, mark = () => {}) {
    // Observe both outcomes immediately. An unhandled event timeout can
    // otherwise mask a failed click before its actionable target is known.
    const [download] = await Promise.all([
        page.waitForEvent("download").then(item => {
            mark("download", item.suggestedFilename());
            return item;
        }),
        button.click().then(() => mark("click")),
    ]);
    const file = await download.path();
    mark("saved");
    return fs.readFile(file, "utf8");
}

const selectedLabel = select => select.locator("option:checked").textContent();
const canvasImage = canvas => canvas.evaluate(element => element.toDataURL());

for (const [name, engine, options, viewport] of [
    ["chrome", chromium, { channel: "chrome" }, { width: 1366, height: 900 }],
    ["firefox", firefox, {}, { width: 393, height: 850 }],
]) {
    const browser = await engine.launch(options);
    try {
        const checks = [["field", checkPhaseField], ["nullclines", checkNullclines], ["equilibrium", checkEquilibrium]];
        for (const [kind, test] of checks) {
            if (scope && scope !== kind) continue;
            const analysis = await browser.newContext({ viewport, acceptDownloads: true });
            analysis.setDefaultTimeout(12000);
            try {
                await test(analysis, url, artifacts, name, downloadText, setPalette, axe);
            } finally { await analysis.close(); }
        }
        if (checks.some(([kind]) => kind === scope)) continue;
        // The paired cobweb lesson compares downloads in two tabs.
        // Give both tabs the same viewport and download settings.
        const context = await browser.newContext({ viewport, acceptDownloads: true });
        context.setDefaultTimeout(12000);
        const page = await context.newPage();
        await checkCobweb(page, url, artifacts, name, downloadText);
        if (scope === "cobweb") continue;
        await checkGeneLesson(page, url, downloadText);
        await checkFirstModel(page, url, artifacts, name);
        await checkSimulationReplay(page, url, name, downloadText);
        await checkAxisImport(browser, viewport, url, artifacts, name, downloadText);
        await checkWilsonCowan(page, url, artifacts, name, downloadText);
        for (const [prefix, samples] of [["", "samples"], ["../learn/es/laboratorio/", "muestras"]]) {
            await page.goto(new URL(prefix + "?lesson=hoop", url).href);
            const hoop = page.locator("#xpplab-browser");
            const done = hoop.getByRole("status").filter({ hasText: "4097 " + samples });
            await done.waitFor();
            for (const [start, angle] of [[.1, Math.PI/3], [-.1, -Math.PI/3], [0, 0]]) {
                if (start !== .1) {
                    await hoop.locator('[name="init_TH"]').fill(String(start));
                    await hoop.locator('button[type="submit"]').click();
                    await done.waitFor();
                }
                const text = await downloadText(page, hoop.locator('[name="csv"]'));
                const rows = text.trim().split(/\r?\n/);
                assert.equal(rows[0], "T,TH,V");
                assert.equal(rows.length, 4098);
                const [time, th, velocity] = rows.at(-1).split(",").map(Number);
                assert.ok(time === 64 && Math.abs(th - angle) < 2e-6 && Math.abs(velocity) < 2e-6);
            }
        }
        await page.goto(new URL("?lesson=budworm", url).href);
        const budworm = page.locator("#xpplab-browser");
        await budworm.getByRole("status").filter({ hasText: "2561 samples" }).waitFor();
        assert.equal(await selectedLabel(budworm.locator("[data-first]")), "UA");
        assert.equal(await selectedLabel(budworm.locator("[data-second]")), "UB");
        const series = await downloadText(page, budworm.locator('[name="csv"]'));
        const [labels, ...times] = series.trim().split("\n");
        assert.equal(labels, "T,UA,UB,UC");
        assert.equal(times.length, 2561);
        const [end, low, high] = times.at(-1).split(",").map(Number);
        assert.equal(end, 160);
        assert.ok(Math.abs(low - (4 - Math.sqrt(11))) < 5e-7);
        assert.ok(Math.abs(high - (4 + Math.sqrt(11))) < 5e-7);
        assert.ok(times.every(row => Number(row.split(",")[3]) === 2));
        await budworm.locator("[data-second]").selectOption({ label: "UC" });
        assert.match(await budworm.locator("[data-series]").textContent(), /UA.*UC/);
        await fs.writeFile(path.join(artifacts, name + "-budworm.csv"), series);
        await fs.writeFile(path.join(artifacts, name + "-budworm.ode"),
            await downloadText(page, budworm.locator('[name="ode"]')));
        await budworm.locator('[name="init_UA"]').fill("1.999");
        assert.ok(await budworm.locator('[name="csv"]').isDisabled());
        await budworm.getByRole("button", { name: "Run simulation" }).click();
        await budworm.getByRole("status").filter({ hasText: "2561 samples" }).waitFor();
        assert.equal(await selectedLabel(budworm.locator("[data-second]")), "UC");
        const failures = [];
        page.on("pageerror", error => failures.push(error.message));
        let workers = 0;
        page.on("worker", () => { ++workers; });
        await page.goto(url);
        const panel = page.locator("#xpplab-browser");
        const status = panel.getByRole("status");
        const run = panel.getByRole("button", { name: "Run simulation" });
        const model = panel.getByRole("combobox", { name: "Model", exact: true });
        const exportCsv = panel.getByRole("button", { name: "Export CSV" });
        const downloadModel = panel.getByRole("button", { name: "Download model" });
        const first = panel.getByRole("combobox", { name: "First time series", exact: true });
        const second = panel.getByRole("combobox", { name: "Second time series", exact: true });
        const horizontal = panel.getByRole("combobox", { name: "Horizontal axis", exact: true });
        const vertical = panel.getByRole("combobox", { name: "Vertical axis", exact: true });
        const plotControls = [first, second, horizontal, vertical];
        const selectedColumns = () => Promise.all(plotControls.map(selectedLabel));
        const timePlot = panel.locator("[data-time]");
        const orbit = panel.locator("[data-orbit]");
        await run.press("Enter");
        await status.filter({ hasText: "401 samples" }).waitFor({ timeout: 12000 });
        assert.deepEqual(await selectedColumns(), ["X", "Y", "X", "Y"]);
        const csv = await downloadText(page, exportCsv);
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

        await model.selectOption("lorenz");
        await run.click();
        await status.filter({ hasText: "401 samples" }).waitFor();
        const lorenzCsv = await downloadText(page, exportCsv);
        const [lorenzHeader, ...lorenzRows] = lorenzCsv.trim().split("\n");
        assert.equal(lorenzHeader, "T,X,Y,Z");
        assert.equal(lorenzRows.length, 401);
        // First RK4 step from the shipped classic at dt=0.05, as printed by native XPPAUT.
        const firstStep = lorenzRows[1].split(",").map(Number);
        for (const [col, expected] of [0.05, 1.2914491, 2.3939333, 0.96345562].entries()) {
            assert.ok(Math.abs(firstStep[col] - expected) < 1e-6, `Lorenz first step, column ${col}`);
        }
        const xValues = lorenzRows.map(row => Number(row.split(",")[1]));
        assert.ok(Math.min(...xValues) < -10 && Math.max(...xValues) > 10, "Lorenz run did not visit both lobes");
        const initialWorkers = workers;
        const initialTimePlot = await canvasImage(timePlot);
        const initialOrbit = await canvasImage(orbit);
        await first.selectOption({ label: "Z" });
        await second.selectOption({ label: "None" });
        await horizontal.selectOption({ label: "Z" });
        await vertical.selectOption({ label: "X" });
        assert.match(await panel.locator("[data-series]").textContent(), /\bZ\b/);
        assert.doesNotMatch(await panel.locator("[data-series]").textContent(), /\bY\b/);
        assert.match(await panel.locator("[data-phase]").textContent(), /\bZ\b.*\bX\b/);
        const singleSeriesPlot = await canvasImage(timePlot);
        assert.ok(singleSeriesPlot !== initialTimePlot, "Lorenz time series did not redraw");
        assert.ok(await canvasImage(orbit) !== initialOrbit, "Lorenz phase portrait did not redraw");
        await second.selectOption({ label: "Z" });
        assert.ok(await canvasImage(timePlot) === singleSeriesPlot, "duplicate selection drew a second curve");
        await second.selectOption({ label: "None" });
        assert.equal(await downloadText(page, exportCsv), lorenzCsv);
        assert.equal(workers, initialWorkers, "plot changes launched a new worker");
        for (const control of plotControls) {
            const bounds = await control.boundingBox();
            assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= viewport.width + 1);
        }
        await panel.getByLabel("r", { exact: true }).fill("27");
        await run.click();
        await status.filter({ hasText: "401 samples" }).waitFor();
        assert.deepEqual(await selectedColumns(), ["Z", "None", "Z", "X"]);
        assert.ok(await downloadText(page, exportCsv) !== lorenzCsv, "changing r did not change the trajectory");

        await panel.getByLabel("r", { exact: true }).fill("28");
        await panel.getByLabel("End time").fill("40");
        await panel.getByLabel("Time step").fill("0.01");
        await run.click();
        await status.filter({ hasText: "4001 samples" }).waitFor();
        await horizontal.selectOption({ label: "X" });
        await vertical.selectOption({ label: "Z" });
        await panel.locator("[data-plots]").screenshot({ path: path.join(artifacts, `${name}-lorenz.png`) });

        await model.selectOption("pendulum");
        await panel.getByLabel("End time").fill("20");
        await panel.getByLabel("Time step").fill("0.05");
        await panel.getByLabel("damping", { exact: true }).fill("0.3");
        await panel.getByLabel("Method").selectOption("cvode");
        const ode = await downloadText(page, downloadModel);
        assert.match(ode, /^par damping=0\.3$/m);
        assert.match(ode, /,meth=cvode,/);

        await panel.evaluate(section => {
            section.querySelector("form").requestSubmit();
            section.querySelector('button[name="cancel"]').click();
        });
        await status.filter({ hasText: "Simulation cancelled." }).waitFor();
        await run.click();
        await status.filter({ hasText: "401 samples · Nonlinear pendulum" }).waitFor({ timeout: 12000 });
        const bounds = await panel.boundingBox();
        assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= viewport.width + 1);
        await panel.screenshot({ path: path.join(artifacts, `${name}-pendulum.png`) });

        await panel.getByLabel("Time step").fill("0.0001");
        await run.click();
        await status.filter({ hasText: "Use at least one" }).waitFor();
        const localTraffic = [];
        page.context().on("request", request => {
            if (request.method() !== "GET" || request.url().includes("local-source-marker")) {
                localTraffic.push(request.url());
            }
        });
        await model.selectOption("custom");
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
        await run.click();
        await status.filter({ hasText: "41 samples · Local model" }).waitFor();
        assert.equal(await orbit.isVisible(), true);
        assert.deepEqual(await selectedColumns(), ["X", "None", "X", "DBL"]);
        await first.selectOption({ label: "DBL" });
        assert.match(await panel.locator("[data-series]").textContent(), /\bDBL\b/);
        const [localHeader, ...localRows] = (await downloadText(page, exportCsv)).trim().split("\n");
        assert.equal(localHeader, "T,X,DBL");
        assert.equal(localRows.length, 41);
        for (const row of localRows) {
            const [t, x, dbl] = row.split(",").map(Number);
            assert.ok(Math.abs(x - 2 * Math.exp(-0.5 * t)) < 2e-5);
            assert.equal(dbl, 2 * x);
        }
        const exported = await downloadText(page, downloadModel);
        assert.match(exported, /total=2,dt=0\.05/);
        assert.doesNotMatch(exported, /total=60/);
        const text = panel.getByLabel("ODE source", { exact: true });
        await panel.getByLabel("Method").selectOption("cvode");
        for (const [mode, label, relative, absolute] of [
            [0, "corrected", "0.0001", "1e-9"], [1, "historical", "1e-9", "0.0001"],
        ]) {
            await text.fill(`x'=-x\ninit x=1\n@ toler=1e-4,atoler=1e-9,cvodeold=${mode}\ndone\n`);
            await run.click();
            await status.filter({ hasText: `${label} CVODE tolerances (relative ${relative}, absolute ${absolute})` }).waitFor();
        }
        await panel.getByLabel("Method").selectOption("rungekutta");
        await text.fill("q'=-q\ninit q=1\ndone\n");
        await run.click();
        await status.filter({ hasText: "41 samples · Local model" }).waitFor();
        assert.equal(await orbit.isVisible(), false);
        for (const control of plotControls) assert.equal(await control.isVisible(), false);
        assert.match(await panel.locator("[data-series]").textContent(), /\bQ\b/);
        await text.fill("x'=100000\ndone\n");
        await run.click();
        await status.filter({ hasText: /Integration incomplete.*X out of bounds/i }).waitFor();
        assert.match(await status.textContent(), /requested t=2, last sample 0/);
        assert.ok(await exportCsv.isDisabled(), "the finite initial sample was offered as a completed run");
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
        await checkStationary(page, panel, setPalette, downloadText);
        await checkMaps(page, panel, artifacts, name, setPalette);
        assert.deepEqual(localTraffic, []);
        assert.deepEqual(failures, []);
        console.log(`${name} passed plot selection, downloads, CVODE, limits and both themes with harmonic error ${maxError}`);
    } finally {
        await browser.close();
    }
}

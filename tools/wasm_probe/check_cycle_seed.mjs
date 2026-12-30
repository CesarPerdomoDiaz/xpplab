// Start from the real XPPAUT time table, then inspect rejection and the
// uncorrected row separately from the collocation meshes stored by AUTO.
import assert from "node:assert/strict";
import { countDownloads, pairedDownloads } from "./downloads.mjs";
import fs from "node:fs/promises";
import path from "node:path";
import { inspectCycle } from "./check_floquet.mjs";

async function accessible(panel, axe) {
    await panel.page().addScriptTag({ content: axe });
    assert.deepEqual(await panel.evaluate(async el =>
        (await window.axe.run(el, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }))
            .violations.map(v => [v.id, v.nodes.map(n => n.target)])), []);
    assert.ok(await panel.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
}

function checkTrace(rows, seed) {
    assert.equal(rows.length, seed === 1 ? 257 : 513);
    assert.deepEqual(rows[0], { T: 0, X: seed === 2 ? 0 : Math.fround(2.00862), Y: 0 });
    for (const [i, p] of rows.entries()) {
        assert.equal(p.T, Math.fround(i * .01301425));
        assert.ok(Number.isFinite(p.X) && Number.isFinite(p.Y));
        if (seed === 2) assert.ok(p.X === 0 && p.Y === 0);
    }
    const last = rows.at(-1);
    if (seed === 1) assert.ok(last.X < -2);
    if (seed === 0) {
        assert.ok(Math.abs(last.X - rows[0].X) < 1e-6 && Math.abs(last.Y) < 2e-5);
        assert.equal(rows.filter((p, i) => i && p.X < 0 && rows[i - 1].X >= 0).length, 1);
    }
}

function checkBranch(rows, trial, ntst, settings, saved, near) {
    assert.equal(rows.length, 10);
    const [guess, ...cycles] = rows, end = cycles.at(-1);
    assert.equal(guess.stage, "guess");
    assert.equal(guess.mu, 1);
    assert.equal(guess.period, trial.at(-1).T);
    assert.equal(guess.stability, "unknown");
    assert.equal(guess.stable, 0);
    assert.equal(guess.floquet_flags, 2);
    assert.equal(guess.floquet_issues, "missing_spectrum");
    assert.deepEqual([guess.start_X, guess.start_Y], [trial[0].X, trial[0].Y]);
    assert.ok(cycles.every((p, i) => p.stage === "corrected" && p.period > rows[i].period && p.mu > rows[i].mu &&
        p.stability === "stable" && p.stable === 1 && p.floquet_flags === 0 &&
        Number.isFinite(p.start_X) && Number.isFinite(p.start_Y)));
    assert.equal(end.termination, "step_limit");
    assert.equal(end.label, 5);
    if (ntst === 64) {
        near(end.mu, 1.15785612378539, 1e-10);
        near(end.period, 6.78608825936116, 1e-10);
        near(end.floquet_radius, .00020983657391, 1e-11);
    }
    assert.ok(settings.apiVersion >= 37);
    assert.deepEqual(settings.initial, { X: 2.00862, Y: 0 });
    assert.deepEqual(settings.parameters, { mu: 1 });
    assert.equal(settings.equilibrium, null);
    assert.equal(settings.numerics.NTST, ntst);
    assert.equal(settings.numerics.NCOL, 4);
    assert.deepEqual(settings.terminations, [{ action: "p", reason: "step_limit", points: 10 }]);
    const { seed, run, start, end: stop } = settings.trial;
    assert.equal(run.status, "completed");
    assert.equal(run.method, "rungekutta");
    assert.equal(run.last_sample_time, trial.at(-1).T);
    assert.deepEqual(start, Object.values(trial[0]));
    assert.deepEqual(stop, Object.values(trial.at(-1)));
    assert.equal(seed.samples, 513);
    assert.equal(seed.period, guess.period);
    assert.equal(seed.moving, 2);
    assert.equal(seed.variable, "Y");
    assert.equal(seed.imported, false);
    const y = trial.map(p => p.Y);
    near(seed.closure, Math.abs(y[0] - y.at(-1)) / (Math.max(...y) - Math.min(...y)), 1e-15);
    assert.ok(seed.time_error > 0 && seed.time_error < 8 * 2 ** -23);
    assert.deepEqual(saved.trial, settings.trial);
    assert.deepEqual(saved.steps, [{ action: "integrate", options: settings.trial.options }, { action: "periodic", parameter: "mu" }]);
    assert.deepEqual(saved.selected.start, [end.start_X, end.start_Y]);
    assert.equal(saved.selected.guess, false);
    assert.equal(saved.view.variable, "period");
}

export async function checkCycleSeed({ browser, name, url, output, viewport, axe, parseCsv, near }) {
    const prefix = path.join(output, name + "-vanderpol-");
    for (const es of [false, true]) {
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(45000);
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        await page.goto(new URL(es ? "../../learn/es/mecanica/" : "../../learn/mechanics/", url).href);
        const title = es ? "Empezar van der Pol desde un ciclo" : "Start van der Pol from one cycle";
        await page.getByRole("link", { name: title, exact: true }).press("Enter");
        const panel = page.locator(".continuation-lab"), status = panel.getByRole("status");
        await panel.waitFor();
        const trial = panel.getByLabel(es ? "Trayectoria de prueba" : "Trial trajectory", { exact: true });
        const mesh = panel.getByLabel(es ? "Intervalos de malla (NTST)" : "Mesh intervals (NTST)");
        const go = panel.getByRole("button", { name: es ? "Empezar desde un ciclo" : "Start from one cycle" });
        const sample = panel.locator("#auto-sample"), detail = panel.locator("[data-detail]");
        assert.equal(await panel.locator("#auto-model").inputValue(), "vanderpol");
        assert.ok(await panel.locator("[data-numerics]").isHidden());
        assert.equal(await trial.inputValue(), "0");
        assert.equal(await mesh.inputValue(), "64");
        await trial.press("Tab");
        assert.ok(await mesh.evaluate(el => el === document.activeElement));
        await mesh.press("Tab");
        assert.ok(await go.evaluate(el => el === document.activeElement));
        const other = page.locator(".xl-language a[hreflang=" + (es ? "en" : "es") + "]");
        const otherUrl = es ? url : new URL("../../learn/es/bifurcaciones/", url).href;
        assert.equal(await other.evaluate(a => a.href), otherUrl + "?lesson=vanderpol");
        const checkCount = countDownloads(page);
        const download = pairedDownloads(page, panel, prefix, es, "Enter");
        const file = page.getByRole("link", { name: es ? "Descargar el oscilador" : "Download the oscillator", exact: true });
        const modelText = await download(file, "model.ode");
        const csv = panel.getByRole("button", { name: es ? "Descargar prueba en CSV" : "Download trial CSV" });
        const refused = async (seed, keep) => {
            await trial.selectOption(String(seed));
            await go.press("Enter");
            await status.filter({ hasText: es ? "AUTO no se inició." : "AUTO did not start." }).waitFor();
            assert.match(await status.textContent(), seed === 1 ? /10%/ : es ? /origen está en reposo/ : /origin is stationary/);
            const log = panel.locator("[data-engine-log]");
            await log.locator("summary").press("Enter");
            assert.match(await log.locator("pre").textContent(), seed === 1 ? /endpoints of X differ by 100%/ : /trajectory is stationary/);
            checkTrace(parseCsv(await download(csv, seed === 1 ? "half.csv" : "stationary.csv")), seed);
            assert.equal(await panel.locator("#auto-results").isVisible(), keep);
            assert.ok(await panel.locator("[data-trace]").isVisible());
            assert.equal((await panel.locator("[data-trace] path.branch").getAttribute("d")).split("L").length,
                seed === 1 ? 257 : 513);
            assert.ok(await panel.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
        };
        await refused(1, false);
        await trial.selectOption("0");
        for (const ntst of [16, 32, 64]) {
            await mesh.selectOption(String(ntst));
            await go.press("Enter");
            await status.filter({ hasText: es ? "10 muestras del diagrama" : "10 diagram samples" }).waitFor();
            assert.ok(await panel.locator("[data-engine-log]").isHidden());
            assert.equal(await panel.locator("#auto-variable").inputValue(), "period");
            assert.equal(await sample.inputValue(), "9");
            assert.match(await detail.textContent(), es ? /Ciclo corregido por AUTO/ : /AUTO-corrected cycle/);
            assert.match(await panel.locator("[data-trial-info]").textContent(), es ? /513 muestras/ : /513 samples/);
            assert.match(await panel.locator("[data-trial-check]").textContent(), /0\.00033479.*Y/);
            assert.ok(await panel.locator("[data-trace] path.branch").isVisible());
            const ticks = await panel.locator("[data-trace] text").allTextContents();
            assert.equal(ticks[0], "0");
            assert.equal(ticks.at(-2), "6.66");
            assert.ok(ticks.filter((_, i) => i % 2).includes("0"));
            assert.ok(await panel.locator("[data-diagram] path.unknown").isVisible());
            assert.ok((await panel.locator("[data-seed]").textContent()).includes("NTST = " + ntst));
            const trace = parseCsv(await download(csv, ntst + "-trial.csv"));
            checkTrace(trace, 0);
            const rows = parseCsv(await download("diagram", ntst + "-diagram.csv"));
            const settings = JSON.parse(await download("settings", ntst + "-settings.json"));
            const saved = JSON.parse(await download("analysis", ntst + "-analysis.json"));
            checkBranch(rows, trace, ntst, settings, saved, near);
            const orbit = parseCsv(await download("orbit", ntst + "-orbit.csv"));
            assert.equal(orbit.length, 4 * ntst + 1);
            near(orbit.at(-1).T, rows.at(-1).period, 4e-7);
            assert.ok(orbit.every((p, i) => (!i || p.T > orbit[i - 1].T) && Number.isFinite(p.X) && Number.isFinite(p.Y)));
            const workflow = await download("python", ntst + "-replay.py");
            assert.match(workflow, /seed = m\.auto\.cycle_seed\(\)/);
            assert.match(workflow, /cycle\.to_csv\("orbit.csv"\)/);
            const desktop = await panel.locator("[data-desktop]").textContent();
            assert.equal(desktop, ["set x=2.00862 y=0 mu=1",
                "set option t0=0 trans=0 total=6.663296 dt=0.01301425 nout=1",
                "auto set ds=0.02 dsmax=0.02 parmin=0.5 parmax=3 nmax=10 npr=3",
                "auto set ntst=" + ntst + " ncol=4 epsl=1e-9 epsu=1e-9 epss=1e-9 itnw=12 itmx=20",
                "auto cycle mu", "auto view 10", "export diagram.csv auto-evidence", "auto orbit 5"].join("\n"));
            if (!es) await fs.writeFile(prefix + ntst + "-desktop.txt", desktop + "\n");
            assert.equal(saved.source, modelText);
            if (ntst !== 64) continue;
            assert.equal(await download("model", "vanderpol.ode"), modelText);
            await inspectCycle(panel, rows.at(-1), es);
            await panel.locator('[name="analysisFile"]').press("Tab");
            assert.ok(await csv.evaluate(el => el === document.activeElement));
            await csv.press("Tab");
            assert.ok(await panel.locator("#auto-variable").evaluate(el => el === document.activeElement));
            await accessible(panel, axe);
            await panel.locator("[data-trial]").screenshot({
                path: prefix + (es ? "es" : "en") + ".png",
                style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
            });
            await sample.selectOption("0");
            await inspectCycle(panel, rows[0], es);
            assert.match(await detail.textContent(), es ? /Estimación inicial/ : /Initial guess/);
            assert.ok(await panel.locator("[data-orbit-panel]").isHidden());
            assert.doesNotMatch(await panel.locator("[data-python]").textContent(), /m\.auto\.orbit/);
            await panel.locator("[data-forward]").press("Enter");
            assert.equal(await sample.inputValue(), "1");
            await inspectCycle(panel, rows[1], es);
            await sample.selectOption("9");
            await refused(2, true);
            assert.match(await status.textContent(), es ? /último diagrama aceptado/ : /last accepted diagram/);
            assert.deepEqual(parseCsv(await download("diagram", "retained.csv")), rows);
            assert.deepEqual(JSON.parse(await download("analysis", "retained.json")), saved);
        }

        // Opening a stale or edited record never overwrites a previous experiment.
        const open = panel.locator('[name="analysisFile"]');
        const record = prefix + "16-analysis.json";
        const edited = JSON.parse(await fs.readFile(record, "utf8"));
        edited.trial.seed.closure = 0;
        await open.setInputFiles({ name: "altered.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(edited)) });
        await status.filter({ hasText: es ? "difieren del análisis guardado" : "Replay differs" }).waitFor();
        assert.equal(await mesh.inputValue(), "64");
        assert.equal(await trial.inputValue(), "2");
        assert.equal(await sample.inputValue(), "9");
        await panel.locator("#auto-model").selectOption("hopf");
        assert.ok(await panel.locator("[data-trial]").isHidden());
        assert.ok(await panel.locator("[data-cycle-controls]").isHidden());
        assert.ok(await panel.getByLabel(es ? "Equilibrio inicial" : "Starting equilibrium", { exact: true }).isVisible());
        await open.setInputFiles(record);
        await status.filter({ hasText: es ? "Análisis guardado reproducido." : "Saved analysis reproduced." }).waitFor();
        assert.equal(await mesh.inputValue(), "16");
        assert.equal(await trial.inputValue(), "0");
        assert.equal(await sample.inputValue(), "9");
        assert.equal(await download(csv, "reopened.csv"), await fs.readFile(prefix + "16-trial.csv", "utf8"));
        const edition = new URL(es ? "../../learn/es/" : "../../", url);
        const evidence = page.getByRole("link", {
            name: es ? "Comparar errores de malla" : "Compare the mesh errors", exact: true,
        });
        const section = "van-der-pol-from-a-measured-period";
        const report = new URL("design/browser/#" + section, edition);
        assert.equal(await evidence.evaluate(a => a.href), report.href);
        const response = await page.request.get(report.href);
        assert.ok(response.ok(), report.href);
        const html = await response.text();
        assert.ok(html.includes('id="' + section + '"'));
        assert.ok(html.includes('<html lang="' + (es ? "es" : "en") + '"'));
        const manual = page.getByRole("link", {
            name: es ? "Repetir con auto cycle" : "Repeat with auto cycle", exact: true,
        });
        await manual.press("Enter");
        await page.waitForURL(new URL("reference/auto-cycle/", edition).href);
        assert.equal(await page.locator("html").getAttribute("lang"), es ? "es" : "en");
        await page.locator("h1#auto-cycle").filter({ hasText: /^auto cycle/ }).waitFor();
        assert.match(await page.locator("article").textContent(), /auto cycle mu/);
        assert.deepEqual(errors, []);
        checkCount(25);
        await page.close();
    }
    console.log(name + " verified bilingual cycle starts, two refused trajectories, three meshes and replay.");
}

// The same teaching model links the population lesson, phase plane and AUTO.
// Independent shooting and native replay run from these actual browser files.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { inspectCrossing } from "./check_crossing.mjs";

export async function checkWilsonContinuation({ browser, name, url, output, viewport, axe, parseCsv, near }) {
    const prefix = path.join(output, name + "-wilson-");
    for (const es of [false, true]) {
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(45000);
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        const lesson = es ? "../../learn/es/neurociencia/" : "../../learn/neuroscience/";
        await page.goto(new URL(lesson, url).href);
        const open = es ? "Continuar equilibrios de Wilson y Cowan" : "Continue Wilson–Cowan equilibria";
        await page.getByRole("link", { name: open, exact: true }).click();
        const panel = page.locator(".continuation-lab");
        await panel.waitFor();
        assert.equal(await panel.locator("#auto-model").inputValue(), "wilson_cowan");
        assert.equal(await panel.locator("#auto-par").inputValue(), "drive");
        const other = page.locator(".xl-language a[hreflang=" + (es ? "en" : "es") + "]");
        const otherUrl = es ? url : new URL("../../learn/es/bifurcaciones/", url).href;
        assert.equal(await other.evaluate(a => a.href), otherUrl + "?lesson=wilson_cowan");
        assert.match(await panel.locator("#lesson-guide").textContent(), es ? /periodo lineal/ : /linear period/);
        const status = panel.getByRole("status");
        const run = async action => {
            await panel.locator(action).press("Enter");
            await status.filter({ hasText: es ? /muestras del diagrama/ : /diagram samples/ }).waitFor();
        };
        const download = async (kind, file) => {
            const [item] = await Promise.all([page.waitForEvent("download"),
                panel.locator('[data-download="' + kind + '"]').click()]);
            const raw = await fs.readFile(await item.path(), "utf8");
            if (es) assert.equal(raw, await fs.readFile(prefix + file, "utf8"), file);
            else await fs.writeFile(prefix + file, raw);
            return raw;
        };

        await run('button[type="submit"]');
        const steady = parseCsv(await download("diagram", "steady.csv"));
        const hopf = steady.filter(p => p.type === "HB");
        assert.equal(hopf.length, 1);
        assert.equal(steady[0].stability, "unknown");
        assert.match(await panel.locator("[data-seed]").textContent(), es ? /aproximado de Newton/ : /Approximate Newton/);
        assert.equal(steady.at(-1).termination, "parameter_max");
        assert.ok(steady.some(p => p.drive < 0 && p.stability === "stable"));
        assert.ok(steady.some(p => p.drive > 0 && p.stability === "unstable"));
        const hb = hopf[0];
        near(hb.drive, 0, 2e-9);
        near(hb.min_U, .25, 1e-9);
        near(hb.min_V, .25, 1e-9);
        near(hb.period, 8 * Math.PI / Math.sqrt(11), 1e-8);
        assert.equal(hb.stability, "marginal");
        const settings = JSON.parse(await download("settings", "steady-settings.json"));
        assert.ok(settings.apiVersion >= 37 && settings.crossing.estimate);
        await inspectCrossing(panel, steady, settings.crossing, es, near);
        assert.deepEqual(parseCsv(await download("diagram", "inspected.csv")), steady);
        await panel.locator("#auto-special").selectOption(String(steady.indexOf(hb)));
        assert.match(await panel.locator("[data-detail]").textContent(), es ? /periodo lineal/ : /linear period/);

        await run("[data-restart]");
        const diagram = parseCsv(await download("diagram", "diagram.csv"));
        assert.deepEqual(diagram.slice(0, steady.length), steady);
        const cycles = diagram.slice(steady.length);
        assert.ok(cycles.length > 10 && cycles.every(p => p.branch < 0 && p.period > 0));
        assert.equal(cycles[0].stability, "unknown");
        const end = cycles.at(-1);
        assert.equal(end.termination, "parameter_max");
        assert.equal(end.stability, "stable");
        assert.ok(end.drive > .084 && end.drive < .096);
        assert.ok(end.period > 7 && end.period < hb.period);
        await panel.locator("#auto-variable").selectOption("period");
        await panel.locator("#auto-special").selectOption(String(diagram.length - 1));
        const mesh = parseCsv(await download("orbit", "orbit.csv"));
        assert.equal(mesh.length, 60 * 7 + 1);
        near(mesh.at(-1).T, end.period, 4e-7);
        assert.ok(mesh.every((p, i) => (!i || p.T > mesh[i - 1].T) && p.U > 0 && p.U < 1 && p.V > 0 && p.V < 1));

        const source = await download("model", "wilson_cowan.ode");
        const python = await download("python", "replay.py");
        assert.match(python, /m\.set\(drive=-0\.08\)/);
        assert.match(python, /m\.auto\.refine_hopf\(steady\.hopf_brackets\(\)\[0\]\)/);
        const desktop = await panel.locator("[data-desktop]").textContent();
        if (!es) await fs.writeFile(prefix + "desktop.txt", desktop + "\n");
        assert.equal(desktop, [
            "auto set nmax=100 dsmax=0.012 parmax=0.084 ntst=60 ncol=7 iad=0 npr=500 " +
                "epsl=1e-9 epsu=1e-9 epss=1e-9 itmx=20 itnw=12 ds=0.002",
            "set drive=-0.08", "auto steady drive", "auto crossing 16", "auto from " + hb.label + " periodic", "auto orbit " + end.label,
        ].join("\n"));
        const raw = await download("analysis", "analysis.json");
        const analysis = JSON.parse(raw);
        assert.equal(analysis.source, source);
        assert.deepEqual(analysis.crossing, settings.crossing);
        assert.equal(analysis.parameters.drive, -.08);
        assert.equal(analysis.selected.parameter, end.drive);
        assert.equal(analysis.selected.stable, 1);
        assert.equal(analysis.selected.nativeStability, "stable");
        assert.equal(analysis.selected.floquet.flags, 0);
        assert.equal(analysis.selected.floquet.gap, end.floquet_gap);
        assert.equal(analysis.steps[1].period, hb.period);
        assert.equal(analysis.view.variable, "period");
        for (const [k, n] of Object.entries({ NTST: 60, NCOL: 7, IAD: 0, PARMAX: .084, DS: .002, DSMAX: .012,
            EPSL: 1e-9, EPSU: 1e-9, EPSS: 1e-9, ITMX: 20, ITNW: 12, NPR: 500 }))
            assert.equal(analysis.numerics[k], n, k);
        await panel.locator("#auto-model").selectOption("hopf");
        await panel.locator('[name="analysisFile"]').setInputFiles(prefix + "analysis.json");
        await status.filter({ hasText: es ? "Análisis guardado reproducido." : "Saved analysis reproduced." }).waitFor();
        assert.equal(await panel.locator("#auto-model").inputValue(), "wilson_cowan");
        assert.equal(await panel.locator("#auto-variable").inputValue(), "period");
        assert.equal(await panel.locator("#auto-sample").inputValue(), String(diagram.length - 1));
        assert.ok(await panel.locator("[data-orbit-panel]").isVisible());
        await page.addScriptTag({ content: axe });
        assert.deepEqual(await panel.evaluate(async el =>
            (await window.axe.run(el, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }))
                .violations.map(v => [v.id, v.nodes.map(n => n.target)])), []);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
        await panel.locator("#auto-results").screenshot({
            path: prefix + (es ? "es" : "en") + ".png",
            style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
        });
        // A periodic-only view must allow a keyboard jump back to both
        // original equilibrium rows. No continuation or fabricated row.
        await panel.locator("[data-branch]").selectOption(String(end.branch));
        await inspectCrossing(panel, diagram, analysis.crossing, es, near);
        assert.deepEqual(parseCsv(await download("diagram", "reopened.csv")), diagram);
        await panel.locator("[data-crossing]").screenshot({
            path: prefix + (es ? "es" : "en") + "-crossing.png",
            style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
        });
        await panel.locator("[data-numerics] summary").press("Enter");
        await panel.locator('[name="limit"]').fill("8");
        await run('button[type="submit"]');
        const short = JSON.parse(await download("settings", "short.json"));
        assert.equal(short.terminations[0].points, 8);
        assert.equal(short.crossing, null);
        await inspectCrossing(panel, [], short.crossing, es, near);
        assert.deepEqual(errors, []);
        await page.close();
    }
    console.log(name + " verified the Wilson–Cowan crossing, the saved cycle and bilingual analysis replay.");
}

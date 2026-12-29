// Check the local equilibrium analysis against the original unsorted
// exp(lambda) spectra and the analytic pairs for these two lessons.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

function measuredPair(row, phase, rate, near) {
    const n = Object.keys(row).filter(k => k.startsWith("spectrum_real_")).length;
    const modes = Array.from({ length: n }, (_, j) => {
        const re = row["spectrum_real_" + (j + 1)], im = row["spectrum_imag_" + (j + 1)];
        return { phase: Math.atan2(im, re), rate: Math.log(Math.hypot(re, im)) };
    });
    for (const sign of [-1, 1]) {
        const mode = modes.find(z => Math.abs(z.phase - sign * phase) < 1e-10);
        assert.ok(mode);
        near(mode.rate, rate, 1e-10);
    }
}

export async function inspectCrossing(panel, rows, crossing, es, near) {
    const section = panel.locator("[data-crossing]");
    const heading = section.locator(":scope > summary");
    assert.equal(await heading.textContent(), es ? "Comprobar un cruce oscilatorio" : "Check an oscillatory crossing");
    if (await section.getAttribute("open") === null) await heading.press("Enter");
    if (!crossing) {
        assert.match(await section.locator("[data-window]").textContent(), es ? /rama corta/ : /short branch/);
        assert.ok(await section.locator("[data-crossing-found]").isHidden());
        assert.doesNotMatch(await panel.locator("[data-python]").textContent(), /refine_hopf/);
        assert.doesNotMatch(await panel.locator("[data-desktop]").textContent(), /auto crossing/);
        return;
    }
    const { bracket: b, estimate: h, reason } = crossing;
    const population = b.parameter === "drive";
    assert.deepEqual([b.first, b.last, b.pairs], population ? [13, 15, 1] : [6, 7, 1]);
    assert.deepEqual(b.values, [rows[b.first][b.parameter], rows[b.last][b.parameter]]);
    assert.ok(b.values[0] < 0 && b.values[1] > 0 && b.rates[0] < 0 && b.rates[1] > 0);
    const text = await section.locator("[data-window]").textContent();
    assert.ok(text.includes((b.first + 1) + "–" + (b.last + 1)));
    const label = await section.locator("[data-crossing-label]").textContent();
    if (population) {
        assert.equal(rows[14].type, "HB");
        assert.equal(b.native_value, rows[14].drive);
        assert.equal(b.label, rows[14].label);
        assert.equal(b.companion_gap, null);
        assert.ok(label.includes("HB #" + b.label));
        assert.ok(label.includes("stable = " + rows[14].stable));
        assert.match(label, /marginal/);
        near(Math.hypot(rows[14].spectrum_real_1, rows[14].spectrum_imag_1), 1, 2e-9);
    } else {
        assert.equal(b.parameter, "a");
        assert.ok(rows.every(p => p.type !== "HB"));
        assert.ok(!rows[b.first].label && !rows[b.last].label);
        assert.equal(b.native_value, null);
        assert.equal(b.label, null);
        assert.match(label, es ? /no marcó un HB/ : /no HB/);
        near(b.companion_gap, h ? .0075 : 0, 1e-10);
        assert.ok(text.includes(String(Number(b.companion_gap.toPrecision(9)))));
    }
    const sample = panel.locator("[data-sample]");
    await heading.press("Tab");
    assert.ok(await section.locator("[data-first-row]").evaluate(el => el === document.activeElement));
    for (const [k, i] of [b.first, b.last].entries()) {
        measuredPair(rows[i], b.phases[k], b.rates[k], near);
        if (!population) {
            near(b.rates[k], b.values[k], 1e-10);
            near(b.phases[k], 1, 1e-10);
            measuredPair(rows[i], Math.SQRT2 / 4, h ? .0075 : 0, near);
        }
        const button = section.getByRole("button", { name: (es ? "Examinar fila " : "Inspect row ") + (i + 1) });
        await button.press("Enter");
        assert.equal(await sample.inputValue(), String(i));
        assert.ok(await sample.evaluate(el => el === document.activeElement));
        assert.notEqual(await panel.locator("[data-variable]").inputValue(), "period");
        assert.ok(await panel.locator("[data-restart]").isHidden());
    }
    const result = await section.locator("[data-crossing-result]").textContent();
    const evidence = section.locator("[data-crossing-evidence]"), log = section.locator("[data-crossing-log]");
    assert.equal(await evidence.isVisible(), Boolean(h));
    assert.equal(await log.isVisible(), !h);
    if (!h) {
        assert.ok(!population);
        assert.match(reason, /another mode is too close to the imaginary axis/);
        assert.match(result, es ? /Cruce sin determinar.*eje imaginario/ : /Unresolved crossing.*imaginary axis/);
        await log.locator("summary").press("Enter");
        assert.equal(await log.locator("pre").textContent(), reason);
    } else {
        assert.equal(reason, null);
        assert.match(result, es ? /Estimación local.*frecuencia angular/ : /Local estimate.*angular frequency/);
        assert.ok(result.includes(String(Number(h.frequency.toPrecision(9)))));
        near(h.value, 0, population ? 1e-9 : 1e-10);
        near(h.frequency, population ? Math.sqrt(11) / 4 : 1, 1e-10);
        for (const key of ["slope", "coarse_slope", "local_slope"])
            near(h[key], population ? 39 / 44 : 1, population ? 1e-6 : 1e-9);
        assert.equal(h.unstable_others, population ? 0 : 2);
        if (population) assert.equal(h.companion_gap, null);
        else {
            near(h.companion_gap, .0075, 1e-12);
            assert.ok([rows[b.first], rows[b.last]].every(p => p.stable === 0 && p.native_stability === "unstable"));
        }
        assert.ok(h.rcond > 0 && h.residual <= 1e-10 && Math.abs(h.rate) < h.band);
        assert.ok(h.scales >= 2 && h.spacing > 0 && h.spacing <= 4 * h.scale && h.scale < (population ? 1e-5 : 1e-6));
        assert.deepEqual(Object.keys(h.state), population ? ["U", "V"] : ["X", "Y", "U", "V"]);
        for (const value of Object.values(h.state)) near(value, population ? .25 : 0, 1e-10);
        const summary = evidence.locator("summary");
        if (await evidence.getAttribute("open") === null) await summary.press("Enter");
        const cells = await evidence.locator("[data-crossing-field]").evaluateAll(nodes =>
            Object.fromEntries(nodes.map(el => [el.dataset.crossingField, el.textContent])));
        assert.equal(Object.keys(cells).length, 12);
        for (const [key, value] of Object.entries(cells)) assert.equal(value,
            h[key] === null ? (es ? "sin otros modos" : "no other modes") : String(Number(h[key].toPrecision(9))));
    }
    assert.ok(await panel.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
}

export async function checkSheared({ browser, name, url, output, viewport, axe, parseCsv, near }) {
    const prefix = path.join(output, name + "-sheared-");
    for (const es of [false, true]) {
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(45000);
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        const esURL = new URL("../../learn/es/bifurcaciones/", url).href;
        await page.goto(es ? esURL : url, { waitUntil: "domcontentloaded" });
        await page.getByRole("link", { name: es ? "Abre los dos osciladores" : "Open the two oscillators" }).press("Enter");
        const panel = page.locator(".continuation-lab"), status = panel.getByRole("status");
        await panel.waitFor();
        const other = page.locator(".xl-language a[hreflang=" + (es ? "en" : "es") + "]");
        assert.equal(await other.evaluate(a => a.href), (es ? url : esURL) + "?lesson=sheared");
        assert.equal(await panel.locator("#auto-model").inputValue(), "sheared");
        assert.ok(await panel.locator("[data-numerics]").isHidden());
        const open = panel.locator('[name="analysisFile"]');
        const seed = panel.locator("#auto-init");
        const download = async (key, file) => {
            const [item] = await Promise.all([page.waitForEvent("download"),
                panel.locator('[data-download="' + key + '"]').press("Enter")]);
            const raw = await fs.readFile(await item.path(), "utf8");
            if (es) assert.equal(raw, await fs.readFile(prefix + file, "utf8"), file);
            else await fs.writeFile(prefix + file, raw);
            return raw;
        };
        for (const [k, which] of ["isolated", "neutral"].entries()) {
            await seed.selectOption(String(k));
            await panel.getByRole("button", { name: es ? "Continuar equilibrios" : "Continue equilibria" }).press("Enter");
            await status.filter({ hasText: es ? "17 muestras del diagrama" : "17 diagram samples" }).waitFor();
            const file = which + "-";
            const text = await download("diagram", file + "diagram.csv");
            const rows = parseCsv(text);
            assert.equal(rows.length, 17);
            assert.equal(rows.at(-1).termination, "step_limit");
            for (const row of rows) for (const v of ["X", "Y", "U", "V"]) {
                near(row["min_" + v], 0, 1e-12);
                near(row["max_" + v], 0, 1e-12);
            }
            const settings = JSON.parse(await download("settings", file + "settings.json"));
            assert.ok(settings.apiVersion >= 37);
            assert.equal(settings.numerics.IADS, 0);
            assert.equal(settings.numerics.DS, .013);
            assert.equal(Boolean(settings.crossing.estimate), !k);
            await inspectCrossing(panel, rows, settings.crossing, es, near);
            assert.equal(await download("diagram", file + "inspected.csv"), text);
            assert.ok(await panel.locator("[data-orbit-panel]").isHidden());
            assert.equal(await panel.locator("[data-special] option").count(), 5);
            const saved = JSON.parse(await download("analysis", file + "analysis.json"));
            assert.deepEqual(saved.crossing, settings.crossing);
            assert.equal(saved.view.index, 7);
            assert.equal(saved.selected.label, 0);
            assert.equal(saved.parameters.sense, k ? 0 : -.03);
            if (!k) assert.equal(await download("model", "sheared.ode"), saved.source);
            const script = await download("python", file + "replay.py");
            assert.match(script, /m\.auto\.refine_hopf\(steady\.hopf_brackets\(\)\[0\]\)/);
            assert.equal(script.includes("except xs.EngineError"), Boolean(k));
            const desktop = await panel.locator("[data-desktop]").textContent();
            assert.ok(desktop.endsWith("set sense=" + saved.parameters.sense + "\nauto steady a\nauto crossing 8"));
            if (!es) await fs.writeFile(prefix + file + "desktop.txt", desktop + "\n");
            await panel.locator("[data-crossing]").screenshot({
                path: prefix + file + (es ? "es" : "en") + ".png",
                style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
            });
            if (!k) await page.addScriptTag({ content: axe });
            assert.deepEqual(await panel.evaluate(async el =>
                (await window.axe.run(el, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }))
                    .violations.map(v => [v.id, v.nodes.map(n => n.target)])), []);
        }
        // A forged label or a changed estimate must not become a restart.
        const file = prefix + "isolated-analysis.json";
        const edited = JSON.parse(await fs.readFile(file, "utf8"));
        edited.crossing.bracket.label = 2;
        await open.setInputFiles({ name: "altered.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(edited)) });
        await status.filter({ hasText: es ? "difieren del análisis guardado" : "Replay differs" }).waitFor();
        assert.equal(await seed.inputValue(), "1");
        await open.setInputFiles(file);
        await status.filter({ hasText: es ? "Análisis guardado reproducido." : "Saved analysis reproduced." }).waitFor();
        assert.equal(await seed.inputValue(), "0");
        assert.equal(await panel.locator("[data-sample]").inputValue(), "7");
        assert.ok(await panel.locator("[data-restart]").isHidden());
        assert.equal(await download("analysis", "reopened.json"), await fs.readFile(file, "utf8"));
        assert.deepEqual(errors, []);
        await page.close();
    }
    console.log(name + " verified the unlabelled oscillatory pair, the neutral companion refusal and bilingual replay.");
}

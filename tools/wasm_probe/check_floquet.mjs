// Check the browser export against its unsorted raw spectra. Do not use
// the production classifier here, even for the choice of phase multiplier.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const measures = ["phase_error", "band", "nearest", "gap", "radius", "outside"];

const independent = ["difference", "repeat", "closure", "determinant", "clearance",
    "band", "radius", "outside", "phase", "evaluations"];
function checkIntegration(p, n) {
    const values = independent.map(key => p["variation_" + key]);
    if (p.variation_evaluations === null) {
        assert.ok(values.every(value => value === null));
        if (p.branch < 0 && n > 2) assert.ok(p.floquet_flags & (1 | 2 | 128));
        return;
    }
    assert.ok(p.branch < 0);
    assert.ok(values.every(value => Number.isFinite(value) && value >= 0));
    assert.ok(Number.isInteger(p.variation_evaluations) && p.variation_evaluations > 0);
    assert.ok(Number.isInteger(p.variation_outside) && p.variation_outside < n);
    assert.ok(p.variation_determinant <= 1 && p.variation_band > 0);
    if (n > 2) {
        const disputed = p.variation_phase >= 1e-4 || p.variation_clearance <= p.variation_band ||
            p.variation_outside !== p.floquet_outside;
        assert.equal(Boolean(p.floquet_flags & 256), disputed);
        assert.equal(p.floquet_issues.includes("disputed_variation"), disputed);
    }
}

export function checkFloquetRows(rows) {
    const n = Object.keys(rows[0]).filter(key => key.startsWith("spectrum_real_")).length;
    const near = (x, y) => assert.ok(Number.isFinite(x) && Math.abs(x - y) <=
        1e-14 * Math.max(1, Math.abs(y)), "Floquet measurement " + x + " differs from " + y);
    for (const p of rows) {
        assert.equal(p.stable, Number(p.point < 0));
        const flags = p.floquet_flags;
        checkIntegration(p, n);
        if (p.branch > 0) {
            assert.equal(flags, null);
            assert.equal(p.floquet_issues, "");
            assert.ok(measures.every(key => p["floquet_" + key] === null));
            continue;
        }
        assert.ok(Number.isSafeInteger(flags) && flags >= 0);
        assert.equal(p.stability === "unknown", p.floquet_issues.length > 0);
        if (flags !== 0) assert.equal(p.stability, "unknown");
        if (["LP", "BP", "PD", "TR"].includes(p.type)) {
            assert.ok(flags & 32);
            assert.match(p.floquet_issues, /critical_point/);
        }
        if (!Number.isFinite(p.spectrum_real_1)) {
            assert.ok(flags & 2);
            assert.match(p.floquet_issues, /missing_spectrum/);
            assert.equal(p.native_stability, "unknown");
            assert.ok(measures.every(key => p["floquet_" + key] === null));
            continue;
        }
        const phase = Math.hypot(p.spectrum_real_1 - 1, p.spectrum_imag_1);
        const band = 8 * Math.max(Math.sqrt(Number.EPSILON), phase);
        const moduli = Array.from({ length: n - 1 }, (_, i) =>
            Math.hypot(p["spectrum_real_" + (i + 2)], p["spectrum_imag_" + (i + 2)]));
        const gaps = moduli.map(m => Math.abs(m - 1));
        const gap = Math.min(...gaps), radius = Math.max(...moduli);
        const outside = moduli.filter(m => m > 1).length;
        near(p.floquet_phase_error, phase);
        near(p.floquet_band, band);
        near(p.floquet_gap, gap);
        near(gaps[p.floquet_nearest - 1], gap); // either mode of a conjugate pair
        near(p.floquet_radius, radius);
        assert.equal(p.floquet_outside, outside);
        if (phase >= 1e-4) assert.ok(flags & 4);
        if (gap <= band) assert.ok(flags & 8);
        if (p.type !== "MX") assert.equal(p.native_stability, p.stable ? "stable" : "unstable");
        if (flags || phase >= 1e-4 || (gap <= 1e-5 && radius <= 1 + 1e-5)) {
            assert.equal(p.stability, "unknown");
        } else {
            assert.equal(p.stability, outside ? "unstable" : "stable");
            assert.equal(p.stability, p.native_stability);
        }
    }
}

export async function inspectCycle(panel, p, es) {
    const section = panel.locator("[data-floquet]");
    const summary = section.locator(":scope > summary");
    assert.ok(await summary.isVisible());
    assert.equal(await summary.textContent(), es ? "Comprobaciones de Floquet" : "Floquet checks");
    if (await section.getAttribute("open") === null) await summary.press("Enter");
    const flag = section.locator("[data-raw-sign]");
    assert.ok(await flag.isVisible());
    assert.ok((await flag.textContent()).includes("stable = " + p.stable + "."));
    const cells = await section.locator("[data-evidence]").evaluateAll(nodes =>
        Object.fromEntries(nodes.map(el => [el.dataset.evidence, el.textContent])));
    for (const key of ["flags", ...measures]) {
        const value = p["floquet_" + key];
        assert.equal(cells[key], value === null ? (es ? "sin medir" : "unmeasured") :
            key === "nearest" ? "#" + (value + 1) : String(Number(value.toPrecision(12))));
    }
    const variation = section.locator("[data-variation]");
    if (p.variation_evaluations === null) {
        assert.ok(await variation.isHidden());
    } else {
        const checks = variation.locator("summary");
        assert.ok(await checks.isVisible());
        assert.equal(await checks.textContent(), es ? "Comprobaciones independientes" : "Independent checks");
        if (await variation.getAttribute("open") === null) await checks.press("Enter");
        assert.ok(await variation.locator("dl").isVisible());
        const values = await variation.locator("[data-check]").evaluateAll(nodes =>
            Object.fromEntries(nodes.map(el => [el.dataset.check, el.textContent])));
        for (const key of independent)
            assert.equal(values[key], String(Number(p["variation_" + key].toPrecision(12))));
    }
    const detail = panel.locator("[data-detail]");
    assert.equal(await detail.getAttribute("aria-live"), "polite");
    assert.equal(await detail.getAttribute("aria-atomic"), "true");
    if (p.stability === "unknown") {
        assert.notEqual(await detail.getAttribute("data-unresolved"), null);
        assert.match(await detail.textContent(), es ?
            /Estabilidad comprobada · sin determinar/ : /Checked stability · unknown/);
    } else {
        assert.equal(await detail.getAttribute("data-unresolved"), null);
    }
    assert.ok(await panel.evaluate(el => document.documentElement.scrollWidth <= window.innerWidth + 1));
}

// Tab from the expanded diagnostics to the live orbit selector, then
// back. Check the center 24 px square against the sticky documentation bar.
export async function checkOrbitFocus(panel) {
    const summary = panel.locator("[data-variation] > summary");
    const orbit = panel.locator("#auto-orbit-variable");
    const reachable = target => target.evaluate(el => {
        const box = el.getBoundingClientRect();
        const x = box.x + box.width / 2, y = box.y + box.height / 2;
        return el === document.activeElement && [-12, 12].every(dx =>
            [-12, 12].every(dy => el.contains(document.elementFromPoint(x + dx, y + dy))));
    });
    await summary.press("Tab");
    assert.ok(await reachable(orbit), "The focused orbit selector is covered");
    await orbit.press("Shift+Tab");
    assert.ok(await reachable(summary), "The focused independent checks control is covered");
}

// On the primary orbit x² + y² = a. The radial exponent is −2a.
// The second oscillator has a complex pair in TR and two real modes in PD.
export function checkAnalyticRadius(cycles, type) {
    for (const p of cycles.filter(p => p.a > .01)) {
        const growth = type === "TR" ? p.a - .2 : Math.sqrt(p.a) - .4;
        const expected = Math.exp(p.period * Math.max(growth, -2 * p.a));
        assert.ok(Number.isFinite(p.variation_radius) && Math.abs(p.variation_radius - expected) < 1e-5,
            "Independent " + type + " radius at a=" + p.a + " differs from " + expected);
    }
}

// Compare at the same physical part of the stable primary branch. The
// independently integrated phase vetoes a sign even though AUTO's own
// phase and gap are well resolved. Keep both observations for inspection.
export async function checkCoarseTorus(page, diagram, numerics) {
    const script = await readFile(new URL("./torus_resolution_worker.mjs", import.meta.url), "utf8");
    const result = await page.evaluate(async script => {
        const url = URL.createObjectURL(new Blob([script], { type: "text/javascript" }));
        const worker = new Worker(url, { type: "module" });
        let timer;
        try {
            return await new Promise((resolve, reject) => {
                timer = setTimeout(() => reject(Error("Coarse torus test timed out")), 45000);
                worker.onmessage = event => resolve(event.data);
                worker.onerror = event => reject(Error(event.message));
                worker.postMessage(new URL("../assets/", location.href).href);
            });
        } finally {
            clearTimeout(timer);
            worker.terminate();
            URL.revokeObjectURL(url);
        }
    }, script);
    assert.ok(!result.error, result.error);
    assert.deepEqual(result.mesh, { NTST: 16, NCOL: 2 });
    assert.equal(result.matches.length, 1);
    const [coarse] = result.matches;
    const matches = diagram.filter(p => p.branch < 0 && Math.abs(p.a - coarse.parameter) < 2e-5);
    assert.equal(matches.length, 1);
    const [baseline] = matches;
    const { NTST, NCOL } = numerics;
    assert.deepEqual([NTST, NCOL], [40, 4]);
    assert.equal(baseline.stability, "stable");
    assert.equal(baseline.floquet_flags, 0);
    assert.ok(baseline.variation_phase < 1e-8);
    assert.equal(coarse.type, "");
    assert.equal(coarse.stable, 1);
    assert.equal(coarse.nativeStability, "stable");
    const f = coarse.floquet;
    assert.ok(f.phase_error < 1e-8 && f.gap > .49 && f.gap > f.band);
    assert.equal(f.outside, 0);
    assert.equal(f.variation.outside, 0);
    assert.ok(f.variation.clearance > f.variation.band);
    assert.ok(f.variation.phase >= 1e-4 && f.variation.phase < 1.2e-4);
    assert.equal(f.flags, 256);
    assert.deepEqual(coarse.issues, ["disputed_variation"]);
    assert.equal(coarse.checked, "unknown");
    return { baseline: { mesh: { NTST, NCOL }, point: baseline }, coarse: { mesh: result.mesh, point: coarse } };
}

export async function inspectLecar(panel, diagram, fold, download) {
    const sample = panel.getByLabel("Inspect any sample");
    await inspectCycle(panel, fold, false);
    assert.equal(fold.stable, 1);
    assert.equal(fold.native_stability, "stable");
    assert.match(await panel.locator("[data-detail]").textContent(), /critical cycle/);
    const index = diagram.findIndex(p => p.branch === fold.branch && p.point === 10);
    assert.ok(index >= 0 && index < diagram.indexOf(fold));
    const previous = panel.getByRole("button", { name: "Previous sample" });
    for (let i = diagram.indexOf(fold); i > index; --i) await previous.press("Enter");
    assert.equal(await sample.inputValue(), String(index));
    const p = diagram[index];
    assert.equal(p.type, "");
    assert.equal(p.label, 0);
    assert.equal(p.stable, 0);
    assert.equal(p.native_stability, "unstable");
    assert.ok(p.floquet_flags & 4);
    assert.match(p.floquet_issues, /phase_error/);
    assert.ok(Math.abs(p.floquet_phase_error - .01531) < .00001);
    await inspectCycle(panel, p, false);
    assert.match(await panel.locator("[data-detail]").textContent(), /phase multiplier is too far from \+1/);
    assert.match(await panel.locator("[data-spectrum]").textContent(), /#1 1\.0153/);
    const saved = await download("analysis", "ambiguous");
    const { selected } = JSON.parse(saved);
    assert.equal(selected.point, p.point);
    assert.equal(selected.stable, p.stable);
    assert.equal(selected.nativeStability, p.native_stability);
    for (const key of ["flags", ...measures]) assert.equal(selected.floquet[key], p["floquet_" + key]);
    return { diagram, saved, index };
}

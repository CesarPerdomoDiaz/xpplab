// Check the browser export against its unsorted raw spectra. Do not use
// the production classifier here, even for the choice of phase multiplier.
import assert from "node:assert/strict";

const measures = ["phase_error", "band", "nearest", "gap", "radius", "outside"];

export function checkFloquetRows(rows) {
    const n = Object.keys(rows[0]).filter(key => key.startsWith("spectrum_real_")).length;
    const near = (x, y) => assert.ok(Number.isFinite(x) && Math.abs(x - y) <=
        1e-14 * Math.max(1, Math.abs(y)), "Floquet measurement " + x + " differs from " + y);
    for (const p of rows) {
        assert.equal(p.stable, Number(p.point < 0));
        const flags = p.floquet_flags;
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
    const summary = section.locator("summary");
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

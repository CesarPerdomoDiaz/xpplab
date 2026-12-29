// Exercise the published UI, exported numbers, and real AUTO worker at any site prefix.
import assert from "node:assert/strict";
import "./check_lab_contracts.mjs";
import {
    checkAnalyticRadius, checkCoarseTorus, checkFloquetRows, checkOrbitFocus, inspectCycle, inspectLecar,
} from "./check_floquet.mjs";
import { checkBilingualContinuation } from "./check_continuation_locales.mjs";
import { checkSheared } from "./check_crossing.mjs";
import { checkCycleSeed } from "./check_cycle_seed.mjs";
import { checkWilsonContinuation } from "./check_wilson_continuation.mjs";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [url, modules, output, scope] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const { source: axe } = require("axe-core");
await fs.mkdir(output, { recursive: true });

function near(actual, expected, tolerance) {
    assert.ok(Number.isFinite(actual) && Math.abs(actual - expected) < tolerance,
        `Expected ${actual} within ${tolerance} of ${expected}`);
}
function parseCsv(text) {
    const [header, ...lines] = text.trim().split(/\r?\n/);
    const fields = header.split(",");
    const rows = lines.map(line => {
        const cells = line.split(",");
        assert.equal(cells.length, fields.length);
        return Object.fromEntries(cells.map((v, i) => [fields[i],
            ["type", "stability", "termination", "native_stability", "floquet_issues", "stage"].includes(fields[i]) ?
                v : v === "" ? null : Number(v)]));
    });
    if (fields.includes("native_stability")) checkFloquetRows(rows);
    return rows;
}
for (const [name, engine, options, viewport] of [
    ["chrome", chromium, { channel: "chrome" }, { width: 1366, height: 900 }],
    ["firefox", firefox, {}, { width: 393, height: 850 }],
]) {
    const browser = await engine.launch(options);
    try {
        const checks = { browser, name, url, output, viewport, axe, parseCsv, near };
        if (scope !== "wilson" && scope !== "crossing") await checkCycleSeed(checks);
        if (scope === "cycle") continue;
        await checkWilsonContinuation(checks);
        if (scope === "wilson") continue;
        await checkSheared(checks);
        if (scope === "crossing") continue;
        const page = await browser.newPage({ viewport, acceptDownloads: true });
        page.setDefaultTimeout(45000);
        const errors = [];
        page.on("pageerror", e => errors.push(e.message));
        await page.goto(url, { waitUntil: "domcontentloaded" });
        const panel = page.locator(".continuation-lab"), status = panel.getByRole("status");
        const classified = await page.evaluate(async () => {
            const { stability } = await import(new URL("../assets/continuation-plot.mjs", location.href));
            const point = { type: "", periodic: 0, stable: 1, real: [NaN, NaN], imag: [NaN, NaN] };
            const angle = 0.6;
            return [
                stability(point), stability({ ...point, stable: 0 }),
                stability({ ...point, real: [0, 0], imag: [0, 0] }),
                stability({ ...point, real: [0.8, 1.000002], imag: [0, 0] }),
                stability({ ...point, real: [Math.cos(angle), Math.cos(angle)], imag: [Math.sin(angle), -Math.sin(angle)] }),
                stability({ ...point, real: [1, 1.02], imag: [0, 0] }),
                stability({ ...point, stable: 0, real: [0.7, 0.8], imag: [0, 0] }),
                stability({ ...point, newtonReal: [-0.1, -0.5] }),
            ];
        });
        assert.deepEqual(classified, ["unknown", "unknown", "unknown", "marginal", "marginal", "unstable", "stable", "stable"]);
        const model = panel.getByLabel("Lesson", { exact: true }), go = panel.getByRole("button", { name: "Continue equilibria" });
        const special = panel.getByLabel("Saved or special point"), sample = panel.getByLabel("Inspect any sample");
        const limit = panel.getByLabel("Maximum points per branch");
        async function run(button) {
            await button.press("Enter");
            await status.filter({ hasText: /diagram samples|failed|unexpected|invalid|unavailable|exceeded|Incomplete|outside|worker could not/i }).waitFor();
            assert.match(await status.textContent(), /diagram samples/);
        }
        async function download(kind, stage = "") {
            // Chromium can suppress bursts of programmatic downloads. Keep
            // repeated export clicks below the rate of that limiter on fast runners.
            if (name === "chrome") await new Promise(resolve => setTimeout(resolve, 300));
            const [file] = await Promise.all([
                page.waitForEvent("download"),
                panel.locator('[data-download="' + kind + '"]').click(),
            ]);
            const text = await fs.readFile(await file.path(), "utf8");
            await fs.writeFile(path.join(output, [name, stage, file.suggestedFilename()].filter(Boolean).join("-")), text);
            return text;
        }
        async function select(label, rows) {
            const index = rows.findIndex(p => p.label === label);
            assert.ok(index >= 0);
            await special.selectOption(String(index));
            assert.equal(await sample.inputValue(), String(index));
        }
        let lecar, torus;
        for (const id of ["saddle_node", "hopf", "lecar", "period_doubling", "torus"]) {
            await model.selectOption(id);
            await run(go);
            const steady = parseCsv(await download("diagram", "steady"));
            assert.ok(steady.every(p => p.branch > 0));
            const ode = await download("model");
            assert.match(ode, /^done\s*$/m);
            const settings = JSON.parse(await download("settings"));
            assert.equal(settings.model, id);
            assert.ok(settings.apiVersion >= 36);
            assert.equal(settings.limit, settings.numerics.NMAX);
            assert.equal(settings.terminations.length, 1);
            assert.equal(settings.terminations[0].points, steady.length);
            assert.match(settings.terminations[0].reason, /^(parameter_(min|max)|norm_(min|max)|step_limit|user_target)$/);
            assert.ok(settings.equilibrium.real.every(Number.isFinite));
            if (id === "saddle_node") {
                const fold = steady.find(p => p.type === "LP");
                near(fold.a, 0, 1e-5);
                assert.ok(steady.some(p => p.min_X < -0.1 && p.stability === "stable"));
                assert.ok(steady.some(p => p.min_X > 0.1 && p.stability === "unstable"));
                for (const p of steady) near(p.a, -(p.min_X ** 2), 1e-5);
                await panel.getByLabel("Continuation parameter").selectOption("b");
                await panel.getByLabel("Starting equilibrium").selectOption("1");
                await panel.getByText("Numerical settings", { exact: true }).click();
                await panel.getByLabel("Initial step").selectOption("0.006");
                await run(go);
                const shift = parseCsv(await download("diagram", "translation"));
                assert.ok(!shift.some(p => p.type === "LP"));
                for (const p of shift) near(p.min_X, p.b + 0.4, 1e-5);
                assert.equal(JSON.parse(await download("settings", "translation")).numerics.DS, 0.006);
                await panel.getByText("Numerical settings", { exact: true }).click();
                continue;
            }
            const hb = steady.find(p => p.type === "HB");
            near(hb[settings.parameter], id === "lecar" ? 0.26246 : 0, 2e-4);
            if (id === "lecar") {
                const upper = steady.filter(p => p.type === "HB").at(-1);
                near(upper.iapp, 0.45695, 0.0001);
                await select(upper.label, steady);
                assert.ok(await panel.locator("[data-restart]").isHidden());
            }
            await select(hb.label, steady);
            await run(panel.getByRole("button", { name: "Continue periodic orbits from HB" }));
            const diagram = parseCsv(await download("diagram", "primary")), cycles = diagram.filter(p => p.branch < 0);
            assert.ok(cycles.length > 5);
            if (id === "hopf") {
                await panel.getByLabel("Diagram variable").selectOption("period");
                assert.equal(await sample.locator("option").count(), cycles.length);
                assert.match(await panel.locator("[data-diagram-caption]").textContent(), /Period versus a/);
                await panel.getByLabel("Visible branch").selectOption(String(steady[0].branch));
                assert.equal(await sample.locator("option").count(), steady.length);
                await panel.getByLabel("Visible branch").selectOption("");
                const hbAnalysis = await download("analysis");
                await panel.getByLabel("Reopen saved analysis").setInputFiles({ name: "hopf.json", mimeType: "application/json", buffer: Buffer.from(hbAnalysis) });
                try {
                    await status.filter({ hasText: "Saved analysis reproduced." }).waitFor();
                } catch (error) {
                    console.error(name, "Hopf analysis replay", await status.textContent(), errors);
                    throw error;
                }
            }
            const first = cycles[0];
            assert.equal(first.stability, "unknown");
            assert.ok(Number.isNaN(first.spectrum_real_1));
            if (id === "lecar") {
                const folds = cycles.filter(p => p.type === "LP");
                near(folds[0].iapp, 0.2484, 0.0001);
                near(folds[1].iapp, 0.4657, 0.0001);
                assert.ok(cycles.some(p => p.stability === "stable") && cycles.some(p => p.stability === "unstable"));
                await select(folds[0].label, diagram);
                const mesh = parseCsv(await download("orbit"));
                assert.ok(Math.max(...mesh.map(p => p.V)) - Math.min(...mesh.map(p => p.V)) > 0.1);
                lecar = await inspectLecar(panel, diagram, folds[0], download);
                continue;
            }
            const endpoint = cycles.at(-1);
            near(endpoint.period, 2 * Math.PI, 1e-4);
            near(endpoint.max_X, Math.sqrt(endpoint.a), 0.002);
            if (id === "hopf") {
                assert.ok(cycles.filter(p => p.a > 0.01).every(p => p.stability === "stable"));
                const transverse = Math.exp(-2 * endpoint.a * endpoint.period);
                assert.ok([endpoint.spectrum_real_1, endpoint.spectrum_real_2].some(re => Math.abs(re - transverse) < 1e-4));
                await select(endpoint.label, diagram);
                const mesh = parseCsv(await download("orbit"));
                near(mesh.at(-1).T - mesh[0].T, 2 * Math.PI, 1e-4);
                continue;
            }
            const type = id === "torus" ? "TR" : "PD";
            const i = cycles.findIndex(p => p.type === type), event = cycles[i];
            near(event.a, type === "PD" ? 0.16 : 0.2, 1e-4);
            assert.equal(cycles[i - 1].stability, "stable");
            assert.equal(cycles[i + 1].stability, "unstable");
            const eig = [1, 2, 3, 4].map(n => [event["spectrum_real_" + n], event["spectrum_imag_" + n]]);
            await select(event.label, diagram);
            assert.equal(event.stability, "unknown");
            assert.equal(event.floquet_flags & 40, 40);
            assert.ok(event.floquet_flags & 256);
            assert.ok(event.variation_clearance <= event.variation_band);
            checkAnalyticRadius(cycles, type);
            await inspectCycle(panel, event, false);
            assert.match(await panel.locator("[data-detail]").textContent(), /critical cycle/);
            if (type === "TR") {
                const saved = await download("analysis", "critical");
                const { selected } = JSON.parse(saved);
                assert.equal(selected.floquet.variation.radius, event.variation_radius);
                torus = { diagram, saved, index: diagram.indexOf(event) };
                const control = await checkCoarseTorus(page, diagram, settings.numerics);
                await fs.writeFile(path.join(output, name + "-torus-resolution.json"), JSON.stringify(control, null, 2) + "\n");
                const pair = eig.filter(([, im]) => Math.abs(im) > 0.1);
                assert.equal(pair.length, 2);
                for (const [re, im] of pair) {
                    near(re, Math.cos(2 * Math.PI * (Math.SQRT2 - 1)), 1e-4);
                    near(Math.hypot(re, im), 1, 1e-4);
                }
                assert.ok(await panel.locator("[data-restart]").isHidden());
            } else {
                assert.ok(eig.some(([re, im]) => Math.hypot(re + 1, im) < 1e-4));
                await run(panel.getByRole("button", { name: "Switch to doubled branch from PD" }));
                const doubled = parseCsv(await download("diagram", "daughter")), end = doubled.at(-1);
                assert.notEqual(end.branch, event.branch);
                near(end.period, 4 * Math.PI, 0.001);
                await select(end.label, doubled);
                const mesh = parseCsv(await download("orbit"));
                const radius = Math.max(...mesh.map(p => Math.hypot(p.U, p.V)));
                assert.ok(radius > 0.1);
                const mid = mesh.reduce((best, p) => Math.abs(p.T - end.period / 2) < Math.abs(best.T - end.period / 2) ? p : best);
                assert.ok(Math.hypot(mid.U + mesh[0].U, mid.V + mesh[0].V) < radius * 0.08);
                assert.ok(Math.hypot(mesh.at(-1).U - mesh[0].U, mesh.at(-1).V - mesh[0].V) < 1e-4);
            }
        }

        await panel.screenshot({
            path: path.join(output, name + "-torus-lab.png"),
            style: ".md-header, .md-tabs, .md-top { visibility: hidden !important }",
        });
        await page.addScriptTag({ content: axe });
        await page.addStyleTag({ content: "*, *::before, *::after { transition: none !important; }" });
        for (const scheme of ["default", "slate"]) {
            await page.locator("body").evaluate((body, scheme) => body.setAttribute("data-md-color-scheme", scheme), scheme);
            const issues = await panel.evaluate(async el => (await window.axe.run(el, {
                runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            })).violations.map(v => [v.id, v.nodes.map(n => n.target)]));
            assert.deepEqual(issues, [], name + " " + scheme);
        }
        await checkOrbitFocus(panel);
        const previousLength = await sample.locator("option").count();
        await go.evaluate(button => { button.click(); document.querySelector("[data-cancel]").click(); });
        assert.match(await status.textContent(), /cancelled/);
        assert.equal(await sample.locator("option").count(), previousLength);
        // Force the page's actual deadline callback while the new worker is
        // loading. The previous diagram and its exports must survive.
        await go.evaluate(button => {
            const original = window.setTimeout;
            window.setTimeout = (fn, delay, ...args) => original(fn, delay === 45000 ? 0 : delay, ...args);
            try { button.click(); } finally { window.setTimeout = original; }
        });
        await status.filter({ hasText: "exceeded the 45-second limit" }).waitFor();
        assert.equal(await sample.locator("option").count(), previousLength);
        await model.selectOption("period_doubling");
        await panel.getByText("Numerical settings", { exact: true }).click();
        await limit.fill("8");
        await run(go);
        const short = parseCsv(await download("diagram", "short"));
        assert.ok(short.length <= 8);
        assert.ok(!short.some(p => p.type === "PD"));
        const request = { model: "period_doubling", parameter: "a", seed: 0, step: null, hopf: 0, doubling: 0, limit: 100 };
        const workerReply = request => page.evaluate(async request => {
            const worker = new Worker(new URL("../assets/continuation-worker.mjs", location.href), { type: "module" });
            try {
                const reply = new Promise((resolve, reject) => { worker.onmessage = e => resolve(e.data); worker.onerror = reject; });
                worker.postMessage(request);
                return await reply;
            } finally { worker.terminate(); }
        }, request);
        const rejectRequest = async request => (await workerReply(request)).error;
        assert.match(await rejectRequest({ ...request, limit: 50000 }), /range/);
        assert.match(await rejectRequest({ ...request, model: "local" }), /supported lesson/);
        assert.match(await rejectRequest({ ...request, numericOptions: {} }), /Unsupported continuation option/);
        assert.match(await rejectRequest({ ...request, hopf: 99 }), /restart is unavailable/);
        assert.match(await rejectRequest({ ...request, model: "torus", hopf: 2, doubling: 4 }), /Unsupported restart/);
        await model.selectOption("scalar");
        const source = "# Shifted fold\r\npar a=-.16,b=.1\r\nq'=a+(q-b)^2\r\ninit q=-.25\r\ndone\r\n";
        const file = (name, value) => ({ name, mimeType: "text/plain", buffer: Buffer.from(value) });
        await panel.getByLabel("Open scalar .ode").setInputFiles(file("example.ode", source));
        await page.waitForFunction(() => document.querySelector("#auto-source").value.includes("q'"));
        await panel.getByLabel("Lower parameter bound").fill("-0.32");
        await panel.getByLabel("Upper parameter bound").fill("0.24");
        await run(go);
        const foldRows = parseCsv(await download("diagram", "fold"));
        const fold = foldRows.find(p => p.type === "LP");
        near(fold.a, 0, 1e-6);
        near(fold.min_Q, 0.1, 1e-5);
        assert.equal(fold.stability, "marginal");
        for (const p of foldRows) {
            near(p.a, -((p.min_Q - 0.1) ** 2), 1e-6);
            if (Math.abs(p.min_Q - 0.1) > 0.001) assert.equal(p.stability, p.min_Q < 0.1 ? "stable" : "unstable");
        }
        assert.ok(foldRows.some(p => p.min_Q > 0.2) && foldRows.some(p => p.min_Q < -0.2));
        assert.equal(await download("model"), source);
        await download("python");
        const saved = await download("analysis"), record = JSON.parse(saved);
        assert.deepEqual(record.initial, { Q: -0.25 });
        assert.match(record.engineSha256, /^[0-9a-f]{64}$/);
        assert.equal(record.numerics.PARMIN, -0.32);
        assert.ok(await panel.locator("[data-restart]").isHidden());
        await panel.getByLabel("Continuation parameter").selectOption("b");
        await run(go);
        for (const p of parseCsv(await download("diagram", "translation"))) near(p.min_Q, p.b - 0.4, 1e-6);
        const open = panel.getByLabel("Reopen saved analysis");
        await open.setInputFiles(file("altered.json", JSON.stringify({ ...record, engineSha256: "0".repeat(64) })));
        await status.filter({ hasText: "different WebAssembly engine revision" }).waitFor();
        await open.setInputFiles(file("fold.json", saved));
        await status.filter({ hasText: "Saved analysis reproduced." }).waitFor();
        assert.deepEqual(parseCsv(await download("diagram", "replay")), foldRows);
        const scalar = { ...record.request, source };
        assert.match(await rejectRequest({ ...scalar, upper: -0.25 }), /bounds/);
        assert.match(await rejectRequest({ ...scalar, hopf: 1 }), /Unsupported restart/);
        for (const equation of ["q'=sin(q)", "q'=t+q", "q'=a\ny'=1", "@ total=1\nq'=a", "q'=q^99"]) {
            assert.ok(await rejectRequest({ ...scalar, source: source.replace("q'=a+(q-b)^2", equation) }));
        }
        await model.selectOption("planar");
        const editor = panel.getByLabel("Planar model source (.ode)");
        const oscillator = await editor.inputValue();
        await editor.focus();
        await page.keyboard.press("Tab");
        assert.ok(await panel.getByLabel("Open planar .ode").evaluate(el => el === document.activeElement));
        await panel.getByLabel("Lower parameter bound").fill("-0.4");
        await panel.getByLabel("Upper parameter bound").fill("0.35");
        await run(go);
        const radial = parseCsv(await download("diagram", "clock-steady"));
        const onset = radial.find(p => p.type === "HB");
        near(onset.mu, 0, 5e-6);
        for (const p of radial) {
            near(p.min_X, 0, 1e-6);
            near(p.min_Y, 0, 1e-6);
            if (Math.abs(p.mu) > .001) assert.equal(p.stability, p.mu < 0 ? "stable" : "unstable");
            if (Number.isFinite(p.spectrum_real_1)) {
                near(p.spectrum_real_1, Math.exp(p.mu) * Math.cos(2), 1e-4);
                near(Math.abs(p.spectrum_imag_1), Math.exp(p.mu) * Math.sin(2), 1e-4);
            }
        }
        const seed = JSON.parse(await download("settings", "clock")).equilibrium;
        assert.ok(seed.residual <= 1e-7);
        seed.state.forEach(v => near(v, 0, 1e-7));
        seed.real.forEach(v => near(v, -.12, 1e-5));
        seed.imag.forEach(v => near(Math.abs(v), 2, 1e-5));
        await select(onset.label, radial);
        await run(panel.getByRole("button", { name: "Continue periodic orbits from HB" }));
        const radialBranches = parseCsv(await download("diagram", "clock"));
        const radialCycles = radialBranches.filter(p => p.branch < 0 && p.mu > .01);
        assert.ok(radialCycles.length > 10);
        for (const p of radialCycles) {
            near(p.period, Math.PI, 1e-4);
            near(p.max_X, Math.sqrt(p.mu), .002);
            near(p.min_Y, -Math.sqrt(p.mu), .002);
            assert.equal(p.stability, "stable");
        }
        const last = radialCycles.at(-1);
        assert.ok([last.spectrum_real_1, last.spectrum_real_2].some(v => Math.abs(v - Math.exp(-2 * last.mu * Math.PI)) < 1e-4));
        await select(last.label, radialBranches);
        await panel.getByLabel("Orbit variable").selectOption("1");
        assert.match(await panel.locator("[data-orbit-caption]").textContent(), /Y versus time/);
        await panel.locator("[data-orbit-panel]").screenshot({ path: path.join(output, name + "-planar-orbit.png") });
        const radialMesh = parseCsv(await download("orbit", "clock"));
        near(radialMesh.at(-1).T - radialMesh[0].T, Math.PI, 1e-4);
        for (const p of radialMesh) near(Math.hypot(p.X, p.Y), Math.sqrt(last.mu), 1e-4);
        near(radialMesh.at(-1).X, radialMesh[0].X, 1e-6);
        near(radialMesh.at(-1).Y, radialMesh[0].Y, 1e-6);
        assert.equal(await download("model", "clock"), oscillator);
        await download("python", "clock");
        const clockRecord = await download("analysis", "clock");
        await open.setInputFiles(file("clock.json", clockRecord));
        await status.filter({ hasText: "Saved analysis reproduced." }).waitFor();
        assert.deepEqual(parseCsv(await download("diagram", "clock-replay")), radialBranches);

        // A damped mechanical fold has q'=v and v'=a+(q-b)^2-kv.
        // On each arm v=0. Its Jacobian determinant is -2(q-b).
        const mechanical = "par a=-.16,b=.1,k=.6\nq'=v\nv'=a+(q-b)^2-k*v\ninit q=-.25,v=.03\ndone\n";
        await panel.getByLabel("Open planar .ode").setInputFiles(file("mechanical.ode", mechanical));
        await page.waitForFunction(() => document.querySelector("#auto-source").value.includes("q'=v"));
        await run(go);
        const mechanicalRows = parseCsv(await download("diagram", "mechanical"));
        const mechanicalFold = mechanicalRows.find(p => p.type === "LP");
        near(mechanicalFold.min_Q, .1, 1e-5);
        near(mechanicalFold.a, 0, 1e-6);
        assert.equal(mechanicalFold.stability, "marginal");
        for (const p of mechanicalRows) {
            near(p.min_V, 0, 1e-6);
            near(p.a, -((p.min_Q - .1) ** 2), 1e-6);
            if (Math.abs(p.min_Q - .1) > .001) assert.equal(p.stability, p.min_Q < .1 ? "stable" : "unstable");
        }
        assert.ok(mechanicalRows.some(p => p.min_Q < -.2) && mechanicalRows.some(p => p.min_Q > .2));
        await download("model", "mechanical");
        await download("analysis", "mechanical");

        // Van der Pol at mu=0 has a center. A spectral crossing alone
        // does not establish a generic Hopf or qualify periodic restart.
        const vdp = "par mu=-.12\nx'=y\ny'=mu*(1-x^2)*y-x\ninit x=.05,y=.03\ndone\n";
        await editor.fill(vdp);
        await run(go);
        const vdpRows = parseCsv(await download("diagram", "vdp"));
        const center = vdpRows.find(p => p.type === "HB");
        near(center.mu, 0, 1e-5);
        await select(center.label, vdpRows);
        assert.ok(await panel.locator("[data-restart]").isHidden());
        for (const p of vdpRows) {
            if (Math.abs(p.mu) > .001) assert.equal(p.stability, p.mu < 0 ? "stable" : "unstable");
            if (Number.isFinite(p.spectrum_real_1)) {
                const expected = Math.exp(p.mu / 2) * Math.cos(Math.sqrt(1 - (p.mu / 2) ** 2));
                near(p.spectrum_real_1, expected, 1e-4);
            }
        }
        const planar = { ...JSON.parse(clockRecord).request, source: vdp, hopf: center.label };
        assert.match(await rejectRequest(planar), /Unsupported restart/);
        assert.match(await rejectRequest({ ...planar, source: oscillator, doubling: 1 }), /Unsupported restart/);
        for (const [from, to] of [["k=2", "k=0.2"], ["k=2", "k=4"]])
            assert.match(await rejectRequest({ ...planar, source: oscillator.replace(from, to) }), /Unsupported restart/);
        // Test the allowed frequency endpoints using renamed state variables
        // and a different growth parameter on both independent browser engines.
        for (const frequency of [.5, 3]) {
            const renamed = oscillator.replaceAll("x", "u").replaceAll("y", "v").replaceAll("mu", "a")
                .replace("k=2", "k=" + frequency);
            const settings = { ...JSON.parse(clockRecord).request, source: renamed, parameter: "a", hopf: 0 };
            const initialBranch = await workerReply(settings);
            assert.ok(!initialBranch.error, initialBranch.error);
            const event = initialBranch.points.find(p => p.type === "HB");
            near(event.parameter, 0, 5e-6);
            const completed = await workerReply({ ...settings, hopf: event.label });
            assert.ok(!completed.error, completed.error);
            const endpoint = completed.points.at(-1);
            near(endpoint.period, 2 * Math.PI / frequency, 2e-4);
            near(endpoint.high[0], Math.sqrt(endpoint.parameter), .002);
        }
        const help = panel.locator("[data-source-label]");
        assert.equal(await help.getAttribute("for"), await editor.getAttribute("id"));
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
        await page.getByRole("link", { name: "Load the spruce budworm example" }).click();
        await panel.locator("#lesson-guide").filter({ hasText: "Spruce budworm" }).waitFor();
        assert.equal(await model.inputValue(), "scalar");
        await run(go);
        const outbreak = parseCsv(await download("diagram", "budworm"));
        const folds = outbreak.filter(p => p.type === "LP");
        assert.equal(folds.length, 2);
        for (const [i, [u, r]] of [[1.1378052, 0.559525012446], [4.7812838, 0.383970731627]].entries()) {
            near(folds[i].r, r, 1e-6);
            near(10 * folds[i].min_V, u, 3e-5);
            await select(folds[i].label, outbreak);
        }
        for (const row of outbreak) {
            const u = 10 * row.min_V;
            assert.ok(u > 0);
            near(row.r * u * (1 - u / 10) - u * u / (1 + u * u), 0, 1e-6);
        }
        console.log(name + " reproduced both budworm folds and the original equilibrium equation.");
        await checkBilingualContinuation({
            page, browser, name, url, output, axe, download, parseCsv, outbreak, clockRecord, radialBranches, radialMesh, lecar, torus,
        });
        assert.deepEqual(errors, []);
        console.log(name + " passed eight fixed lessons, scalar and planar imports, analytic folds and Hopf orbits, analysis replay, keyboard and accessibility.");
    } finally { await browser.close(); }
}

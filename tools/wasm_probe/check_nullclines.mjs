import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { auditNullclineMesh } from "../../docs/lab/assets/models.mjs";

// A vertex on zero and an alternating-sign cell are different diagnostics.
const audit = auditNullclineMesh(31, -1, 1, (x, y) => [x * y, x + 1]);
assert.deepEqual(audit, [{ zeroVertices: 0, alternating: 1 }, { zeroVertices: 32, alternating: 0 }]);
assert.throws(() => auditNullclineMesh(31, -1, 1, () => [0, Infinity]));

const sigmoid = z => 1 / (1 + 3 * Math.exp(-z));
const rateModel = drive => (u, v) =>
    [sigmoid(12 * u - 8 * v - 1 + drive) - u, sigmoid(8 * u - 4 * v / 3 - 5 / 3) - v];

function parse(csv, grid, [x, y], equation) {
    const [header, ...rows] = csv.trim().split("\n");
    assert.equal(header, `component,cells,${x}1,${y}1,${x}2,${y}2,f_start,f_mid,f_end`);
    const curves = [[], []], peak = [0, 0];
    for (const row of rows) {
        const [component, ...fields] = row.split(",");
        const k = [x, y].indexOf(component);
        assert.ok(k >= 0);
        const numbers = fields.map(Number);
        assert.equal(numbers.length, 8);
        assert.ok(numbers.every(Number.isFinite));
        const [n, x1, y1, x2, y2, ...samples] = numbers;
        assert.equal(n, grid);
        // Recompute every signed derivative independently, including midpoints.
        const points = [[x1, y1], [(x1 + x2) / 2, (y1 + y2) / 2], [x2, y2]];
        for (const [j, point] of points.entries()) {
            const expected = equation(...point)[k];
            assert.ok(Math.abs(samples[j] - expected) < 2e-14);
            peak[k] = Math.max(peak[k], Math.abs(samples[j]));
        }
        curves[k].push([x1, y1, x2, y2]);
    }
    assert.ok(curves.every(lines => lines.length > 0 && lines.length <= grid * grid));
    return { curves, peak };
}

function distance(x, y, segments) {
    let best = Infinity;
    for (const [x0, y0, x1, y1] of segments) {
        const dx = x1 - x0, dy = y1 - y0;
        const t = ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy || 1);
        const p = Math.min(1, Math.max(0, t));
        best = Math.min(best, Math.hypot(x - x0 - p * dx, y - y0 - p * dy));
    }
    return best;
}

// Small residuals alone would miss a dropped branch. Sample both analytically
// inverted curves and measure the distance to the nearest actual segment.
function coverage({ curves, peak }, drive, grid) {
    const errors = [0, 0], n = [0, 0];
    for (let i = 1; i < 1000; ++i) {
        const q = i / 1000, input = Math.log(3 * q / (1 - q));
        const exact = [[q, .25 + (12 * (q - .25) + drive - input) / 8],
            [.25 + (4 * (q - .25) / 3 + input) / 8, q]];
        for (const [k, [u, v]] of exact.entries()) {
            if (Math.min(u, v) < 0 || Math.max(u, v) > 1) continue;
            errors[k] = Math.max(errors[k], distance(u, v, curves[k]));
            ++n[k];
        }
    }
    assert.deepEqual(n, [999, 925]);
    // Regression envelopes for these two analytic examples, not a general error bound.
    assert.ok(errors[0] < 4 / grid ** 2 && errors[1] < .5 / grid ** 2);
    assert.ok(peak[0] < 2.25 / grid ** 2 && peak[1] < .8 / grid ** 2);
    return [...errors, ...peak];
}

// The two oscillator contours are straight and orthogonal, so a coordinate
// swap must reverse the long and short dimensions of each painted curve.
async function checkOrientation(canvas, swap) {
    const extents = await canvas.evaluate(el => {
        const rgba = el.getContext("2d").getImageData(0, 0, el.width, el.height).data;
        return [[119, 52, 149], [172, 61, 41]].map(([r, g, b]) => {
            let xmin = el.width, ymin = el.height, xmax = -1, ymax = -1;
            for (let j = 0; j < el.height; ++j) for (let i = 0; i < el.width; ++i) {
                const k = 4 * (j * el.width + i);
                if (rgba[k] !== r || rgba[k+1] !== g || rgba[k+2] !== b || rgba[k+3] < 128) continue;
                xmin = Math.min(xmin, i);
                xmax = Math.max(xmax, i);
                ymin = Math.min(ymin, j);
                ymax = Math.max(ymax, j);
            }
            return [xmax - xmin, ymax - ymin];
        });
    });
    for (const [k, pair] of extents.entries()) {
        const axis = swap ? 1 - k : k;
        assert.ok(pair[axis] > 100 && pair[axis] > 6 * pair[1 - axis], `unresolved contour ${k} at ${pair}`);
    }
}

export async function checkNullclines(context, url, artifacts, name, download, setPalette, axe) {
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const panel = page.locator("#xpplab-browser");
    const model = panel.locator("[name=model]");
    const canvas = panel.locator("[data-orbit]");
    const field = panel.locator("[data-field-toggle]");
    const toggle = panel.locator("[data-null-toggle]");
    const mesh = panel.locator("[data-null-grid]");
    const isolate = panel.locator("[data-null-isolate]");
    const ready = panel.locator("[data-null-measures]");
    const save = panel.locator("[data-null-csv]");
    const value = (key, v) => panel.locator(`[name=${key}]`).fill(String(v));
    const run = async () => {
        await panel.locator('button[type="submit"]').click();
        await panel.locator("[data-plots]").waitFor();
    };
    const swap = async flipped => {
        await panel.locator("[data-horizontal]").selectOption(flipped ? "2" : "1");
        await panel.locator("[data-vertical]").selectOption(flipped ? "1" : "2");
        await ready.waitFor();
    };
    const worst = [0, 0];
    for (const es of [false, true]) {
        const saveCase = async (label, grid, names, rhs) => {
            if (Number(await mesh.inputValue()) !== grid) await mesh.selectOption(String(grid));
            await ready.waitFor();
            const csv = await download(page, save);
            const source = await download(page, panel.locator("[name=ode]"));
            const result = parse(csv, grid, names, rhs);
            for (const [k, key] of ["first", "second"].entries()) {
                const text = await ready.locator(`[data-null-${key}]`).innerText();
                assert.ok(text.includes(`d${names[k]}/dt = 0`));
                assert.ok(text.includes(result.peak[k].toExponential(3)));
                assert.ok(text.includes(String(result.curves[k].length)));
            }
            for (const [ext, content] of [["csv", csv], ["ode", source]]) {
                const file = path.join(artifacts, `${name}-null-${label}-${grid}.${ext}`);
                if (es) assert.equal(await fs.readFile(file, "utf8"), content);
                else await fs.writeFile(file, content, "utf8");
            }
            return { ...result, csv };
        };
        await page.goto(new URL(es ? "../learn/es/neurociencia/" : "../learn/neuroscience/", url).href);
        await page.locator('article a[href*="?lesson=wilson-nullclines"]').click();
        await ready.waitFor();
        assert.equal(await model.inputValue(), "wilson_cowan");
        assert.ok(await field.isChecked() && await toggle.isChecked());
        assert.match(await ready.innerText(), es ? /línea con rombos/ : /line with diamonds/);
        const initial = await download(page, panel.locator("[name=csv]"));
        // Negative test. A corrupted mesh value must reach the worker guard,
        // hide the previous pair and leave the completed trajectory intact.
        await mesh.evaluate(el => el.add(new Option("invalid test mesh", "64")));
        await mesh.selectOption("64");
        await panel.locator("[data-null-status]").filter({ hasText: es ? "Prueba la otra malla" : "Try the other mesh" }).waitFor();
        assert.ok(await save.isDisabled() && await ready.isHidden());
        assert.equal(await download(page, panel.locator("[name=csv]")), initial);
        await mesh.evaluate(el => el.querySelector('option[value="64"]').remove());
        await mesh.selectOption("95");
        await ready.waitFor();
        const screenshot = canvas.locator("..");
        await page.addScriptTag({ content: axe });
        for (const palette of ["slate", "default"]) {
            await setPalette(page, palette);
            const issues = await panel.locator("[data-field]").evaluate(async element =>
                (await window.axe.run(element, {
                    runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                })).violations.map(v => [v.id, v.nodes.map(n => n.target)]));
            assert.deepEqual(issues, []);
            assert.ok(await screenshot.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
            const arrows = await canvas.evaluate(el => el.toDataURL());
            await isolate.check();
            assert.ok(await panel.locator("[data-field-arrow-help]").isHidden());
            assert.match(await canvas.getAttribute("aria-describedby"), /nullcline-readout/);
            assert.notEqual(await canvas.evaluate(el => el.toDataURL()), arrows);
            await screenshot.screenshot({
                path: path.join(artifacts, `${name}-null-${es ? "es" : "en"}-${palette}.png`),
                style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
            });
            await isolate.uncheck();
            assert.ok(await panel.locator("[data-field-arrow-help]").isVisible());
        }

        let unchanged;
        for (const drive of [.08, 0]) {
            if (!drive) {
                await value("par_drive", 0);
                assert.ok(await panel.locator("[data-plots]").isHidden());
                assert.ok(await save.isDisabled());
                await run();
            }
            const label = drive ? "population" : "onset";
            const fine = await saveCase(label, 95, ["U", "V"], rateModel(drive));
            const coarse = await saveCase(label, 31, ["U", "V"], rateModel(drive));
            const low = coverage(coarse, drive, 31), high = coverage(fine, drive, 95);
            for (let i = 0; i < low.length; ++i) assert.ok(high[i] < low[i] / 6);
            worst[0] = Math.max(worst[0], ...high.slice(0, 2));
            worst[1] = Math.max(worst[1], ...high.slice(2));
            if (drive) {
                unchanged = fine.curves[1];
                assert.equal(await download(page, panel.locator("[name=csv]")), initial);
            } else {
                assert.deepEqual(fine.curves[1], unchanged);
                for (const curve of fine.curves) assert.ok(distance(.25, .25, curve) < .0003);
            }
        }

        for (const [key, names, params, rhs] of [
            ["harmonic", ["X", "Y"], { omega: 2 }, (x, y) => [y, -4 * x]],
            ["pendulum", ["THETA", "V"], { damping: 0 }, (x, y) => [y, -Math.sin(x)]],
            ["hoop", ["TH", "V"], { spin: 3, drag: 0 }, (x, y) => [y, 1.5 * Math.sin(2 * x) - Math.sin(x)]],
            ["clock", ["X", "Y"], { rate: 1/7 }, (x, y) => {
                const a = (1 - Math.hypot(x, y) ** 2) / 7;
                return [a * x - y, a * y + x];
            }],
        ]) {
            await model.selectOption(key);
            await value("total", 1);
            for (const [param, number] of Object.entries(params)) await value("par_" + param, number);
            await run();
            await field.check();
            assert.ok(!await toggle.isChecked());
            await toggle.check();
            const { curves, csv } = await saveCase(key, 95, names, rhs);
            if (key === "harmonic") {
                assert.deepEqual(curves.map(z => z.length), [95, 95]);
                await isolate.check();
                await checkOrientation(canvas, false);
                await swap(true);
                await checkOrientation(canvas, true);
                assert.equal(await download(page, save), csv);
                await swap(false);
            } else if (key === "clock") {
                // Each component has exact zeros at two different corners for rate=1/7.
                const warning = await ready.locator("[data-null-caution]").innerText();
                assert.match(warning, es ? /2 vértices nulos/ : /2 zero vertices/);
                assert.match(warning, es ? /2 segmentos de longitud nula/ : /2 zero-length/);
                for (const curve of curves)
                    assert.equal(curve.filter(([x, y, a, b]) => x === a && y === b).length, 2);
            } else {
                const roots = [-Math.PI, 0, Math.PI];
                if (key === "hoop") roots.push(-Math.acos(1/3), Math.acos(1/3));
                assert.equal(curves[1].length, roots.length * 95);
                for (const x of roots) {
                    for (const curve of curves) {
                        const tolerance = Math.abs(x) === Math.PI ? 5e-7 : .001;
                        assert.ok(distance(x, 0, curve) < tolerance, `missing ${key} stationary point ${x}`);
                    }
                }
            }
        }
        // A pending contour calculation cannot repopulate invalidated plots.
        await mesh.selectOption("31");
        await model.selectOption("lorenz");
        await run();
        assert.ok(await toggle.isHidden() && await save.isDisabled());
    }
    await page.close();
    assert.deepEqual(errors, []);
    console.log(`${name} verified native nullclines, stationary boundaries and both Wilson–Cowan curves. Fine-grid maximum distance and residual ${worst.join(", ")}`);
}

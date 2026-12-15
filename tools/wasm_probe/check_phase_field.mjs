import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { samplePhaseField } from "../../docs/lab/assets/models.mjs";

// Exercise the profile boundary without relying on the browser visibility check.
for (const model of ["lorenz", "custom", "henon", "logistic", "logistic_map", "budworm"])
    assert.equal(samplePhaseField(model, [], () => assert.fail("Unreviewed field")), null);
const short = [[0, 1], [1, 0], [0, -1]];
assert.throws(() => samplePhaseField("harmonic", short, () => [0, Infinity]), /Non-finite derivative/);
assert.throws(() => samplePhaseField("harmonic", short.slice(1), () => [0, 0]), /phase coordinates/);

// Independent equations with edited parameter values, including an exponential
// sigmoid in place of the half-angle tanh used by the Wilson–Cowan model.
const sigmoid = z => 1 / (1 + 3 * Math.exp(-z));
const fields = [
    ["harmonic", ["X", "Y"], { omega: 2 }, [-2, 2], (x, y) => [y, -4 * x]],
    ["pendulum", ["THETA", "V"], { damping: 0.2 }, [-Math.PI, Math.PI],
        (x, y) => [y, -Math.sin(x) - 0.2 * y]],
    ["hoop", ["TH", "V"], { spin: 3, drag: 0.25 }, [-Math.PI, Math.PI],
        (x, y) => [y, 1.5 * Math.sin(2 * x) - Math.sin(x) - 0.25 * y]],
    ["clock", ["X", "Y"], { rate: 0.7 }, [-2, 2],
        (x, y) => {
            const a = 0.7 * (1 - Math.hypot(x, y) ** 2);
            return [a * x - y, a * y + x];
        }],
    ["wilson_cowan", ["U", "V"], { drive: 0.08, bias: -0.04 }, [0, 1],
        (x, y) => [sigmoid(12 * x - 8 * y - 1 + .08) - x, sigmoid(8 * x - 4 * y / 3 - 5 / 3 - .04) - y]],
];

function checkGrid(csv, [label, [xName, yName], , [lo, hi], formula]) {
    const [header, ...rows] = csv.trim().split("\n");
    assert.equal(header, `${xName},${yName},d${xName}_dt,d${yName}_dt`);
    assert.equal(rows.length, 289);
    let error = 0;
    for (const [k, line] of rows.entries()) {
        const numbers = line.split(",").map(Number);
        assert.equal(numbers.length, 4);
        const [x, y, u, v] = numbers;
        assert.ok(Math.abs(x - (lo + (k % 17) * (hi - lo) / 16)) <= 1e-15);
        assert.ok(Math.abs(y - (lo + Math.floor(k / 17) * (hi - lo) / 16)) <= 1e-15);
        const [du, dv] = formula(x, y);
        error = Math.max(error, Math.abs(du - u), Math.abs(dv - v));
        assert.ok(error < 2e-14, `${label} sample ${k} disagrees with independent RHS by ${error}`);
    }
    return error;
}

// The harmonic vector at (2, 0) points down, or left after swapping axes.
// Measure the painted arrowhead's side, independent of the text and CSV.
async function arrowHead(canvas, swapped) {
    const weight = await canvas.evaluate((el, flipped) => {
        const { width, height } = el.getBoundingClientRect();
        const scale = window.devicePixelRatio || 1;
        const x = 47 + (width - 57) / 2, y = 10 + (height - 57) / 2;
        const radius = (Math.min(width, height) - 87) / 2;
        const cx = x + (flipped ? 0 : radius), cy = y - (flipped ? radius : 0);
        const ctx = el.getContext("2d");
        const values = ctx.getImageData(0, 0, el.width, el.height).data;
        const weights = [0, 0];
        for (let j = 0; j < el.height; ++j) for (let i = 0; i < el.width; ++i) {
            const dx = (i + 0.5) / scale - cx, dy = (j + 0.5) / scale - cy;
            if (Math.hypot(dx, dy) > 10) continue;
            const k = 4 * (j * el.width + i);
            // Green ink is distinct from the axes and trajectory in both palettes.
            if (values[k+1] <= values[k] + 20 || values[k+1] < values[k+2]) continue;
            weights[(flipped ? -dx : dy) > 0 ? 1 : 0] += values[k+3];
        }
        return weights;
    }, swapped);
    assert.ok(weight[1] > 1.12 * weight[0], `unexpected arrowhead ${weight} after swap=${swapped}`);
}

export async function checkPhaseField(context, url, artifacts, name, downloadText, setPalette, axe) {
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    const panel = page.locator("#xpplab-browser");
    const canvas = panel.locator("[data-orbit]");
    const model = panel.locator("[name=model]");
    const toggle = panel.locator("[data-field-toggle]");
    const csv = panel.locator("[name=csv]");
    const fieldCSV = panel.locator("[data-field-csv]");
    const point = panel.locator("[data-field-point]");
    const derivative = panel.locator("[data-field-derivative]");
    const cues = panel.locator("[data-field-cue]");
    const inspector = panel.locator("#field-inspector");
    const usePoint = panel.locator("[data-field-use]");
    const setting = (key, value) => panel.locator(`[name=${key}]`).fill(String(value));
    const run = async () => {
        await panel.locator("button[type=submit]").click();
        await panel.locator("[data-plots]").waitFor();
    };
    let maxError = 0;
    for (const es of [false, true]) {
        await page.goto(new URL(es ? "../learn/es/practicas/" : "../learn/", url).href);
        await page.locator('article a[href*="?lesson=direction-field"]').click();
        await inspector.waitFor();
        const expected = new URL((es ? "../learn/es/laboratorio/" : "") + "?lesson=direction-field", url);
        assert.equal(page.url(), expected.href);
        assert.equal(await panel.getByRole("checkbox", { name: es ? "Mostrar campo de direcciones" :
            "Show direction field" }).isChecked(), true);
        assert.match(await cues.innerText(), es ? /Derivada nula/ : /Zero derivative/);
        const originalCSV = await downloadText(page, csv);
        const gridCSV = await downloadText(page, fieldCSV);
        await toggle.uncheck();
        assert.ok(await inspector.isHidden());
        assert.equal(await canvas.getAttribute("tabindex"), null);
        assert.equal(await downloadText(page, csv), originalCSV);
        await toggle.check();
        await arrowHead(canvas, false);
        await canvas.press("ArrowRight");
        assert.equal(await point.textContent(), "X = 0.25 · Y = 0");
        assert.equal(await derivative.textContent(), "dX/dt = 0 · dY/dt = -0.25");
        await panel.locator("[data-horizontal]").selectOption("2");
        assert.ok(await inspector.isHidden());
        assert.ok(await toggle.isDisabled());
        assert.match(await panel.locator("[data-field-error]").innerText(), es ? /ejes distintos/ : /different axes/);
        await panel.locator("[data-vertical]").selectOption("1");
        await arrowHead(canvas, true);
        assert.equal(await point.textContent(), "Y = 0 · X = 0.25");
        assert.equal(await derivative.textContent(), "dY/dt = -0.25 · dX/dt = 0");
        assert.equal(await downloadText(page, fieldCSV), gridCSV);
        assert.equal(await downloadText(page, csv), originalCSV);
        await canvas.press("Home");
        await panel.locator("[data-field-key=ArrowRight]").click();
        await canvas.press("ArrowDown");
        assert.equal(await point.textContent(), "Y = 0.25 · X = -0.25");
        await usePoint.click();
        assert.ok(await panel.locator("[data-plots]").isHidden());
        assert.ok(await csv.isDisabled());
        assert.equal(await panel.locator("[name=init_X]").inputValue(), "-0.25");
        assert.equal(await panel.locator("[name=init_Y]").inputValue(), "0.25");
        assert.ok(await panel.locator("[name=init_X]").evaluate(el => el === document.activeElement));
        await run();
        assert.equal((await downloadText(page, csv)).split("\n")[1], "0,-0.25,0.25");
        assert.ok(await inspector.isVisible());
        await panel.locator("[data-horizontal]").selectOption("1");
        await panel.locator("[data-vertical]").selectOption("2");

        // Follow the bilingual classroom exercise, including initial-state
        // transfer from the field and the changed frequency.
        await canvas.press("Home");
        for (let k = 0; k < 4; ++k) await canvas.press("ArrowUp");
        await usePoint.click();
        await setting("par_omega", 2);
        await run();
        const trajectory = (await downloadText(page, csv)).trim().split("\n").slice(1);
        assert.equal(trajectory.length, 401);
        assert.equal(trajectory[0], "0,0,1");
        for (const [k, line] of trajectory.entries()) {
            const [t, x, y] = line.split(",").map(Number);
            assert.equal(t, Math.fround(k * .05));
            // RK4 phase error accumulates over 400 steps of size 0.1 in omega*t.
            assert.ok(Math.abs(x - .5 * Math.sin(k * .1)) < .00002);
            assert.ok(Math.abs(y - Math.cos(k * .1)) < .00004);
            assert.ok(Math.abs(4 * x * x + y * y - 1) < .000006);
        }

        await page.addScriptTag({ content: axe });
        for (const scheme of ["default", "slate"]) {
            await setPalette(page, scheme);
            const violations = await panel.evaluate(async el => (await window.axe.run(el, {
                runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            })).violations.map(rule => [rule.id, rule.nodes.map(n => n.target)]));
            assert.deepEqual(violations, [], `${name} field in ${scheme}`);
            // Icon labels can evade automated text-contrast checks.
            const contrast = await panel.locator("[data-field-key=Home]").evaluate(el => {
                const luminance = color => color.match(/\d+/g).slice(0, 3).reduce((y, entry, i) => {
                    const value = Number(entry) / 255;
                    const linear = value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
                    return y + linear * [.2126, .7152, .0722][i];
                }, 0);
                const {color, backgroundColor} = getComputedStyle(el);
                const [a, b] = [color, backgroundColor].map(luminance);
                return (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
            });
            assert.ok(contrast >= 4.5, `Step-button contrast ${contrast} in ${scheme}`);
            const portrait = canvas.locator("..");
            assert.ok(await portrait.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
            const width = (await canvas.boundingBox()).width;
            if (width < 455) {
                assert.match(await panel.locator("[data-field-resolution]").innerText(), /289/);
            }
            await portrait.screenshot({
                path: path.join(artifacts, `${name}-field-${es ? "es" : "en"}-${scheme}.png`),
                // Keep the sticky navigation outside the captured figure.
                style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }",
            });
        }
        await setPalette(page, "default");

        // A single integration step uses fewer stored samples than an RHS work vector.
        await setting("total", .05);
        await setting("dt", .05);
        for (const test of fields) {
            const [label, , parameters] = test;
            if (label !== "harmonic") await model.selectOption(label);
            for (const [key, value] of Object.entries(parameters)) await setting(`par_${key}`, value);
            await run();
            if (label !== "harmonic") assert.ok(!await toggle.isChecked());
            await toggle.check();
            const payload = await downloadText(page, fieldCSV);
            const source = await downloadText(page, panel.locator("[name=ode]"));
            maxError = Math.max(maxError, checkGrid(payload, test));
            for (const [extension, text] of [["csv", payload], ["ode", source]]) {
                const file = path.join(artifacts, `${name}-field-${label}.${extension}`);
                if (es) assert.equal(await fs.readFile(file, "utf8"), text);
                else await fs.writeFile(file, text, "utf8");
            }
            if (label === "pendulum") {
                for (let k = 0; k < 8; ++k) await canvas.press("ArrowRight");
                assert.match(await cues.innerText(), es ? /casi nula/ : /Near-zero/);
            }
        }
        await model.selectOption("harmonic");
        await setting("init_X", 0);
        await run();
        await toggle.check();
        assert.match(await cues.innerText(), es ? /es constante/ : /identical/);
        await setting("init_X", "1e-8");
        await run();
        assert.match(await cues.innerText(), es ? /casi constante/ : /nearly constant/);
        await setting("init_X", 10);
        await run();
        for (let k = 0; k < 8; ++k) await canvas.press("ArrowRight");
        assert.equal(await point.textContent(), "X = 10.5 · Y = 0");
        assert.ok(await usePoint.isDisabled());
        assert.ok(await panel.locator("[data-field-range]").isVisible());
        for (const other of ["lorenz", "henon", "custom"]) {
            await model.selectOption(other);
            if (other === "custom") await setting("source", "x'=y\ny'=-x+t\ninit x=1,y=0\ndone");
            await run();
            assert.ok(await panel.locator("[data-field]").isHidden());
        }
    }
    await page.close();

    const touch = await context.browser().newContext({ hasTouch: true, viewport: { width: 360, height: 800 } });
    try {
        const phone = await touch.newPage();
        await phone.goto(new URL("?lesson=direction-field", url).href);
        const plot = phone.locator("[data-orbit]");
        await plot.waitFor();
        await plot.evaluate(el => el.scrollIntoView({block: "center"}));
        const {x, y, width, height} = await plot.boundingBox();
        const offset = (Math.min(width, height) - 87) / 4;
        await phone.touchscreen.tap(x + 47 + (width - 57) / 2 + offset, y + 10 + (height - 57) / 2 + offset);
        assert.equal(await phone.locator("[data-field-point]").textContent(), "X = 1 · Y = -1");
        await phone.locator("[data-field-key=ArrowUp]").tap();
        assert.equal(await phone.locator("[data-field-point]").textContent(), "X = 1 · Y = -0.75");
    } finally { await touch.close(); }
    assert.deepEqual(errors, []);
    console.log(`${name} checked 5 × 289 field vectors per language. Maximum component error ${maxError}.`);
}

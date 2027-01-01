// Compare the native WASM output to the cooling solution on both translated pages.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { cases, measure, requestFor } from "../../docs/learn/files/methods.mjs";
import { fileSettings, sourceFor } from "../../docs/lab/assets/models.mjs";

const strict = cases(3, 1)[4];
const sample = {
    names: ["T", "X"], columns: [[0, 1, 2, 3, 4], [1, .05, .0025, .0001, .000006]],
    values: { parameters: [["k", 3]] },
    diagnostics: { status: "completed", start_time: 0, requested_end_time: 4, solver_time: 4,
        last_sample_time: 4, output_coordinate: "time", event: 0, poincare_mode: 0, trans: 0,
        nout: 1, samples: 5, method: "cvode", dt: 1, effective_atol: 1e-8, effective_rtol: 1e-8 },
};
assert.ok(measure(sample, strict));
for (const spec of [cases(2, 1)[4], cases(3, 1)[0], cases(3, 1)[3]]) assert.equal(measure(sample, spec), null);
for (const change of [{ status: "event" }, { event: 1 }, { solver_time: 3 }, { samples: 4 },
    { effective_atol: .001 }, { effective_rtol: .001 }, { nout: 2 }, { dt: .5 }]) {
    assert.equal(measure({ ...sample, diagnostics: { ...sample.diagnostics, ...change } }, strict), null);
}
for (const [col, i, value] of [[0, 2, 1], [1, 2, NaN], [1, 2, null], [1, 0, .9]]) {
    const bad = structuredClone(sample);
    bad.columns[col][i] = value;
    assert.equal(measure(bad, strict), null);
}
for (const k of [1, 2, 3]) for (const spec of cases(k, .0625)) {
    const inputs = requestFor(spec);
    const model = sourceFor(inputs);
    assert.ok(model.includes("par k=" + k + "\nx'=-k*x\ninit x=1\n"));
    const settings = fileSettings({ ...inputs, source: model });
    assert.equal(Number(settings.dt), spec.dt);
    assert.equal(settings.method, spec.method);
}

async function download(page, link, name) {
    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    assert.equal(file.suggestedFilename(), name);
    return (await fs.readFile(await file.path(), "utf8")).replaceAll("\r\n", "\n");
}

function checkCsv(csv, h) {
    const [header, ...rows] = csv.trim().split("\n");
    assert.equal(header, "method,k,dt,rtol,atol,t,x,exact,abs_error,common_time");
    let index = 0;
    const final = [], maxima = [];
    for (const [dt, tol] of [[h], [h / 2], [h / 4], [h, 1e-3], [h, 1e-8]]) {
        let max = 0;
        for (let t = 0; t <= 4; t += dt) {
            const row = rows[index++].split(",");
            assert.deepEqual(row.slice(0, 6), [tol ? "cvode" : "rungekutta", "3", String(dt),
                tol ? String(tol) : "", tol ? String(tol) : "", String(t)]);
            const x = Number(row[6]), exact = Math.exp(-3 * t);
            assert.ok(Number.isFinite(x));
            // Browser and Node libm implementations can differ by one ulp.
            assert.ok(Math.abs(Number(row[7]) - exact) < 1e-15);
            assert.ok(Math.abs(Number(row[8]) - Math.abs(x - exact)) < 1e-15);
            assert.equal(row[9], Number.isInteger(t) ? "1" : "0");
            if (Number.isInteger(t)) max = Math.max(max, Math.abs(x - exact));
            if (t === 4) final.push(x);
        }
        maxima.push(max);
    }
    assert.equal(rows.length, index);
    if (h === 1) {
        assert.equal(final[0], 1.375 ** 4);
        assert.ok(final[3] < 0 && Math.abs(final[3]) < .001);
        assert.ok(Math.abs(final[4] - Math.exp(-12)) < 1e-8);
    } else {
        for (const [i, expected] of [7.43842e-4, 3.36975e-5, 1.79782e-6].entries()) {
            assert.ok(Math.abs(maxima[i] - expected) < 1e-9);
        }
    }
    return maxima;
}

export async function checkMethods(browser, home) {
    const route = es => new URL(es ? "learn/es/metodos/" : "learn/methods/", home);
    for (const es of [false, true]) {
        const viewport = es ? { width: 320, height: 800 } : { width: 1280, height: 900 };
        const page = await browser.newPage({ viewport, hasTouch: es, colorScheme: es ? "dark" : "light" });
        page.setDefaultTimeout(20000);
        const box = page.locator("[data-methods]");
        const status = box.getByRole("status");
        const run = box.getByRole("button");
        const csv = box.locator("[data-csv]"), model = box.locator("[data-model]");
        const step = box.locator('[name="h"]'), sample = box.getByRole("slider");
        try {
            await page.goto(route(es).href + "?k=2&h=0.25&h=1");
            await box.waitFor();
            assert.match(await status.innerText(), es ? /no válido/ : /Invalid/);
            assert.equal(await box.locator('[name="k"]').inputValue(), "3");
            assert.equal(await step.inputValue(), "1");
            await run.evaluate(b => { b.click(); b.click(); });
            assert.match(await status.innerText(), es ? /cancelada/ : /cancelled/);
            for (const h of [1, .25]) {
                if (h !== 1) await step.selectOption(String(h));
                for (const link of [model, csv]) {
                    assert.ok(await link.isHidden());
                    assert.equal(await link.getAttribute("href"), null);
                }
                if (es) await run.tap();
                else await run.press("Enter");
                await status.filter({ hasText: /finished|terminaron|incompleta|Incomplete/ }).waitFor();
                assert.match(await status.innerText(), h === 1 ? /increases|aumenta/ : /decreases|reduce/);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
                assert.equal(await box.locator("tbody tr").count(), 5);
                const maxima = checkCsv(await download(page, csv, "methods.csv"), h);
                const ratio = maxima[1] / maxima[2];
                const summary = (await box.locator("[data-ratio]").innerText()).replaceAll(",", ".");
                assert.ok(summary.includes(ratio.toFixed(2)) && summary.includes(Math.log2(ratio).toFixed(2)));
                await sample.press("Home");
                await sample.press("ArrowRight");
                const point = await sample.getAttribute("aria-valuetext");
                assert.ok(point.startsWith("t = " + String(h).replace(".", es ? "," : ".")));
                if (h === 1) assert.match(point, es ? /1,375e\+0/ : /1\.375e\+0/);
                await box.locator('[name="curve"]').selectOption({ index: 4 });
                const text = await download(page, model, "methods.ode");
                assert.ok(text.includes("@ tol=1e-8,atol=1e-8\n@ total=4,dt=" + h + ",meth=cvode,"));
            }
            await page.locator(".xl-language a[hreflang]").press("Enter");
            await page.waitForURL(u => u.pathname === route(!es).pathname);
            await box.waitFor();
            assert.equal(await step.inputValue(), "0.25");
            assert.equal(new URL(page.url()).hash, "#experiment");
            assert.ok(await csv.isHidden());
        } finally {
            await page.close();
        }
    }
}

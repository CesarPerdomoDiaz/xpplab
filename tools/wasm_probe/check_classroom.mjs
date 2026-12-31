// Follow a model from the bilingual landing page through the editor to the CSV.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { readSettings } from "../../docs/lab/assets/classroom.mjs";
import { pitchfork, spring } from "../../docs/learn/files/classroom.mjs";

for (const query of ["a=1.05", "a=0.03", "start=NaN", "time=-1", "a=.1%0Adone", "a=1&a=1"]) {
    assert.equal(readSettings("pitchfork", new URLSearchParams(query)), null);
}
assert.equal(readSettings("damping", new URLSearchParams("zeta=2.05")), null);

// The damped spring cannot gain energy. Test every accessible time and damping ratio.
for (let i = 0; i <= 40; ++i) {
    const zeta = i / 20;
    let energy = 1;
    for (let k = 0; k <= 48; ++k) {
        const t = k / 4, [x, v] = spring(zeta, t);
        const next = x * x + v * v;
        assert.ok(next <= energy + 1e-14);
        if (!zeta) assert.ok(Math.abs(next - 1) < 1e-14);
        if (zeta >= 1) assert.ok(x > 0 && v <= 0);
        if (zeta === 1) assert.equal(x, (1 + t) * Math.exp(-t));
        energy = next;
    }
}
// The positive flow stays between its initial state and its limiting root.
for (let i = -20; i <= 20; ++i) {
    const a = i / 20, limit = Math.sqrt(Math.max(a, 0));
    for (let j = 0; j <= 20; ++j) {
        const start = j / 20;
        let old = start;
        for (let k = 0; k <= 48; ++k) {
            const t = k / 4, x = pitchfork(a, start, t);
            assert.ok(x >= 0 && x === -pitchfork(a, -start, t));
            if (start === 0) assert.equal(x, 0);
            else assert.ok(x >= Math.min(old, limit) - 1e-14 && x <= Math.max(old, limit) + 1e-14);
            old = x;
        }
    }
}

async function download(page, control, name) {
    const [file] = await Promise.all([page.waitForEvent("download"), control.press("Enter")]);
    assert.equal(file.suggestedFilename(), name);
    return fs.readFile(await file.path(), "utf8");
}

async function checkRun(page, exact) {
    const lab = page.locator("#xpplab-browser");
    await lab.locator("[data-status]").filter({ hasText: /769 (samples|muestras)/ }).waitFor();
    const csv = await download(page, lab.locator('[name="csv"]'), "custom.csv");
    const [, ...rows] = csv.trim().split(/\r?\n/);
    assert.equal(rows.length, 769);
    for (const [i, line] of rows.entries()) {
        const [t, ...actual] = line.split(",").map(Number);
        assert.equal(t, i / 64);
        const expected = exact(t);
        assert.equal(actual.length, expected.length);
        // Includes native float storage and the integration error at dt = 1/64.
        for (const [j, value] of actual.entries()) assert.ok(Math.abs(value - expected[j]) < 1e-6, line);
    }
}

export async function checkClassroom(browser, home) {
    for (const es of [false, true]) {
        const viewport = es ? { width: 360, height: 800 } : { width: 1366, height: 900 };
        for (const lesson of ["damping", "pitchfork"]) {
            const damping = lesson === "damping";
            const page = await browser.newPage({ viewport, hasTouch: es, reducedMotion: "reduce" });
            page.setDefaultTimeout(15000);
            try {
                const exercise = page.locator("[data-activity]");
                const field = name => exercise.locator('[name="' + name + '"]');
                const language = page.locator(".xl-language a[hreflang]");
                const route = spanish => new URL(spanish ? "learn/es/" +
                    (damping ? "amortiguamiento/" : "horquilla/") : "learn/" + lesson + "/", home);
                await page.goto(new URL(es ? "learn/es/" : "", home).href);
                const link = page.locator(".xl-experiments a").nth(damping ? 0 : 1);
                if (es) await link.tap();
                else await link.press("Enter");
                await page.waitForURL(route(es).href);
                await exercise.waitFor();
                assert.equal(await exercise.getByRole("img").count(), 2);
                assert.equal(await exercise.getByRole("slider").count(), damping ? 2 : 3);
                const readout = exercise.getByRole("status");
                const code = page.getByRole("article").locator("pre code");
                const model = () => download(page, exercise.locator("[data-source]"), lesson + ".ode");
                assert.equal((await model()).trim(), (await code.innerText()).trim());
                assert.match(await readout.innerText(), damping ? /1[.,]88/ : /0[.,]98380/);
                await field("time").press("ArrowRight");
                assert.equal(Number(await field("time").inputValue()), 4.25);
                if (damping) {
                    await field("zeta").fill("2");
                    assert.match(await readout.innerText(), es ? /sobreamortiguado/ : /Overdamped/);
                    await field("zeta").fill("1");
                } else {
                    await field("start").fill("0");
                    assert.match(await readout.innerText(), es ? /inestable/ : /unstable/);
                    await field("start").fill("-0.1");
                    await field("a").fill("0");
                }
                const source = await model();
                const bookmark = new URL(page.url());
                assert.equal(bookmark.hash, "#experiment");
                assert.equal(bookmark.searchParams.get("time"), "4.25");
                await page.reload();
                await exercise.waitFor();
                assert.equal(await model(), source);
                const switchTo = new URL(await language.evaluate(a => a.href));
                assert.equal(switchTo.pathname, route(!es).pathname);
                assert.equal(switchTo.searchParams.get("time"), "4.25");
                await language.press("Enter");
                await page.waitForURL(switchTo.href);
                await exercise.waitFor();
                assert.equal(await model(), source);
                assert.match(await readout.innerText(), damping ? /0[.,]07489/ : /-0[.,]09600/);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
                await exercise.locator("[data-run]").press("Enter");
                const editor = page.locator("#xpplab-browser [name=source]");
                await checkRun(page, damping ? t => [(1 + t) * Math.exp(-t), -t * Math.exp(-t)]
                    : t => [-0.1 / Math.sqrt(1 + .02 * t)]);
                assert.equal((await editor.inputValue()).trim(), source.trim());
                const labPair = new URL(await language.evaluate(a => a.href));
                assert.equal(labPair.searchParams.get("lesson"), lesson);
                for (const [k, v] of bookmark.searchParams) assert.equal(labPair.searchParams.get(k), v);
                // Repeat the independent challenge directly in the editor.
                await editor.fill(damping ? source.replace("v=0", "v=-2") : source.replace("a=0.00", "a=1.00"));
                await page.locator('#xpplab-browser button[type="submit"]').press("Enter");
                await checkRun(page, damping ? t => [(1 - t) * Math.exp(-t), (t - 2) * Math.exp(-t)]
                    : t => [-1 / Math.sqrt(1 + 99 * Math.exp(-2 * t))]);
                const back = page.locator('[data-return="' + lesson + '"]');
                assert.equal(await back.evaluate(a => a.href), switchTo.href + "#experiment");
                assert.equal(await page.locator("[data-compare-time]").innerText(), es ? "4.25" : "4,25");
                await back.press("Enter");
                await page.waitForURL(switchTo.href + "#experiment");
                assert.equal(await model(), source);
                await exercise.locator("[data-reset]").press("Enter");
                assert.equal(await field("time").inputValue(), "4");
                assert.equal((await model()).trim(), (await code.innerText()).trim());
                await page.goto(route(es).href + "?time=-1");
                await exercise.waitFor();
                assert.match(await readout.innerText(), es ? /no válido/ : /Invalid link/);
                assert.equal((await model()).trim(), (await code.innerText()).trim());
            } finally { await page.close(); }
        }
    }
    console.log("Verified damping and pitchfork lessons in both languages, model transfers and 8 × 769 samples.");
}

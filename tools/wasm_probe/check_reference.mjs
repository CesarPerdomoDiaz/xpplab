// Verify the reference as served, including the files a reader actually downloads.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [base, modules] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");

for (const [engine, options] of [[chromium, { channel: "chrome" }], [firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ reducedMotion: "reduce", colorScheme: "light" });
        const go = slug => page.goto(new URL("reference/" + slug + "/", base).href);
        async function download(label, index = 0) {
            const link = page.getByRole("link", { name: label, exact: true }).nth(index);
            const ready = page.waitForEvent("download");
            await link.click();
            const file = await ready;
            return fs.readFile(await file.path(), "utf8");
        }
        await go("run");
        const tabs = page.locator("article .tabbed-set").nth(1);
        for (const [label, expected] of [["In the app", "Open the Morris-Lecar model"],
                                         ["Command", "run"], ["Python", "sol = m.run()"]]) {
            await tabs.locator("label").getByText(label, { exact: true }).click();
            assert((await tabs.locator(".tabbed-block:visible").innerText()).includes(expected));
        }
        const targets = await page.locator("article button[data-clipboard-target]").evaluateAll(buttons =>
            buttons.map(button => document.querySelector(button.dataset.clipboardTarget) === button.closest("pre").querySelector("code")));
        assert(targets.length >= 5 && targets.every(Boolean), "each copy button targets its own snippet");
        const book = JSON.parse(await download("Download the worked examples as a notebook"));
        assert.equal(book.cells.filter(c => c.cell_type === "code").length, 3);
        const trace = (await download("Download the full computed series (CSV)")).trim().split(/\r?\n/);
        assert.equal(trace[0], "T,V,W");
        assert.equal(trace.length, 602);
        assert(Math.abs(Number(trace.at(-1).split(",")[1]) + .3825) < 1e-4);
        await go("bvp");
        for (const [scheme, expected] of [["dark", "slate"], ["light", "default"]]) {
            await page.locator('form[data-md-component="palette"] label:visible').click();
            await page.waitForFunction(value => document.body.dataset.mdColorScheme === value, expected);
            const images = page.locator("article img[alt^='Cable voltage']:visible");
            assert.equal(await images.count(), 2);
            assert((await images.first().getAttribute("src")).endsWith(scheme + ".png#only-" + scheme));
        }
        for (let i = 0; i < 2; i++) {
            const lines = (await download("Download the full computed series (CSV)", i)).trim().split(/\r?\n/);
            assert.equal(lines.shift(), "x,V,V_exact,VX");
            assert.equal(lines.length, 101);
            const data = lines.map(line => line.split(",").map(Number));
            const norm = i ? Math.cosh(1) : Math.sinh(1);
            for (const [x,v,analytic] of data) {
                const exact = (i ? Math.cosh(1-x) : Math.sinh(1-x)) / norm;
                assert(Math.abs(v-exact) < 2e-7 && Math.abs(analytic-exact) < 2e-7);
            }
        }
        await go("auto-steady");
        const folds = await download("Download the displayed table (CSV)", 1);
        assert(folds.includes("2,LP,-0.3849,0.5774"));
        assert.equal(await download("Download this model"), "x'=a*x+b-x^3\npar b=1,a=1\ndone\n");
        await go("lqr");
        assert((await download("Download classics/pendulum.ode")).includes("sin("));
        await go("phase");
        assert((await page.getByRole("row", { name: /Asymptotic phase \(cycles\)/ }).innerText()).includes("0.1346"));
        await go("toolbox");
        assert((await download("Download the example input (oscillator.ode)")).includes("v'=-4*x"));
        assert((await download("Download these results (CSV)")).includes("3.14159"));
        await go("figure");
        const plot = page.getByRole("img", { name: "Exported voltage trace and phase portrait" });
        assert(await plot.evaluate(img => img.complete && img.naturalWidth === 2031));
        await go("theme");
        assert((await page.locator("article").innerText()).includes("no numerical export"));
        assert.equal(await page.locator("article a[href$='.csv'], article a[href$='.ipynb']").count(), 0);
    } finally {
        await browser.close();
    }
}
console.log("Command-reference routes and downloads passed in Chrome and Firefox.");

// Verify the reference as served, including the files a reader actually downloads.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [base, modules] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");

// Compare each served route to its authored command page. Two independent
// commands may add the same number of examples and model downloads.
const referenceDirectory = new URL("../../docs/reference/", import.meta.url);
const expected = {};
for (const file of await fs.readdir(referenceDirectory)) {
    if (!file.endsWith(".md")) continue;
    const markdown = await fs.readFile(new URL(file, referenceDirectory), "utf8");
    const section = markdown.split(/^## Examples\s*$/m)[1]?.split(/^## /m)[0];
    if (section === undefined) continue;
    const command = file.slice(0, -3);
    expected[command] = {
        examples: section.match(/^### .+$/gm)?.length || 1,
        model: !["kinescope-clear", "python"].includes(command),
    };
}
assert(Object.keys(expected).length > 0, "missing authored command references");

for (const [engine, options] of [[chromium, { channel: "chrome" }], [firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ reducedMotion: "reduce", colorScheme: "light" });
        const go = slug => page.goto(new URL("reference/" + slug + "/", base).href);
        await go("reference");
        const coverage = await page.locator("article").evaluate(async article => {
            const urls = new Set([...article.querySelectorAll("a[href]")].map(a => new URL(a.href))
                .filter(u => u.origin === location.origin && /\/reference\/[\w-]+\/$/.test(u.pathname) && u.pathname !== location.pathname)
                .map(u => u.pathname));
            const commands = {};
            for (const url of urls) {
                const response = await fetch(url);
                if (!response.ok) throw new Error(url + " returned " + response.status);
                const doc = new DOMParser().parseFromString(await response.text(), "text/html");
                const heading = doc.querySelector("article h2#examples");
                const download = doc.querySelector("article a[download][href$='.ipynb']");
                if (!heading || !download) throw new Error("Missing examples or notebook at " + url);
                const model = Boolean(doc.querySelector("article a[download][href$='.ode']"));
                if (!model && !doc.querySelector("article").textContent.includes("requires no model file")) {
                    throw new Error("Missing model resource at " + url);
                }
                let groups = 0, titles = 0;
                for (let e = heading.nextElementSibling; e && e.tagName !== "H2"; e = e.nextElementSibling) {
                    if (e.tagName === "H3") {
                        if (titles && !groups) throw new Error("Missing example tabs before " + e.textContent + " at " + url);
                        groups = 0; titles++;
                    }
                    if (e.matches(".tabbed-set")) {
                        const labels = [...e.querySelectorAll(".tabbed-labels label")].map(label => label.textContent);
                        if (labels.join("|") !== "In the app|Command|Python") throw new Error("Wrong routes at " + url);
                        groups++;
                    }
                }
                if (!groups) throw new Error("Missing final example tabs at " + url);
                const command = url.split("/").filter(Boolean).pop();
                commands[command] = { examples: titles || 1, model };
            }
            return commands;
        });
        assert.deepEqual(coverage, expected);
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
        const lecar = await download("Download lecar.ode");
        const trace = (await download("Download the full computed series (CSV)")).trim().split(/\r?\n/);
        assert.equal(trace[0], "T,V,W");
        assert.equal(trace.length, 602);
        assert(Math.abs(Number(trace.at(-1).split(",")[1]) + .3825) < 1e-4);
        for (const [slug, filename] of [["new", "new-template.ode"], ["save", "fhn.ode"]]) {
            await go(slug);
            const notebook = JSON.parse(await download("Download the worked examples as a notebook"));
            const cell = notebook.cells.find(c => c.cell_type === "code" && c.source.includes('"""'));
            const source = cell.source.split('"""')[1];
            assert(source.trimEnd().endsWith("\ndone"));
            assert.equal(await download(`Download the example template (${filename})`), source);
        }
        await go("quit");
        assert.equal(await download("Download lecar.ode"), lecar);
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
        await go("study");
        assert.equal(await download("Download the example template (constant-slope.ode)"),
            "par k=0\nx'=k\n@ total=2,dt=.125\ndone\n");
        await go("lqr");
        assert((await download("Download classics/pendulum.ode")).includes("sin("));
        await go("phase");
        assert((await page.getByRole("row", { name: /Asymptotic phase \(cycles\)/ }).innerText()).includes("0.1346"));
        await go("toolbox");
        assert((await download("Download the example input (oscillator.ode)")).includes("v'=-4*x"));
        assert((await download("Download these results (CSV)")).includes("3.14159"));
        await go("lyap_spectrum");
        const qr = JSON.parse(await download("Download the worked examples as a notebook"));
        assert(qr.cells.some(c => c.cell_type === "code" && c.source.includes("m.lyapunov_spectrum(")));
        assert((await download("Download these results (CSV)")).includes("-13.6667"));
        await go("figure");
        const plot = page.getByRole("img", { name: "Exported voltage trace and phase portrait" });
        assert(await plot.evaluate(img => img.complete && img.naturalWidth === 2031));
        await go("theme");
        assert((await page.locator("article").innerText()).includes("no numerical export"));
        assert.equal(await page.locator("article a[href$='.csv']").count(), 0);
        const theme = JSON.parse(await download("Download the worked examples as a notebook"));
        assert(theme.cells.some(c => c.cell_type === "code" && c.source.includes("app.command('theme light')")));
    } finally {
        await browser.close();
    }
}
console.log("Command-reference routes and downloads passed in Chrome and Firefox.");

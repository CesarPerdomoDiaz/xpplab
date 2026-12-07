import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [url, modules] = process.argv.slice(2);
const { chromium, firefox } = createRequire(path.resolve(modules, "package.json"))("playwright");
const classics = (await fs.readdir(new URL("../../examples/classics/", import.meta.url)))
    .filter(name => name.endsWith(".ode")).sort();

async function download(page, filename) {
    const link = page.locator(`article a[download="${filename}"]`);
    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    assert.equal(file.suggestedFilename(), filename);
    return fs.readFile(await file.path(), "utf8");
}

async function checkCopyTargets(page, expected) {
    const buttons = page.locator("article .tabbed-block button[data-clipboard-target]");
    await buttons.first().waitFor({ state: "attached" });
    assert.equal(await buttons.count(), expected);
    const misdirected = await buttons.evaluateAll(items => items.filter(button => {
        const selected = document.querySelectorAll(button.dataset.clipboardTarget);
        return selected.length !== 1 || selected[0] !== button.closest("pre").querySelector("code");
    }).map(button => button.dataset.clipboardTarget));
    assert.deepEqual(misdirected, []);
}

for (const [name, engine, options] of [["Chrome", chromium, { channel: "chrome" }], ["Firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ acceptDownloads: true });
        await page.route("**/mathjax@*/es5/*", route => route.abort());
        await page.goto(url, { waitUntil: "domcontentloaded" });
        const notebooks = page.locator("article a[download$='.ipynb']");
        const modelNames = await page.locator("article a[download$='.ode']").evaluateAll(links =>
            links.map(link => link.download).sort());
        assert.deepEqual(modelNames, classics);
        assert.deepEqual(await notebooks.evaluateAll(links => links.map(link => link.download).sort()),
            classics.map(name => name.replace(/\.ode$/, ".ipynb")));
        const workflows = page.locator("article details").filter({ hasText: "Run the model and export a trajectory" });
        assert.equal(await workflows.count(), classics.length);
        await checkCopyTargets(page, 2 * classics.length);
        await workflows.first().locator("summary").click();
        await workflows.first().locator(".tabbed-labels label").filter({ hasText: "Command" }).click();
        await workflows.first().locator(".tabbed-block:visible").filter({ hasText: "export lorenz.csv" }).waitFor();
        for (const [scheme, visible, hidden] of [["default", "light", "dark"], ["slate", "dark", "light"]]) {
            await page.locator("body").evaluate((body, scheme) =>
                body.setAttribute("data-md-color-scheme", scheme), scheme);
            const images = page.locator(`article img[src$='#only-${visible}']`);
            await images.evaluateAll(items => Promise.all(items.map(img => img.decode())));
            // Both the card and the full-size figure follow Material's manual theme switch.
            assert.equal(await images.filter({ visible: true }).count(), 2 * classics.length);
            assert.equal(await page.locator(`article img[src$='#only-${hidden}']:visible`).count(), 0);
        }
        for (const model of ["lorenz", "hindmarsh_rose", "selkov"]) {
            const normalize = text => text.replace(/\r\n/g, "\n").trim();
            const ode = normalize(await download(page, model + ".ode"));
            const source = await fs.readFile(new URL(`../../examples/classics/${model}.ode`, import.meta.url), "utf8");
            assert.equal(ode, normalize(source));
            const notebook = JSON.parse(await download(page, model + ".ipynb"));
            assert.ok(notebook.cells.some(cell => cell.source.join("").includes(ode)));
        }
        await page.goto(new URL("xppaut/", url).href, { waitUntil: "domcontentloaded" });
        const originals = page.locator("article a[download$='.ode']");
        assert.equal(await originals.count(), 141);
        const cards = page.locator("#xppaut-gallery > ul > li");
        assert.equal(await cards.locator("a[download$='.ipynb']").count(), 141);
        assert.equal(await cards.locator("details").filter({ hasText: "Run this original model" }).count(), 141);
        await checkCopyTargets(page, 282);
        for (const [scheme, visible, hidden] of [["default", "light", "dark"], ["slate", "dark", "light"]]) {
            await page.locator("body").evaluate((body, scheme) =>
                body.setAttribute("data-md-color-scheme", scheme), scheme);
            const images = cards.locator(`img[src$='#only-${visible}']`);
            await images.evaluateAll(items => Promise.all(items.map(img => img.decode())));
            assert.equal(await images.filter({ visible: true }).count(), 141);
            assert.equal(await cards.locator(`img[src$='#only-${hidden}']:visible`).count(), 0);
        }
        const dae = cards.filter({ has: page.locator('[download="dae_ex3.ode"]') });
        await dae.locator("summary").click();
        await dae.locator(".tabbed-labels label").filter({ hasText: "Command" }).click();
        await dae.locator(".tabbed-block:visible").filter({ hasText: 'xpplab-batch "dae_ex3.ode"' }).waitFor();
        assert.equal(await dae.locator(".tabbed-block:visible button[data-clipboard-target]").count(), 1);
        await dae.locator(".tabbed-labels label").filter({ hasText: "Python" }).click();
        await dae.locator(".tabbed-block:visible").filter({ hasText: "model.last_run()" }).waitFor();
        const daeSource = (await download(page, "dae_ex3.ode")).replace(/\r\n/g, "\n").trim();
        const daeNotebook = JSON.parse(await download(page, "dae_ex3.ipynb"));
        assert.ok(daeNotebook.cells.some(cell => cell.source.join("").includes(daeSource)));
        const wrongFilenames = await cards.locator("a[download]").evaluateAll(links => links.filter(link =>
            decodeURIComponent(new URL(link.href).pathname.split("/").pop()) !== link.download).map(link => link.href));
        assert.deepEqual(wrongFilenames, []);
        const longName = "lecar (Dan Dougherty's conflicted copy 2017-01-01)";
        assert.ok((await download(page, longName + ".ode")).length > 100);
        assert.equal(JSON.parse(await download(page, longName + ".ipynb")).nbformat, 4);
        const external = cards.filter({ hasText: "This model declares an external XPPAUT callback." });
        assert.equal(await external.count(), 12);
        const diagnosed = await cards.filter({ hasText: "Completed." }).count() > 0;
        for (const [model, label, solverTime, coverage] of [
            ["dae_ex3", "Solver failed.", "0.5", "10 finite samples from t = 0 through t = 0.45"],
            ["cable", "Stopped at a bound.", "5.3", "106 finite samples from t = 0 through t = 5.25"],
            ["gausvolt", "Stopped at a bound.", "8.35", "167 finite samples from t = 0 through t = 8.3"],
            ["lecwave", "Stopped at a bound.", "10.6", "212 finite samples from t = 0 through t = 10.55"],
            ["lin", "Stopped at a bound.", "3.95", "79 finite samples from t = 0 through t = 3.9"],
        ]) {
            const card = cards.filter({ has: page.locator(`[download="${model}.ode"]`) });
            assert.equal(await card.locator(`[id="${model}"]`).count(), 1);
            assert.equal(await card.getByRole("img").count(), 1);
            const text = await card.innerText();
            assert.ok(text.includes(coverage), `${model}: ${text}`);
            if (diagnosed) {
                assert.ok(text.includes(label) && text.includes(`Solver t = ${solverTime}, requested t = 20.`), text);
            } else if (text.includes("Integration incomplete at t=")) {
                // API 27 supplies the stop in the engine message, before structured diagnostics.
                const failed = model === "dae_ex3";
                const status = failed ? "Solver failed." : "Stopped early.";
                const cause = failed ? "solver or delay evaluation failed. Maximum iterates exceeded for dae." : "out of bounds.";
                assert.ok(text.includes(status) && text.includes(`Integration incomplete at t=${solverTime}:`)
                    && text.includes(cause), text);
            } else {
                assert.ok(text.includes("Solver status unavailable.") || text.includes("Stopped early."), text);
            }
        }
        if (diagnosed) {
            const event = cards.filter({ has: page.locator('[download="lorknead.ode"]') });
            assert.match(await event.innerText(), /Stopped at event 2\..*one finite sample at t = 19\.90596/s);
            for (const model of ["logbif", "nf3"]) {
                const range = cards.filter({ has: page.locator(`[download="${model}.ode"]`) });
                assert.match(await range.innerText(), /Solver status unavailable\..*finite samples/s);
            }
        }
        assert.ok((await download(page, "lecar.ode")).toLowerCase().includes("done"));
        console.log(`${name} verified ${classics.length} classic and 141 upstream notebook/model links, workflows and both palettes`);
    } finally {
        await browser.close();
    }
}

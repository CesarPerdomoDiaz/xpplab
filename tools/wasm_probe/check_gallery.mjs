import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [url, modules] = process.argv.slice(2);
const { chromium, firefox } = createRequire(path.resolve(modules, "package.json"))("playwright");

async function download(page, filename) {
    const link = page.locator(`article a[download="${filename}"]`);
    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    assert.equal(file.suggestedFilename(), filename);
    return fs.readFile(await file.path(), "utf8");
}

for (const [name, engine, options] of [["Chrome", chromium, { channel: "chrome" }], ["Firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ acceptDownloads: true });
        await page.route("**/mathjax@*/es5/*", route => route.abort());
        await page.goto(url, { waitUntil: "domcontentloaded" });
        const notebooks = page.locator("article a[download$='.ipynb']");
        assert.equal(await notebooks.count(), 23);
        assert.equal(await page.locator("article a[download$='.ode']").count(), 23);
        const workflows = page.locator("article details").filter({ hasText: "Run the model and export a trajectory" });
        assert.equal(await workflows.count(), 23);
        await workflows.first().locator("summary").click();
        await workflows.first().locator(".tabbed-labels label").filter({ hasText: "Command" }).click();
        await workflows.first().locator(".tabbed-block:visible").filter({ hasText: "export lorenz.csv" }).waitFor();
        for (const [scheme, visible, hidden] of [["default", "light", "dark"], ["slate", "dark", "light"]]) {
            await page.locator("body").evaluate((body, scheme) =>
                body.setAttribute("data-md-color-scheme", scheme), scheme);
            const images = page.locator(`article img[src$='#only-${visible}']:visible`);
            // Both the card and the full-size figure follow Material's manual theme switch.
            assert.equal(await images.count(), 46);
            assert.equal(await page.locator(`article img[src$='#only-${hidden}']:visible`).count(), 0);
            await images.evaluateAll(images => Promise.all(images.map(image => image.decode())));
        }
        const ode = await download(page, "lorenz.ode");
        const notebook = JSON.parse(await download(page, "lorenz.ipynb"));
        assert.ok(ode.includes("x'="));
        assert.ok(notebook.cells.some(cell => cell.source.join("").includes(ode.trim().replace(/\r\n/g, "\n"))));
        await page.goto(new URL("xppaut/", url).href, { waitUntil: "domcontentloaded" });
        const originals = page.locator("article a[download$='.ode']");
        assert.ok(await originals.count() > 100);
        assert.ok((await download(page, "lecar.ode")).toLowerCase().includes("done"));
        console.log(`${name} verified 23 notebook links, both plot palettes and local XPPAUT model downloads`);
    } finally {
        await browser.close();
    }
}

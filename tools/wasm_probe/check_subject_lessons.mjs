// Exercise the downloadable comparisons in the generated Learn by example pages.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
import { checkNotebookTranslation } from "./check_notebook_translation.mjs";

const [site, modules] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const subjects = ["neuroscience", "ecology", "genes", "chemistry", "mechanics",
    "control", "phase", "kite", "pendulum-builder"];

// Static hosts can serve the models as text and the notebooks as JSON.
// A learner pressing Enter should keep the lesson open in both cases.
async function checkLessonDownloads(page, notebooks) {
    await page.route(/\.(ode|ipynb)$/, async route => {
        const response = await route.fetch();
        const contentType = route.request().url().endsWith(".ode") ? "text/plain" : "application/json";
        await route.fulfill({ response, contentType });
    });
    const article = page.getByRole("article");
    async function download(filename) {
        const url = page.url();
        // The separate video library card for the budworm has its own links.
        const link = article.locator('a[download="' + filename + '"]:not(.xl-companion a)');
        const name = await link.innerText();
        assert.equal(await article.getByRole("link", { name, exact: true }).count(), 1, name);
        assert.equal(path.basename(await link.getAttribute("href")), filename);
        const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
        assert.equal(file.suggestedFilename(), filename);
        assert.equal(page.url(), url);
        return (await fs.readFile(await file.path(), "utf8")).replace(/\r\n/g, "\n").trim();
    }
    await page.goto(new URL("learn/ecology/", site).href, { waitUntil: "domcontentloaded" });
    const budworm = await download("budworm.ode");
    notebooks.set("budworm.ipynb", await download("budworm.ipynb"));

    await page.goto(new URL("learn/es/practicas/", site).href, { waitUntil: "domcontentloaded" });
    const index = page.url();
    const cobweb = JSON.parse(await download("05_map_cobweb.ipynb"));
    assert.ok(cobweb.cells.some(c => c.cell_type === "code" && c.source.join("").includes("logistic_map.ode")));
    for (const [label, models] of [["Ecología", ["fish", "lv", "rm", "comp", "budworm"]],
        ["Neurociencia", ["leak", "theta", "fhn"]]]) {
        await article.getByRole("link", { name: label, exact: true }).press("Enter");
        await article.getByRole("heading", { name: new RegExp(label), level: 1 }).waitFor();
        const examples = await article.locator("pre code").allTextContents();
        for (const model of models) {
            const source = await download(model + ".ode");
            assert.match(source, /^\s*done\s*$/im);
            const raw = await download(model + ".ipynb");
            const filename = model + ".ipynb";
            checkNotebookTranslation(notebooks.get(filename), raw, filename);
            if (model === "budworm") assert.equal(source, budworm);
            else assert.ok(examples.some(code => code.trim() === source), model);
            const notebook = JSON.parse(raw);
            assert.ok(notebook.cells.some(c => c.cell_type === "code" && c.source.join("").includes(source)), model);
        }
        await page.goto(index, { waitUntil: "domcontentloaded" });
    }
}

for (const [name, engine, options] of [["Chrome", chromium, { channel: "chrome" }], ["Firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
        const models = new Set(), notebooks = new Map();
        for (const subject of subjects) {
            await page.goto(new URL("learn/" + subject + "/", site).href, { waitUntil: "domcontentloaded" });
            for (const exercise of await page.locator("article details.subject-comparison").all()) {
                await exercise.locator("summary").click();
                const model = await exercise.getAttribute("data-model");
                assert.ok(!models.has(model));
                models.add(model);
                for (const [tab, signature] of [["Command", "export second.csv"], ["Python", "model.run(**changes)"],
                    ["In the app", "Workspace >"]]) {
                    await exercise.locator(".tabbed-labels label").filter({ hasText: tab }).click();
                    const active = exercise.locator(".tabbed-block:visible").filter({ hasText: signature });
                    await active.waitFor();
                    if (tab !== "In the app") {
                        const buttons = active.locator("[data-clipboard-target]");
                        assert.ok(await buttons.count());
                        for (const button of await buttons.all()) {
                            assert.ok(await button.evaluate(item => {
                                const target = document.querySelectorAll(item.dataset.clipboardTarget);
                                return target.length === 1 && target[0] === item.closest("pre").querySelector("code");
                            }), model + " " + tab + " copy target");
                        }
                    }
                }
                assert.equal(await exercise.locator("tbody tr").count(), 2);
                for (const link of await exercise.locator("a[download]").all()) {
                    const filename = await link.getAttribute("download");
                    const response = await page.request.get(await link.evaluate(a => a.href));
                    assert.equal(response.status(), 200);
                    if (filename.endsWith(".ipynb")) {
                        assert.ok((await response.json()).cells.length >= 5);
                        notebooks.set(filename, await response.text());
                    } else {
                        assert.match(await response.text(), /^\s*done\s*$/im);
                    }
                }
            }
        }
        assert.equal(models.size, 23);
        await checkLessonDownloads(page, notebooks);
        console.log(name + " passed all " + models.size + " teaching comparisons and 19 EN/ES lesson downloads.");
    } finally {
        await browser.close();
    }
}

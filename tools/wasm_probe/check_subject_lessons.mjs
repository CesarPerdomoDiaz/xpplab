// Exercise the downloadable comparisons in the generated Learn by example pages.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import path from "node:path";

const [site, modules] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const subjects = ["neuroscience", "ecology", "genes", "chemistry", "mechanics",
    "control", "phase", "kite", "pendulum-builder"];

for (const [name, engine, options] of [["Chrome", chromium, { channel: "chrome" }], ["Firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
        const models = new Set();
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
                    } else {
                        assert.match(await response.text(), /^\s*done\s*$/im);
                    }
                }
            }
        }
        assert.equal(models.size, 24);
        console.log(name + " passed all " + models.size + " teaching comparisons.");
    } finally {
        await browser.close();
    }
}

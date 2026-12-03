// Follow the site's learner routes from its home page, including under /xpplab/dev/.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [home, modules, output] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
await fs.mkdir(output, { recursive: true });

async function checkContentLinks(page) {
    const broken = await page.getByRole("article").evaluate(async article => {
        const pages = new Map();
        const failures = [];
        for (const a of article.querySelectorAll("a[href]")) {
            const url = new URL(a.href);
            if (url.origin !== location.origin) continue;
            const fragment = decodeURIComponent(url.hash.slice(1));
            url.hash = "";
            if (!pages.has(url.href)) {
                const response = await fetch(url);
                if (!response.ok) failures.push(url.pathname + " (" + response.status + ")");
                pages.set(url.href, new DOMParser().parseFromString(await response.text(), "text/html"));
            }
            if (fragment && !pages.get(url.href).getElementById(fragment)) failures.push(a.href);
        }
        return failures;
    });
    assert.deepEqual(broken, []);
}

for (const [name, engine, options] of [["chrome", chromium, { channel: "chrome" }], ["firefox", firefox, {}]]) {
    const browser = await engine.launch(options);
    try {
        for (const [device, viewport] of [
            ["phone", { width: 360, height: 800 }], ["desktop", { width: 1366, height: 900 }],
        ]) {
            const touch = device === "phone";
            const page = await browser.newPage({ viewport, hasTouch: touch, reducedMotion: "reduce" });
            page.setDefaultTimeout(15000);
            const follow = link => touch ? link.tap() : link.press("Enter");
            const nav = page.getByRole("navigation", { name: "Browser labs and lessons" });
            const status = page.locator("#xpplab-browser").getByRole("status");
            async function start(label) {
                await page.goto(home);
                await follow(nav.getByRole("link", { name: label, exact: true }));
            }
            await page.goto(home);
            await nav.waitFor();
            if (device === "desktop") await checkContentLinks(page);
            assert.equal(await nav.getByRole("link").count(), 4);
            for (const link of await nav.getByRole("link").all()) {
                const box = await link.boundingBox();
                assert.ok(box && box.x >= 0 && box.x + box.width <= viewport.width &&
                    box.y >= 0 && box.y + box.height <= viewport.height && box.height >= 44,
                    name + " " + device + " first-screen link: " + await link.innerText());
            }
            await page.screenshot({ path: path.join(output, name + "-" + device + "-home.png") });
            await start("Simulation lab");
            await page.locator("#lab-model option:checked").waitFor({ state: "attached" });
            await follow(page.getByRole("button", { name: "Run simulation" }));
            await status.filter({ hasText: "401 samples" }).waitFor();
            await start("Bifurcation lab");
            await page.locator("#auto-model option:checked").waitFor({ state: "attached" });
            await follow(page.getByRole("button", { name: "Continue equilibria" }));
            await status.filter({ hasText: "diagram samples" }).waitFor();
            await start("Build your first model");
            await follow(page.getByRole("article").getByRole("link", { name: "Run in the browser" }));
            await status.filter({ hasText: "201 samples" }).waitFor();
            await start("Classroom sequence");
            await page.locator("h2#classroom-sequence").waitFor();
            assert.equal(new URL(page.url()).hash, "#classroom-sequence");
            await follow(page.getByRole("article").getByRole("link", { name: "Rest and firing", exact: true }));
            await page.locator('[id="1-simulate-rest-and-firing"]').waitFor();
            assert.equal(new URL(page.url()).hash, "#1-simulate-rest-and-firing");
            console.log(name + " " + device + " passed both lab runs, logistic lesson and classroom exercise.");
            await page.close();
        }
    } finally {
        await browser.close();
    }
}

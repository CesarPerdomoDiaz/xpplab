// Follow the site's learner routes from its home page, including under /xpplab/dev/.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";

const [home, modules, output] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const versions = JSON.parse(await fs.readFile(new URL("../docs_versions.json", import.meta.url), "utf8"));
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

async function checkIndex(page, home) {
    const index = page.getByRole("navigation", { name: "All documentation pages" });
    await index.waitFor();
    const missing = await index.evaluate(async (nav, home) => {
        const canonical = document.querySelector('link[rel="canonical"]').href;
        const canonicalHome = new URL("../", canonical);
        const response = await fetch(new URL("sitemap.xml", home));
        if (!response.ok) throw new Error("Missing documentation sitemap");
        const xml = new DOMParser().parseFromString(await response.text(), "application/xml");
        const targets = new Set([...nav.querySelectorAll("a[href]")].map(link => link.href));
        targets.add(location.href);
        const pages = [...xml.querySelectorAll("loc")].map(node => new URL(node.textContent))
            .filter(url => url.origin === canonicalHome.origin && url.pathname.startsWith(canonicalHome.pathname));
        if (!pages.some(url => url.href === canonical)) throw new Error("Index missing from canonical sitemap");
        return pages
            .map(url => new URL(url.pathname.slice(canonicalHome.pathname.length), home).href)
            .filter(url => !targets.has(url));
    }, home);
    assert.deepEqual(missing, [], "every sitemap page has a link in the index");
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
            const picker = page.locator("summary").filter({ hasText: "Choose documentation version" });
            await follow(picker);
            const choices = page.getByRole("navigation", { name: "Documentation versions", exact: true });
            for (const [version] of versions) {
                assert.equal(await choices.getByRole("link", { name: version, exact: true }).getAttribute("href"),
                    "https://cesarperdomodiaz.github.io/xpplab/" + version + "/");
            }
            await follow(picker);
            if (device === "desktop") await checkContentLinks(page);
            assert.equal(await nav.getByRole("link").count(), 4);
            for (const link of await nav.getByRole("link").all()) {
                const box = await link.boundingBox();
                assert.ok(box && box.x >= 0 && box.x + box.width <= viewport.width &&
                    box.y >= 0 && box.y + box.height <= viewport.height && box.height >= 44,
                    name + " " + device + " first-screen link: " + await link.innerText());
            }
            await page.screenshot({ path: path.join(output, name + "-" + device + "-home.png") });
            const article = page.getByRole("article");
            await follow(article.getByRole("link", { name: "Documentation index", exact: true }));
            await checkIndex(page, home);
            await follow(page.getByRole("navigation", { name: "All documentation pages" })
                .getByRole("link", { name: "Primeros pasos en español", exact: true }));
            await page.getByRole("heading", { level: 1, name: /Tu primera simulación/ }).waitFor();
            await follow(article.getByRole("link", { name: "Construye tu primer modelo", exact: true }));
            const population = await article.locator("tbody tr").last().innerText();
            assert.match(population, /1,728351/);
            assert.match(population, /2,407212/);
            await follow(article.getByRole("link", { name: "Práctica de neurociencia", exact: true }));
            await article.getByRole("heading", { level: 1, name: /Neurociencia/ }).waitFor();
            for (const key of ["leak", "theta", "fhn"]) {
                for (const [label, ext] of [[`Modelo ${key}.ode`, "ode"], [`Cuaderno ${key}`, "ipynb"]]) {
                    const link = article.getByRole("link", { name: label, exact: true });
                    const url = new URL(await link.getAttribute("href"), page.url());
                    const result = await page.request.get(url.href);
                    assert.equal(result.status(), 200);
                    if (ext === "ode") assert.match(await result.text(), /^# .*\.ode/m);
                    else assert.ok((await result.json()).cells.some(cell => cell.cell_type === "code"));
                }
            }
            await follow(article.getByRole("link", { name: "Versión en inglés", exact: true }));
            await follow(article.getByRole("link", { name: "Leer en español", exact: true }));
            await article.getByRole("heading", { level: 1, name: /Neurociencia/ }).waitFor();
            await page.goto(new URL("learn/es/primera-simulacion/", home).href);
            await follow(article.getByRole("link", { name: "instalación", exact: true }));
            await follow(article.getByRole("link", { name: "práctica de escritorio y Python", exact: true }));
            await page.getByRole("heading", { level: 1, name: /Simular en el escritorio y en Python/ }).waitFor();
            const feedback = new URL(await article.getByRole("link", { name: "Enviar comentarios" }).getAttribute("href"));
            assert.equal(feedback.searchParams.get("template"), "feedback.yml");
            assert.match(feedback.searchParams.get("feedback"), /learn\/es\/escritorio-python\//);
            assert.match(await article.getByRole("link", { name: "Editar esta página" }).getAttribute("href"),
                /edit\/main\/docs\/learn\/es\/escritorio-python\.md$/);
            await page.goto(home);
            await follow(article.getByRole("link", { name: "Primeros pasos en español", exact: true }));
            await follow(article.getByRole("link", { name: "Abrir la simulación", exact: true }));
            await status.filter({ hasText: "201 samples" }).waitFor();
            await page.getByLabel("rate", { exact: true }).fill("1.25");
            await page.getByLabel("X at t=0", { exact: true }).fill("0.75");
            await follow(page.getByRole("button", { name: "Run simulation", exact: true }));
            await status.filter({ hasText: "201 samples" }).waitFor();
            const saved = page.waitForEvent("download");
            await follow(page.getByRole("button", { name: "Export CSV", exact: true }));
            const csv = await fs.readFile(await (await saved).path(), "utf8");
            const last = csv.trim().split(/\r?\n/).at(-1).split(",").map(Number);
            assert.ok(Math.abs(last[0] - 2) < 1e-5 && Math.abs(last[1] - 3/(1+3*Math.exp(-2.5))) < 2e-5);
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

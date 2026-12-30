// Compare predictions, an exported simulation and the scalar AUTO diagram.
import assert from "node:assert/strict";
import fs from "node:fs/promises";

async function download(page, link) {
    const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    return fs.readFile(await file.path(), "utf8");
}

async function simulation(page, es, source) {
    const panel = page.locator("#xpplab-browser"), status = panel.getByRole("status");
    const field = name => panel.locator('[name="' + name + '"]');
    await panel.waitFor();
    await field("model").selectOption("custom");
    await field("model_file").setInputFiles({
        name: "fish.ode", mimeType: "text/plain", buffer: Buffer.from(source),
    });
    await status.filter({ hasText: es ? "Archivo local abierto." : "The file is open locally." }).waitFor();
    await field("source").fill(source.replace("init x=0.5", "init x=0.30"));
    await field("inspect").press("Enter");
    await status.filter({ hasText: es ? "cargado correctamente" : "loaded successfully" }).waitFor();
    await field("restore").press("Enter");
    assert.equal(Number(await field("total").inputValue()), 60);
    assert.equal(Number(await field("dt").inputValue()), 0.05);
    await panel.locator('button[type="submit"]').press("Enter");
    await status.filter({ hasText: es ? "1201 muestras" : "1201 samples" }).waitFor();
    const csv = await download(page, field("csv"));
    const rows = csv.trim().split(/\r?\n/).slice(1);
    assert.equal(rows.length, 1201);
    // Separation of variables gives (x−upper)/(x−lower) = C exp(−gap t).
    const gap = Math.sqrt(0.2), upper = (1 + gap) / 2, lower = (1 - gap) / 2;
    for (const [index, row] of rows.entries()) {
        const [t, x] = row.split(",").map(Number);
        const ratio = (0.30 - upper) / (0.30 - lower) * Math.exp(-gap * index * 0.05);
        assert.ok(Math.abs(t - index * 0.05) < 2e-6);
        assert.ok(Math.abs(x - (upper - ratio * lower) / (1 - ratio)) < 1e-6, row);
    }
    return csv;
}

async function traceFold(page, source) {
    const panel = page.locator(".continuation-lab");
    await panel.waitFor();
    assert.equal(await panel.locator("#auto-model").inputValue(), "scalar");
    await panel.locator("#auto-source").fill(source);
    await panel.locator('button[type="submit"]').press("Enter");
    await panel.locator("[data-diagram]").waitFor();
    const csv = await download(page, panel.locator('[data-download="diagram"]'));
    const [keys, ...points] = csv.trim().split(/\r?\n/).map(line => line.split(","));
    const folds = points.filter(p => p[keys.indexOf("type")] === "LP");
    assert.equal(folds.length, 1);
    assert.ok(Math.abs(Number(folds[0][keys.indexOf("a")]) - 0.25) < 1e-6);
    assert.ok(Math.abs(Number(folds[0][keys.indexOf("min_X")]) - 0.5) < 1e-6);
}

export async function checkExplore(browser, home) {
    const lesson = es => new URL(es ? "learn/es/explora/" : "learn/explore/", home).href;
    let english;
    for (const es of [false, true]) {
        const viewport = es ? { width: 360, height: 800 } : { width: 1366, height: 900 };
        const page = await browser.newPage({ viewport, reducedMotion: "reduce" });
        page.setDefaultTimeout(15000);
        try {
            const panel = page.locator("[data-harvest]"), article = page.getByRole("article");
            const status = panel.getByRole("status");
            const stock = panel.locator("[name=stock]"), quota = panel.locator("[name=quota]");
            await page.goto(new URL(es ? "learn/es/" : "", home).href);
            await article.locator(".xl-field-guide").press("Enter");
            await page.waitForURL(lesson(es));
            await panel.waitFor();
            assert.equal(await panel.getByRole("slider").count(), 2);
            assert.equal(await panel.locator("[data-answer]").isVisible(), false);
            await panel.locator('[data-guess="1"]').press("Enter");
            assert.match(await status.innerText(), es ? /Acertaste.*0,7236/ : /Correct.*0\.7236/);
            await quota.press("ArrowRight");
            assert.match(await status.innerText(), es ? /constante.*0,3000/ : /constant.*0\.3000/);
            await quota.press("ArrowRight");
            assert.match(await status.innerText(), es ? /disminuye.*5,52/ : /shrinks.*5\.52/);
            await stock.fill("0.7");
            await quota.fill("0.25");
            assert.equal(await panel.locator("circle.root").count(), 1);
            assert.match(await status.innerText(), es ? /Pliegue.*0,5286/ : /Fold.*0\.5286/);
            await quota.press("ArrowRight");
            assert.equal(await panel.locator("circle.root").count(), 0);
            assert.match(await status.innerText(), es ? /24,81/ : /24\.81/);
            assert.equal(await panel.getByRole("img").count(), 2);
            assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
            const model = await download(page, article.locator('a[download="fish.ode"]'));
            const scalar = await article.locator("pre code").innerText();
            await page.locator(".xl-language a[hreflang]").press("Enter");
            await page.waitForURL(lesson(!es) + "?stock=0.70&quota=0.26#experiment");
            await panel.waitFor();
            assert.equal(Number(await stock.inputValue()), 0.7);
            assert.equal(Number(await quota.inputValue()), 0.26);
            await panel.locator("[data-reset]").press("Enter");
            assert.equal(Number(await stock.inputValue()), 0.3);
            assert.equal(Number(await quota.inputValue()), 0.2);
            await page.goto(lesson(es));
            await article.locator('a[href*="?lesson=scalar"]').press("Enter");
            await traceFold(page, scalar);
            await page.goto(lesson(es));
            await article.locator("a.md-button--primary").press("Enter");
            const csv = await simulation(page, es, model);
            if (es) assert.equal(csv, english);
            else english = csv;
        } finally {
            await page.close();
        }
    }
    console.log("Verified bilingual harvest predictions, 1201 simulation samples and the AUTO fold.");
}

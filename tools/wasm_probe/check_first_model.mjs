import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

async function checkLogisticCsv(page, panel, output, rate, initial, checkpoints) {
    const pending = page.waitForEvent("download");
    await panel.getByRole("button", { name: "Export CSV" }).click();
    const download = await pending;
    await download.saveAs(output);
    const csv = await fs.readFile(output, "utf8");
    const [header, ...rows] = csv.trim().split(/\r?\n/);
    assert.equal(header, "T,X");
    assert.equal(rows.length, 201);
    for (const [i, row] of rows.entries()) {
        const [t, x] = row.split(",").map(Number);
        assert.ok(Math.abs(t - i * 0.01) < 1e-6, `Unexpected time in row ${i} of ${output}`);
        const exact = 3 / (1 + (3 / initial - 1) * Math.exp(-rate * t));
        assert.ok(Math.abs(x - exact) < 2e-5, `Unexpected population at ${t} in ${output}`);
    }
    for (const [t, printed] of checkpoints) {
        const x = Number(rows[Math.round(t * 100)].split(",")[1]);
        assert.ok(Math.abs(x - printed) < 8e-7, `Lesson table disagrees at ${t} in ${output}`);
    }
}

export async function checkFirstModel(page, labUrl, artifacts, browserName) {
    const lesson = new URL("../learn/first-model/", labUrl);
    const mathJax = "**/mathjax@*/es5/*";
    // The local model link also works offline. An unrelated third-party script
    // at the end of the lesson must not hold Firefox's initial navigation open.
    await page.route(mathJax, route => route.abort());
    await page.goto(lesson.href, { waitUntil: "domcontentloaded" });
    const article = page.getByRole("article");
    const link = article.getByRole("link", { name: /download logistic\.ode/i });
    await link.focus();
    const [desktop] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    await page.unroute(mathJax);
    assert.equal(desktop.suggestedFilename(), "logistic.ode");
    const source = (await fs.readFile(await desktop.path(), "utf8")).replace(/\r\n/g, "\n").trim();
    assert.equal(source, (await article.locator("pre code").first().textContent()).trim());
    const [notebook] = await Promise.all([page.waitForEvent("download"),
        article.getByRole("link", { name: "Download lesson notebook" }).press("Enter")]);
    assert.equal(notebook.suggestedFilename(), "first-model.ipynb");
    const cells = JSON.parse(await fs.readFile(await notebook.path(), "utf8")).cells;
    assert.ok(cells.some(cell => cell.source.join("").includes(source)));
    for (const [tab, content] of [["Command", "builder write logistic-edited.ode"],
        ["Python", "np.testing.assert_allclose"], ["In the app", "Undo source"]]) {
        await article.locator(".tabbed-labels label").filter({ hasText: tab }).click();
        await article.locator(".tabbed-block:visible").filter({ hasText: content }).waitFor();
    }
    const table = await article.locator("tbody tr").evaluateAll(rows => rows.map(row =>
        Array.from(row.cells, cell => Number(cell.textContent.trim()))));
    assert.deepEqual(table.map(row => row[0]), [0, 1, 2]);

    const started = performance.now();
    await article.getByRole("link", { name: /run.*browser/i }).click();
    await page.waitForURL(new URL("?lesson=first-model", labUrl).href, { waitUntil: "commit" });
    const panel = page.locator("#xpplab-browser");
    const complete = panel.getByRole("status").filter({ hasText: "201 samples" });
    await complete.waitFor();
    const elapsed = Math.round(performance.now() - started);
    const picker = panel.getByRole("combobox", { name: "Model", exact: true });
    const rate = panel.getByLabel("rate", { exact: true });
    const initial = panel.getByLabel("X at t=0", { exact: true });
    assert.equal(await picker.inputValue(), "logistic");
    assert.equal(Number(await rate.inputValue()), 0.5);
    assert.equal(Number(await initial.inputValue()), 1);
    assert.equal(Number(await panel.getByLabel("carrying", { exact: true }).inputValue()), 3);
    assert.equal(Number(await panel.getByLabel("End time").inputValue()), 2);
    assert.equal(Number(await panel.getByLabel("Time step").inputValue()), 0.01);
    assert.equal(await panel.getByLabel("Method").inputValue(), "rungekutta");
    await checkLogisticCsv(page, panel, path.join(artifacts, `${browserName}-first-model-original.csv`),
        0.5, 1, table.map(([t, original]) => [t, original]));

    await rate.fill("1.25");
    await initial.fill("0.75");
    await panel.getByRole("button", { name: "Run simulation" }).click();
    await complete.waitFor();
    await checkLogisticCsv(page, panel, path.join(artifacts, `${browserName}-first-model-edited.csv`),
        1.25, 0.75, table.map(([t, , edited]) => [t, edited]));
    console.log(`${browserName} opened the first-model lesson in ${elapsed} ms and matched both logistic trajectories`);

    await page.getByRole("link", { name: "logistic growth lesson", exact: true }).click();
    await page.waitForURL(lesson.href, { waitUntil: "commit" });
    // The local engine and lab controls can start while the optional equation renderer is unavailable.
    await page.route(mathJax, route => route.abort());
    await page.goto(new URL("?lesson=unknown", labUrl).href, { waitUntil: "domcontentloaded" });
    await picker.locator('option[value="harmonic"]').waitFor({ state: "attached" });
    assert.equal(await picker.inputValue(), "harmonic");
    assert.equal(await panel.getByRole("button", { name: "Run simulation" }).isEnabled(), true);
    assert.equal(await panel.getByRole("button", { name: "Export CSV" }).isDisabled(), true);
    assert.deepEqual(await page.pageErrors(), []);
    await page.unroute(mathJax);
}

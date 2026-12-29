import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { checkNotebookTranslation } from "./check_notebook_translation.mjs";

async function checkLogisticCsv(page, button, output, rate, initial, checkpoints) {
    const [download] = await Promise.all([page.waitForEvent("download"), button.press("Enter")]);
    await download.saveAs(output);
    const csv = await fs.readFile(output, "utf8");
    const [header, ...rows] = csv.trim().split(/\r?\n/);
    assert.equal(header, "T,X");
    assert.equal(rows.length, 201);
    for (const [i, row] of rows.entries()) {
        const fields = row.split(",");
        assert.ok(fields.length === 2 && fields.every(s => s.trim()), `Invalid row ${i} of ${output}`);
        const [t, x] = fields.map(Number);
        assert.ok(Math.abs(t - i * 0.01) < 1e-6, `Unexpected time in row ${i} of ${output}`);
        const exact = 3 / (1 + (3 / initial - 1) * Math.exp(-rate * t));
        assert.ok(Math.abs(x - exact) < 2e-5, `Unexpected population at ${t} in ${output}`);
    }
    for (const [t, printed] of checkpoints) {
        const x = Number(rows[Math.round(t * 100)].split(",")[1]);
        assert.ok(Math.abs(x - printed) < 8e-7, `Lesson table disagrees at ${t} in ${output}`);
    }
    return csv;
}

export async function checkFirstModel(page, labUrl, artifacts, browserName) {
    // The local model and engine must also work without the optional equation renderer.
    const mathJax = "**/mathjax@*/es5/*";
    await page.route(mathJax, route => route.abort());
    try {
        const english = await checkLesson(page, labUrl, artifacts, browserName, false);
        const spanishLab = new URL("../learn/es/laboratorio/", labUrl);
        const spanish = await checkLesson(page, spanishLab, artifacts, browserName + "-es", true);
        checkNotebookTranslation(english, spanish, "first-model.ipynb");
    } finally {
        await page.unroute(mathJax);
    }
}

async function checkLesson(page, labUrl, artifacts, browserName, es) {
    const lesson = new URL(es ? "../primer-modelo/" : "../learn/first-model/", labUrl);
    await page.goto(lesson.href, { waitUntil: "domcontentloaded" });
    const article = page.getByRole("article");
    const link = article.getByRole("link", { name: es ? "Descargar logistic.ode" : "Download logistic.ode" });
    await link.focus();
    const [desktop] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
    assert.equal(desktop.suggestedFilename(), "logistic.ode");
    const source = (await fs.readFile(await desktop.path(), "utf8")).replace(/\r\n/g, "\n").trim();
    assert.equal(source, (await article.locator("pre code").first().textContent()).trim());
    const [notebook] = await Promise.all([page.waitForEvent("download"),
        article.getByRole("link", { name: es ? "Descargar el cuaderno" : "Download lesson notebook" }).press("Enter")]);
    assert.equal(notebook.suggestedFilename(), "first-model.ipynb");
    const raw = await fs.readFile(await notebook.path(), "utf8");
    const cells = JSON.parse(raw).cells;
    assert.ok(cells.some(cell => cell.source.join("").includes(source)));
    for (const [tab, content] of [[es ? "Comandos" : "Command", "builder write logistic-edited.ode"],
        ["Python", "np.testing.assert_allclose"], [es ? "En la aplicación" : "In the app", "Undo source"]]) {
        await article.locator(".tabbed-labels label").filter({ hasText: tab }).click();
        await article.locator(".tabbed-block:visible").filter({ hasText: content }).waitFor();
    }
    const rows = await article.locator("tbody tr").evaluateAll(rows => rows.map(row =>
        Array.from(row.cells, cell => cell.textContent.trim())));
    const table = rows.map(row => row.map(value => Number(es ? value.replace(",", ".") : value)));
    assert.deepEqual(table.map(row => row[0]), [0, 1, 2]);

    const started = performance.now();
    await article.getByRole("link", { name: es ? "Abrir en el navegador" : "Run in the browser" }).press("Enter");
    await page.waitForURL(new URL("?lesson=first-model", labUrl).href, { waitUntil: "commit" });
    const panel = page.locator("#xpplab-browser");
    const status = panel.getByRole("status");
    const complete = status.filter({ hasText: es ? "201 muestras" : "201 samples" });
    const run = panel.getByRole("button", { name: es ? "Simular" : "Run simulation", exact: true });
    const csv = panel.getByRole("button", { name: es ? "Exportar CSV" : "Export CSV" });
    await complete.waitFor();
    const elapsed = Math.round(performance.now() - started);
    const picker = panel.getByRole("combobox", { name: es ? "Modelo" : "Model", exact: true });
    const rate = panel.getByLabel("rate", { exact: true });
    const initial = panel.getByLabel(es ? "X en t=0" : "X at t=0", { exact: true });
    const end = panel.getByLabel(es ? "Tiempo final" : "End time");
    assert.equal(await picker.inputValue(), "logistic");
    assert.equal(Number(await rate.inputValue()), 0.5);
    assert.equal(Number(await initial.inputValue()), 1);
    assert.equal(Number(await panel.getByLabel("carrying", { exact: true }).inputValue()), 3);
    assert.equal(Number(await end.inputValue()), 2);
    assert.equal(Number(await panel.getByLabel(es ? "Paso de tiempo" : "Time step").inputValue()), 0.01);
    assert.equal(await panel.getByLabel(es ? "Método" : "Method").inputValue(), "rungekutta");
    await checkLogisticCsv(page, csv, path.join(artifacts, `${browserName}-first-model-original.csv`),
        0.5, 1, table.map(([t, original]) => [t, original]));

    await rate.fill("1.25");
    await initial.fill("0.75");
    await run.press("Enter");
    await complete.waitFor();
    const edited = await checkLogisticCsv(page, csv, path.join(artifacts, `${browserName}-first-model-edited.csv`),
        1.25, 0.75, table.map(([t, , edited]) => [t, edited]));
    // Reopen the edited file with different form settings to prove that it carries the run.
    const [saved] = await Promise.all([page.waitForEvent("download"),
        panel.getByRole("button", { name: es ? "Descargar modelo" : "Download model" }).press("Enter")]);
    assert.equal(saved.suggestedFilename(), "logistic.ode");
    await picker.selectOption("custom");
    await end.fill("1");
    const file = panel.getByLabel(es ? "Abrir un archivo ODE local" : "Open a local ODE file");
    await file.setInputFiles({
        name: saved.suggestedFilename(), mimeType: "text/plain", buffer: await fs.readFile(await saved.path()),
    });
    await status.filter({ hasText: es ? "Archivo local abierto." : "The file is open locally." }).waitFor();
    await panel.getByRole("button", { name: es ? "Aplicar ajustes del archivo" : "Apply file settings" }).press("Enter");
    await status.filter({ hasText: es ? "Ajustes del archivo aplicados." : "File settings applied." }).waitFor();
    assert.equal(Number(await end.inputValue()), 2);
    await run.press("Enter");
    await complete.waitFor();
    const [replay] = await Promise.all([page.waitForEvent("download"), csv.press("Enter")]);
    assert.equal(await fs.readFile(await replay.path(), "utf8"), edited);
    console.log(`${browserName} opened the first-model lesson in ${elapsed} ms and matched both trajectories and replay`);

    const index = article.getByRole("link", { name: es ? "lista de prácticas" : "learning path", exact: true });
    assert.equal(await index.evaluate(a => a.href), new URL(es ? "../practicas/" : "../learn/", labUrl).href);
    const back = es ? "práctica de crecimiento logístico" : "logistic growth lesson";
    await article.getByRole("link", { name: back, exact: true }).press("Enter");
    await page.waitForURL(lesson.href, { waitUntil: "commit" });
    await page.goto(new URL("?lesson=unknown", labUrl).href, { waitUntil: "domcontentloaded" });
    await picker.locator('option[value="harmonic"]').waitFor({ state: "attached" });
    assert.equal(await picker.inputValue(), "harmonic");
    assert.equal(await run.isEnabled(), true);
    assert.equal(await csv.isDisabled(), true);
    assert.deepEqual(await page.pageErrors(), []);
    return raw;
}

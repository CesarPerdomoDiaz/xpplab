import assert from "node:assert/strict";
import fs from "node:fs/promises";

export async function checkGeneLesson(page, labUrl, downloadText) {
    const english = await runLesson(page, labUrl, downloadText, false);
    const spanish = await runLesson(page, labUrl, downloadText, true);
    assert.deepEqual(spanish, english, "Gene circuits must use identical models and trajectories");
}

async function runLesson(page, labUrl, downloadText, es) {
    const lesson = new URL(es ? "../learn/es/circuitos-geneticos/" : "../learn/genes/", labUrl);
    const lab = new URL(es ? "../learn/es/laboratorio/" : "", labUrl);
    await page.goto(lesson.href);
    const models = [], trajectories = [];
    for (const [label, name] of [[es ? "interruptor" : "toggle switch", "toggle_switch"],
        [es ? "represilador" : "repressilator", "repressilator"]]) {
        const link = page.getByRole("link", { name: (es ? "Descarga el " : "Download the ") + label, exact: true });
        const [file] = await Promise.all([page.waitForEvent("download"), link.press("Enter")]);
        assert.equal(file.suggestedFilename(), name + ".ode");
        models.push(await fs.readFile(await file.path()));
    }

    const here = page.getByRole("link", { name: es ? "laboratorio del navegador" : "browser lab", exact: true });
    assert.equal(await here.evaluate(a => a.href), lab.href);
    await here.press("Enter");
    await page.waitForURL(lab.href);
    const panel = page.locator("#xpplab-browser");
    const status = panel.getByRole("status");
    await panel.getByRole("combobox", { name: es ? "Modelo" : "Model", exact: true }).selectOption("custom");
    const source = panel.getByLabel(es ? "Código del modelo ODE" : "ODE source", { exact: true });
    async function simulate(index, total) {
        await panel.getByRole("button", { name: es ? "Inspeccionar modelo" : "Inspect model" }).press("Enter");
        await status.filter({ hasText: es ? "El modelo se ha cargado correctamente."
            : "The model loaded successfully." }).waitFor();
        await panel.getByRole("button", { name: es ? "Simular" : "Run simulation" }).press("Enter");
        const count = total / .02 + 1;
        await status.filter({ hasText: count + (es ? " muestras" : " samples") }).waitFor();
        const csv = await downloadText(page, panel.getByRole("button", { name: es ? "Exportar CSV" : "Export CSV" }));
        trajectories.push(csv);
        const [header, ...lines] = csv.trim().split("\n");
        assert.equal(header, index === 0 ? "T,X,Y" : "T,X,Y,Z");
        const rows = lines.map(line => line.split(",").map(Number));
        assert.equal(rows.length, count);
        assert.equal(rows.at(-1)[0], total);
        assert.ok(rows.every((row, i) => row.length === index + 3 && row.every(Number.isFinite)
            && Math.abs(row[0] - i * .02) < 1e-5));
        return rows;
    }
    for (const [index, total] of [[0, 30], [1, 150]]) {
        await panel.getByLabel(es ? "Abrir un archivo ODE local" : "Open a local ODE file").setInputFiles({
            name: "lesson.ode", mimeType: "text/plain", buffer: models[index],
        });
        await status.filter({ hasText: es ? "Archivo local abierto." : "The file is open locally" }).waitFor();
        await panel.getByLabel(es ? "Tiempo final" : "End time").fill(String(total));
        await panel.getByLabel(es ? "Paso de tiempo" : "Time step").fill("0.02");
        await panel.getByLabel(es ? "Método" : "Method").selectOption("rungekutta");
        const original = await source.inputValue();
        const rows = await simulate(index, total);
        if (index === 0) {
            const [, x, y] = rows.at(-1);
            assert.ok(Math.abs(x - (2 - Math.sqrt(3))) < 1e-5);
            assert.ok(Math.abs(y - (2 + Math.sqrt(3))) < 1e-5);
            // Exchanging the initial values must reflect the entire trajectory in x=y.
            await source.fill(original.replace("init x=.2,y=3", "init x=3,y=.2"));
            const swapped = await simulate(index, total);
            assert.deepEqual(swapped, rows.map(([t, x, y]) => [t, y, x]));
        } else {
            const tail = rows.filter(row => row[0] >= 120);
            for (let column = 1; column < 4; ++column) {
                const peaks = tail.slice(1, -1).filter((row, i) =>
                    row[column] > tail[i][column] && row[column] >= tail[i + 2][column]);
                assert.ok(peaks.length >= 7);
                assert.ok(peaks.every(row => row[column] > 2.2));
                const period = (peaks.at(-1)[0] - peaks[0][0]) / (peaks.length - 1);
                assert.ok(Math.abs(period - 3.863) < .01);
            }
            // Below the Hopf point, the symmetric equilibrium for a=2 is (1,1,1).
            await source.fill(original.replace("par a=5", "par a=2"));
            const resting = await simulate(index, total);
            assert.ok(resting.filter(row => row[0] >= 120).every(row =>
                row.slice(1).every(value => Math.abs(value - 1) < 1e-5)));
        }
    }
    return { models, trajectories };
}

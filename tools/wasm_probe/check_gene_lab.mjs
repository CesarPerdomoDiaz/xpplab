import assert from "node:assert/strict";
import fs from "node:fs/promises";

export async function checkGeneLesson(page, labUrl, downloadText) {
    const lesson = new URL("../learn/genes/", labUrl);
    await page.goto(lesson.href);
    const models = [];
    for (const [label, name] of [["toggle switch", "toggle_switch"], ["repressilator", "repressilator"]]) {
        const downloaded = page.waitForEvent("download");
        await page.getByRole("link", { name: "Download the " + label }).click();
        const file = await downloaded;
        assert.equal(file.suggestedFilename(), name + ".ode");
        models.push(await fs.readFile(await file.path()));
    }

    await page.goto(labUrl);
    const panel = page.locator("#xpplab-browser");
    const status = panel.getByRole("status");
    await panel.getByRole("combobox", { name: "Model", exact: true }).selectOption("custom");
    for (const [index, total] of [[0, 30], [1, 150]]) {
        await panel.getByLabel("Open a local ODE file").setInputFiles({
            name: "lesson.ode", mimeType: "text/plain", buffer: models[index],
        });
        await status.filter({ hasText: "The file is open locally" }).waitFor();
        await panel.getByLabel("End time").fill(String(total));
        await panel.getByLabel("Time step").fill("0.02");
        await panel.getByLabel("Method").selectOption("rungekutta");
        await panel.getByRole("button", { name: "Run simulation" }).click();
        await status.filter({ hasText: (total / .02 + 1) + " samples" }).waitFor();
        const csv = await downloadText(page, panel.getByRole("button", { name: "Export CSV" }));
        const [header, ...lines] = csv.trim().split("\n");
        assert.equal(header, index === 0 ? "T,X,Y" : "T,X,Y,Z");
        const rows = lines.map(line => line.split(",").map(Number));
        if (index === 0) {
            const [, x, y] = rows.at(-1);
            assert.ok(Math.abs(x - (2 - Math.sqrt(3))) < 1e-5);
            assert.ok(Math.abs(y - (2 + Math.sqrt(3))) < 1e-5);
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
        }
    }
}

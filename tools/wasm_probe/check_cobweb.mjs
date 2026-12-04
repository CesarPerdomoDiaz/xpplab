import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

export async function checkCobweb(page, url, output, browser, downloadText) {
    // Both translations must lead to the same runnable lesson at the served prefix.
    await page.goto(new URL("../learn/es/mapas/", url).href);
    const spanishLab = await page.getByRole("link", { name: "laboratorio interactivo", exact: true }).evaluate(link => link.href);
    await page.getByRole("link", { name: "English version", exact: true }).click();
    const englishLab = page.getByRole("link", { name: "interactive map", exact: true });
    assert.equal(await englishLab.evaluate(link => link.href), spanishLab);
    await englishLab.click();
    const panel = page.locator("#xpplab-browser"), web = panel.locator("[data-cobweb]");
    await web.waitFor();
    const points = async cls => {
        const svg = web.locator(cls);
        const data = (await svg.getAttribute("points")).split(" ").map(p => p.split(",").map(Number));
        const rendered = await svg.evaluate(node => Array.from(node.points, p => [p.x, p.y]));
        assert.equal(rendered.length, data.length);
        for (const [i, pair] of rendered.entries()) {
            for (const [j, value] of pair.entries()) assert.ok(Math.abs(value - data[i][j]) < 2e-6);
        }
        const [low, high] = await web.locator("svg").evaluate(el => [Number(el.dataset.low), Number(el.dataset.high)]);
        return data.map(pair => pair.map(value => low + value * (high - low)));
    };
    const assertShape = async (rows, start, count) => {
        const values = rows.map(row => row[1]), expected = [[values[start], values[start]]];
        for (let i = start; i < start + count; ++i)
            expected.push([values[i], values[i + 1]], [values[i + 1], values[i + 1]]);
        const actual = await points(".web-steps");
        assert.equal(actual.length, expected.length);
        const tolerance = Math.max(Number.MIN_VALUE, Math.max(...expected.flat().map(Math.abs)) * 1e-12);
        for (const [i, pair] of expected.entries()) {
            for (const [j, value] of pair.entries()) assert.ok(Math.abs(value - actual[i][j]) <= tolerance);
        }
        assert.equal(await web.locator(".web-return").count(), count);
    };
    const csv = panel.getByRole("button", { name: "Export CSV" });
    const ode = panel.getByRole("button", { name: "Download model" });
    const trajectory = text => text.trim().split(/\r?\n/).slice(1).map(row => row.split(",").map(Number));
    const first = trajectory(await downloadText(page, csv));
    for (const [i, value] of [0.1, 0.225, 0.4359375].entries()) assert.equal(first[i][1], Math.fround(value));
    const graph = await points(".web-map");
    assert.equal(graph.length, 129);
    for (const [x, y] of graph) assert.ok(Math.abs(y - 2.5 * x * (1 - x)) < 1e-7, "r=2.5 at " + [x, y]);
    await assertShape(first, 0, 12);
    const start = web.getByLabel("First iteration"), count = web.getByLabel("Steps to show");
    await start.fill("16"); await start.press("Tab");
    await count.fill("8"); await count.press("Tab");
    await assertShape(first, 16, 8);
    assert.ok(Math.abs(first[24][1] - 0.6) < 1e-6);
    await panel.getByLabel("r", { exact: true }).fill("3.2");
    await panel.getByLabel("X at t=0", { exact: true }).fill("0.688");
    await panel.getByLabel("Iterations", { exact: true }).fill("100");
    const run = panel.getByRole("button", { name: "Run simulation" });
    await run.click();
    const text = await downloadText(page, csv), rows = trajectory(text);
    await fs.writeFile(path.join(output, browser + "-logistic-map-100.csv"), text);
    await fs.writeFile(path.join(output, browser + "-logistic-map-100.ode"), await downloadText(page, ode));
    assert.ok(Math.abs(rows[3][1] - 0.6875) > Math.abs(rows[0][1] - 0.6875));
    assert.ok(Math.abs(rows[98][1] - rows[100][1]) < 1e-7 && Math.abs(rows[99][1] - rows[100][1]) > 0.28);
    await start.fill("90"); await start.press("Tab");
    await assertShape(rows, 90, 10);
    for (const [x, y] of await points(".web-map")) assert.ok(Math.abs(y - 3.2 * x * (1 - x)) < 1e-7);
    await web.screenshot({ path: path.join(output, browser + "-cobweb.png") });

    await panel.getByLabel("Model", { exact: true }).selectOption("custom");
    await panel.getByLabel("ODE source", { exact: true }).fill("q(t+1)=-q\ninit q=2e-39\naux twice=2*q\ndone");
    await panel.getByLabel("Iterations", { exact: true }).fill("1");
    await run.click();
    const local = trajectory(await downloadText(page, csv));
    assert.ok(local[0][1] > 0 && local[1][1] < 0);
    await assertShape(local, 0, 1);
    assert.equal(await web.locator(".web-map").count(), 0);
    console.log(browser + " verified bilingual lesson navigation, the sampled native map, cobweb segments and the two-cycle.");
}

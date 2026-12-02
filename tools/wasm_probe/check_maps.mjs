import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

async function downloadText(page, button) {
    const pending = page.waitForEvent("download");
    await button.click();
    return fs.readFile(await (await pending).path(), "utf8");
}

function trajectory(csv, columns) {
    const [header, ...lines] = csv.trim().split(/\r?\n/);
    assert.equal(header, columns);
    return lines.map(line => line.split(",").map(Number));
}

export async function checkMaps(page, panel, artifacts, browserName) {
    const model = panel.getByRole("combobox", { name: "Model", exact: true });
    const iterations = panel.getByLabel("Iterations", { exact: true });
    const total = panel.getByLabel("End time"), dt = panel.getByLabel("Time step");
    const method = panel.getByLabel("Method");
    const run = panel.getByRole("button", { name: "Run simulation" });
    const exportCsv = panel.getByRole("button", { name: "Export CSV" });
    const source = panel.getByLabel("ODE source", { exact: true });
    const upload = panel.getByLabel("Open a local ODE file");
    const status = panel.getByRole("status");

    await model.selectOption("harmonic");
    await total.fill("8");
    await dt.fill("0.25");
    await method.selectOption("cvode");
    await model.selectOption({ label: "Hénon map" });
    assert.equal(await model.inputValue(), "henon");
    assert.equal(await iterations.inputValue(), "100");
    for (const control of [total, dt, method]) assert.equal(await control.isVisible(), false);
    for (const invalid of ["0", "8001", "1.5"]) {
        await iterations.fill(invalid);
        assert.equal(await iterations.evaluate(input => input.checkValidity()), false);
    }

    await iterations.fill("20");
    await run.click();
    const henon = await downloadText(page, exportCsv);
    await fs.writeFile(path.join(artifacts, `${browserName}-henon-20.csv`), henon);
    const rows = trajectory(henon, "T,X,Y");
    assert.equal(rows.length, 21);
    assert.deepEqual(rows.map(row => row[0]), Array.from({ length: 21 }, (_, i) => i));
    assert.deepEqual(rows.slice(0, 4), [[0, 0, 0], [1, 1, 0],
        [2, Math.fround(-0.4), Math.fround(0.3)], [3, Math.fround(1.076), Math.fround(-0.12)]]);
    await panel.screenshot({ path: path.join(artifacts, `${browserName}-henon.png`) });
    const bands = await panel.locator("canvas[data-orbit]").evaluate(canvas => {
        const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
        const columns = new Uint8Array(canvas.width);
        for (let i = 0; i < pixels.length; i += 4) {
            // The blue trajectory is distinct from the neutral grid and tick labels in both palettes.
            if (pixels[i + 3] > 64 && pixels[i + 2] - pixels[i] > 60) columns[(i / 4) % canvas.width] = 1;
        }
        return columns.reduce((count, filled, x) => count + (filled && !columns[x - 1] ? 1 : 0), 0);
    });
    assert.ok(bands >= 4, `Expected separated Hénon points across the phase plot, found ${bands} blue bands`);
    const ode = await downloadText(page, panel.getByRole("button", { name: "Download model" }));
    await fs.writeFile(path.join(artifacts, `${browserName}-henon-20.ode`), ode);
    for (const setting of ["total=20", "dt=1", "meth=discrete", "nout=1"]) {
        assert.match(ode, new RegExp(`(?:@\\s*|,)${setting}(?:,|$)`, "m"));
    }
    await model.selectOption("custom");
    await upload.setInputFiles({ name: "henon.ode", mimeType: "text/plain", buffer: Buffer.from(ode) });
    await status.filter({ hasText: "The file is open locally" }).waitFor();
    assert.equal(await iterations.isVisible(), true);
    await iterations.fill("20");
    await panel.getByRole("button", { name: "Inspect model" }).click();
    await status.filter({ hasText: "The model loaded successfully" }).waitFor();
    assert.match(await panel.locator("[data-model-values]").innerText(), /A = 1\.4/i);
    await run.click();
    assert.equal(await downloadText(page, exportCsv), henon);

    const logistic = await fs.readFile(new URL("../../examples/classics/logistic_map.ode", import.meta.url));
    await upload.setInputFiles({ name: "logistic_map.ode", mimeType: "text/plain", buffer: logistic });
    await status.filter({ hasText: "The file is open locally" }).waitFor();
    await iterations.fill("1");
    await run.click();
    assert.deepEqual(trajectory(await downloadText(page, exportCsv), "T,X"),
        [[0, Math.fround(0.2)], [1, Math.fround(0.624)]]);

    await source.fill("x(t+1)=y\ny(t+1)=-x\ninit x=1,y=0\naux weighted=x+2*y\ndone");
    await iterations.fill("8000");
    await run.click();
    const orbit = trajectory(await downloadText(page, exportCsv), "T,X,Y,WEIGHTED");
    assert.equal(orbit.length, 8001);
    const cycle = [[1, 0, 1], [0, -1, -2], [-1, 0, -1], [0, 1, 2]];
    for (const [i, row] of orbit.entries()) assert.deepEqual(row, [i, ...cycle[i % 4]]);

    await source.fill("x(t+1)=2*x\ninit x=1\ndone");
    await iterations.fill("30");
    await run.click();
    await status.filter({ hasText: /map stopped after \d+ of 30 iterations/i }).waitFor();
    assert.equal(await exportCsv.isDisabled(), true);

    await source.fill("x(t+1)=x\ny'=0\ninit x=1,y=2\ndone");
    await run.click();
    await status.filter({ hasText: /mixed systems/i }).waitFor();
    assert.equal(await exportCsv.isDisabled(), true);
    await iterations.fill("8001");
    await source.fill("x'=-x\ninit x=1\ndone");
    assert.equal(await iterations.isVisible(), false);
    await model.selectOption("harmonic");
    assert.deepEqual(await Promise.all([total.inputValue(), dt.inputValue(), method.inputValue()]),
        ["8", "0.25", "cvode"]);
    await run.click();
    assert.equal(trajectory(await downloadText(page, exportCsv), "T,X,Y").length, 33);
    console.log(`${browserName} passed discrete map iterations, downloads, local imports and limits`);
}

// Compare the two sides of the analytical Hopf point, preserve the
// physical time axis and reopen the same downloadable equations.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

export async function checkWilsonCowan(page, url, artifacts, name, download) {
    for (const es of [false, true]) {
        const lesson = es ? "../learn/es/neurociencia/" : "../learn/neuroscience/";
        await page.goto(new URL(lesson, url).href);
        const browserFile = await download(page, page.locator('a[download="wilson-cowan-browser.ode"]'));
        const desktopFile = await download(page, page.locator('a[download="wilson_cowan.ode"]'));
        assert.match(desktopFile, /resp\(z\)=/);
        assert.match(desktopFile, /@ total=120,dt=\.01,maxstor=24001/);
        const route = es ? "../learn/es/laboratorio/" : "";
        await page.goto(new URL(route + "?lesson=wilson-cowan", url).href);
        const panel = page.locator("#xpplab-browser");
        const field = key => panel.locator('[name="' + key + '"]');
        const ready = panel.getByRole("status").filter({ hasText: es ? "6401 muestras" : "6401 samples" });
        const simulate = async () => {
            await panel.locator('button[type="submit"]').click();
            await ready.waitFor();
            return download(page, field("csv"));
        };
        await ready.waitFor();
        assert.equal(await field("model").inputValue(), "wilson_cowan");
        assert.match(await field("model").locator("option:checked").textContent(),
            es ? /Ritmos poblacionales/ : /population rhythms/);
        const source = await download(page, field("ode"));
        assert.equal(browserFile.replaceAll("\r\n", "\n"), source);
        const oscillation = await download(page, field("csv"));
        const samples = csv => {
            const [labels, ...rows] = csv.trim().split(/\r?\n/);
            assert.equal(labels, "T,U,V");
            assert.equal(rows.length, 6401);
            const values = rows.map(row => row.split(",").map(Number));
            assert.ok(values.every(([t, u, v], i) => t === i / 32 &&
                u > 0 && u < 1 && v > 0 && v < 1));
            return values;
        };
        const late = samples(oscillation).slice(-1601).map(row => row[1]);
        assert.ok(Math.abs(Math.max(...late) - .45916674) < .00004);
        assert.ok(Math.abs(Math.min(...late) - .14777070) < .00004);
        const crossings = [];
        for (let i = 1; i < late.length; ++i) {
            if (late[i - 1] < .25 && late[i] >= .25)
                crossings.push((i - 1 + (.25 - late[i - 1]) / (late[i] - late[i - 1])) / 32);
        }
        assert.ok(crossings.length >= 6);
        for (let i = 1; i < crossings.length; ++i)
            assert.ok(Math.abs(crossings[i] - crossings[i - 1] - 7.41) < .01);
        await field("par_drive").fill("-0.08");
        assert.ok(await field("csv").isDisabled());
        const rest = await simulate();
        const [, u, v] = samples(rest).at(-1);
        assert.ok(Math.abs(u - .22136632) < .000002);
        assert.ok(Math.abs(v - .21693817) < .000002);
        if (!es) {
            await fs.writeFile(path.join(artifacts, name + "-wilson-cowan.csv"), oscillation);
            await fs.writeFile(path.join(artifacts, name + "-wilson-cowan.ode"), source);
            await fs.writeFile(path.join(artifacts, name + "-wilson-cowan-rest.csv"), rest);
        } else {
            assert.equal(oscillation, await fs.readFile(path.join(artifacts, name + "-wilson-cowan.csv"), "utf8"));
            assert.equal(rest, await fs.readFile(path.join(artifacts, name + "-wilson-cowan-rest.csv"), "utf8"));
        }
        // The lesson halves dt on a common interval within the 8,000-step cap.
        await field("total").fill("100");
        await panel.locator('button[type="submit"]').click();
        await panel.getByRole("status").filter({ hasText: es ? "3201 muestras" : "3201 samples" }).waitFor();
        const half = await download(page, field("csv"));
        assert.deepEqual(half.trim().split(/\r?\n/), rest.trim().split(/\r?\n/).slice(0, 3202));
        await field("dt").fill("0.015625");
        const refined = (await simulate()).trim().split(/\r?\n/);
        assert.equal(refined.length, 6402);
        const coarse = samples(rest);
        for (let i = 0; i <= 3200; ++i) {
            const row = refined[2 * i + 1].split(",").map(Number);
            assert.equal(row[0], coarse[i][0]);
            for (const j of [1, 2]) assert.ok(Math.abs(row[j] - coarse[i][j]) < 6e-8);
        }
        await field("model").selectOption("custom");
        const restore = field("restore");
        await field("model_file").setInputFiles({
            name: "wilson_cowan.ode", mimeType: "text/plain", buffer: Buffer.from(desktopFile),
        });
        await panel.getByRole("status").filter({
            hasText: es ? "Archivo local abierto." : "The file is open locally.",
        }).waitFor();
        await restore.click();
        await panel.getByRole("status").filter({ hasText: es ? /Aumenta el paso/ : /Use at least one/ }).waitFor();
        assert.equal(await field("total").inputValue(), "100");
        assert.equal(await field("dt").inputValue(), "0.015625");
        assert.ok(await field("csv").isDisabled());
        await field("model_file").setInputFiles({
            name: "wilson-cowan-browser.ode", mimeType: "text/plain", buffer: Buffer.from(browserFile),
        });
        await panel.getByRole("status").filter({
            hasText: es ? "Archivo local abierto." : "The file is open locally.",
        }).waitFor();
        await panel.getByRole("button", {
            name: es ? "Aplicar ajustes del archivo" : "Apply file settings",
        }).click();
        assert.equal(await simulate(), oscillation);
    }
}

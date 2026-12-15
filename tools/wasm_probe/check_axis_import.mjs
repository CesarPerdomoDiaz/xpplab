// Real lesson and gallery files often carry desktop plot hints. Preserve
// their numerical grids, name the omitted hints and replay the downloads.
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";

const lessons = [
    ["pendulum-builder", 18, .05], ["oscillator", 50, .01],
    ["brusselator", 60, .01], ["fitzhugh_nagumo", 200, .05],
    ["lotka_volterra", 30, .005], ["pendulum", 80, .01],
    ["selkov", 200, .05], ["sir", 100, .05], ["vanderpol", 60, .01],
];

export async function checkAxisImport(page, url, artifacts, browser, download) {
    for (const es of [false, true]) {
        await page.goto(new URL(es ? "../learn/es/laboratorio/" : "", url).href);
        const panel = page.locator("#xpplab-browser");
        const field = key => panel.locator('[name="' + key + '"]');
        const status = panel.getByRole("status");
        const restore = field("restore");
        const run = panel.locator('button[type="submit"]');
        const notice = es ? /Se omiten los ajustes de ejes del escritorio/ : /Desktop axis settings/;
        const settings = () => Promise.all(["total", "dt", "method"].map(key => field(key).inputValue()));
        const upload = async (name, buffer) => {
            await field("model_file").setInputFiles({ name, mimeType: "text/plain", buffer });
            await status.filter({ hasText: es ? "Archivo local abierto." : "The file is open locally." }).waitFor();
        };
        await field("model").selectOption("custom");
        for (const [label, total, dt] of lessons) {
            const rows = 1 + Math.round(total / dt);
            const name = label + ".ode";
            const folder = label === "pendulum-builder" ? "../learn/files/" : "../gallery/models/";
            const response = await page.request.get(new URL(folder + name, url).href);
            assert.ok(response.ok(), name);
            const input = await response.body();
            await field("total").fill("1");
            await field("dt").fill("0.1");
            await field("method").selectOption(label === "pendulum-builder" ? "rungekutta" : "cvode");
            await upload(name, input);
            const before = await settings();
            assert.deepEqual(before.slice(0, 2), ["1", "0.1"]);
            await restore.press("Enter");
            await status.filter({ hasText: notice }).waitFor();
            assert.match(await status.textContent(), /xp, yp, xlo, xhi, ylo, yhi/);
            assert.deepEqual(await settings(), [String(total), String(dt), "rungekutta"]);
            assert.ok(await field("csv").isDisabled());
            if (label === "oscillator") {
                await field("inspect").click();
                await status.filter({ hasText: es ? "cargado correctamente" : "loaded successfully" }).waitFor();
                assert.match(await status.textContent(), notice);
            }
            const simulate = async () => {
                await run.press("Enter");
                await status.filter({ hasText: rows + (es ? " muestras" : " samples") }).waitFor();
                return download(page, field("csv"));
            };
            const csv = await simulate();
            assert.match(await status.textContent(), notice);
            const exported = await download(page, field("ode"));
            assert.doesNotMatch(exported, /^@.*\b(?:xp|yp|xlo|xhi|ylo|yhi)=/im);
            assert.match(exported, /^@ total=.*meth=rungekutta,nout=1,maxstor=8002$/m);
            const lines = csv.trim().split(/\r?\n/);
            assert.equal(lines.length, rows + 1);
            assert.equal(Number(lines.at(-1).split(",")[0]), total);
            const base = path.join(artifacts, browser + "-axes-" + label);
            for (const [ext, value] of [[".ode", exported], [".csv", csv]]) {
                if (es) assert.equal(value, await fs.readFile(base + ext, "utf8"));
                else await fs.writeFile(base + ext, value);
            }
            if (label === "oscillator") {
                await upload(name, Buffer.from(exported));
                await restore.click();
                assert.equal(await simulate(), csv);
                assert.doesNotMatch(await status.textContent(), notice);
            }
        }
        const previous = await settings();
        for (const [extra, match] of [
            ["xp=x,XP=t", es ? /Línea 2.*único valor/ : /Line 2.*single value/],
            ["yp=x(t)", es ? /Línea 2.*nombres de columna/ : /Line 2.*column name/],
            ["xlo=1e309", es ? /Línea 2.*números finitos/ : /Line 2.*finite number/],
            ["xp=t,nout=2", es ? /Línea 2.*integración/ : /Line 2.*integration/],
            ["xhi=1,ds=.01", es ? /Línea 2.*integración/ : /Line 2.*integration/],
        ]) {
            await field("source").fill("x'=0\n@ total=5,dt=.1," + extra + "\ndone\n");
            await restore.click();
            await status.filter({ hasText: match }).waitFor();
            assert.deepEqual(await settings(), previous);
            assert.ok(await field("csv").isDisabled());
        }
    }
    console.log(browser + " reproduced nine original desktop grids and their exports in both languages.");
}

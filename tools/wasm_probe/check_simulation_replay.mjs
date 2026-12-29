// Restore controls only after an explicit request. Verify the raw samples,
// including a real adaptive integration and a map, in both languages.
import assert from "node:assert/strict";

export async function checkSimulationReplay(page, url, name, downloadText) {
    for (const es of [false, true]) {
        await page.goto(new URL(es ? "../learn/es/laboratorio/" : "", url).href);
        const panel = page.locator("#xpplab-browser");
        const field = name => panel.locator('[name="' + name + '"]');
        const status = panel.getByRole("status");
        const run = panel.locator('button[type="submit"]');
        const restore = panel.getByRole("button", { name: es ? "Aplicar ajustes del archivo" : "Apply file settings" });
        const upload = async source => {
            await field("model_file").setInputFiles({
                name: "test.ode", mimeType: "text/plain", buffer: Buffer.from(source),
            });
            await status.filter({ hasText: es ? "Archivo local abierto." : "The file is open locally." }).waitFor();
        };
        const apply = async () => {
            await restore.press("Enter");
            await status.filter({ hasText: es ? "Ajustes del archivo aplicados." : "File settings applied." }).waitFor();
        };
        const simulate = async count => {
            await run.press("Enter");
            await status.filter({ hasText: count + (es ? " muestras" : " samples") }).waitFor();
            return downloadText(page, field("csv"));
        };
        const settings = () => Promise.all(["total", "dt", "method"].map(key => field(key).inputValue()));
        const changed = ["1", "0.05", "rungekutta"];

        for (const method of ["rungekutta", "cvode"]) {
            await field("model").selectOption("harmonic");
            await field("total").fill("10");
            await field("dt").fill("0.02");
            await field("method").selectOption(method);
            const csv = await simulate(501);
            const [columns, ...samples] = csv.trim().split("\n");
            assert.equal(columns, "T,X,Y");
            assert.equal(samples.length, 501);
            if (method === "rungekutta") {
                for (const row of samples) {
                    const [t, x, y] = row.split(",").map(Number);
                    assert.ok(Math.max(Math.abs(x - Math.cos(t)), Math.abs(y + Math.sin(t))) < 1e-5);
                }
            }
            const ode = await downloadText(page, field("ode"));
            await field("model").selectOption("custom");
            await field("total").fill(changed[0]);
            await field("dt").fill(changed[1]);
            await field("method").selectOption(changed[2]);
            await upload(ode);
            assert.deepEqual(await settings(), changed);
            await apply();
            assert.deepEqual(await settings(), ["10", "0.02", method]);
            assert.ok(await field("csv").isDisabled());
            assert.equal(await simulate(501), csv);
        }

        for (const [options, match] of [
            ["total=2,dt=.5,dt=.1", es ? /Línea 2.*único valor/ : /Line 2.*single value/],
            ["total=1000,dt=.001", es ? /Aumenta el paso/ : /Use at least one/],
        ]) {
            await field("source").fill("x'=0\n@ " + options + "\ndone\n");
            await restore.click();
            await status.filter({ hasText: match }).waitFor();
            assert.deepEqual(await settings(), ["10", "0.02", "cvode"]);
            assert.ok(await field("csv").isDisabled());
        }

        // Localized number inputs must retain every supplied significant digit.
        const total = "1.4142135623730951", dt = "0.2213663239475123";
        await upload(`x'=0\n@ total=${total},dt=${dt},meth=rungekutta\ndone\n`);
        await apply();
        assert.deepEqual(await settings(), [total, dt, "rungekutta"]);
        assert.ok((await downloadText(page, field("ode"))).includes(`total=${total},dt=${dt},`));

        await upload("x(t+1)=1-x\ninit x=0\n@ total=13,dt=1,meth=discrete\ndone\n");
        await apply();
        assert.equal(await field("iterations").inputValue(), "13");
        const discrete = await simulate(14);
        assert.equal(discrete.trim(), ["T,X", ...Array.from({ length: 14 }, (_, i) => i + "," + i % 2)].join("\n"));
        const saved = await downloadText(page, field("ode"));
        await field("iterations").fill("3");
        await upload(saved);
        assert.equal(await field("iterations").inputValue(), "3");
        await apply();
        assert.equal(await simulate(14), discrete);

        // Failed file transactions must not evict the last valid run. Check
        // raw CR bytes before a textarea gets a chance to normalize them.
        const loaded = await field("source").inputValue();
        for (const [bytes, reason] of [
            [Buffer.from([0xf0, 0x80]), /UTF-8/],
            [Buffer.from("x'=0\rdone\r"), es ? /saltos de línea/ : /line endings/],
            [Buffer.from("x'=0\0\ndone\n"), es ? /sin formato/ : /plain text/],
            [Buffer.alloc(16385), /16 KiB/],
            [Buffer.from(" \t\n"), es ? /vacío/ : /empty/],
        ]) {
            await field("model_file").setInputFiles({ name: "broken.ode", mimeType: "text/plain", buffer: bytes });
            await status.filter({ hasText: reason }).waitFor();
            assert.ok(await field("csv").isEnabled());
            assert.equal(await field("source").inputValue(), loaded);
            assert.equal(await field("iterations").inputValue(), "13");
        }
        assert.equal(await downloadText(page, field("csv")), discrete);
        // Defer this read until after a real edit. The newer edit wins,
        // including the switch from discrete controls to continuous ones.
        await page.evaluate(() => {
            const read = File.prototype.arrayBuffer;
            File.prototype.arrayBuffer = async function () {
                File.prototype.arrayBuffer = read;
                const bytes = await read.call(this);
                await new Promise(resolve => { window.completeModelRead = resolve; });
                return bytes;
            };
        });
        await field("model_file").setInputFiles({ name: "slow.ode", mimeType: "text/plain", buffer: Buffer.from(saved) });
        await page.waitForFunction(() => Boolean(window.completeModelRead));
        const latest = "x'=-x\ninit x=2\ndone\n";
        await field("source").fill(latest);
        await page.evaluate(async () => {
            window.completeModelRead();
            await new Promise(resolve => requestAnimationFrame(resolve));
            delete window.completeModelRead;
        });
        assert.equal(await field("source").inputValue(), latest);
        assert.ok(await field("iterations").isHidden());
        assert.ok(await field("csv").isDisabled());
        await upload(saved);
        assert.equal(await field("model_file").inputValue(), "");
        await apply();
        assert.equal(await simulate(14), discrete);

        for (const [source, reason] of [
            ["x'=0\n@ total=2,toler=1e-4\n@ TOL=1e-6\ndone\n",
                es ? /Línea 3.*único valor/ : /Line 3.*single value/],
            ["x'=-gain*x\npar gain=1e-999\n@ total=2\ndone\n",
                es ? /Línea 2.*exponente/ : /Line 2.*exponent/],
        ]) {
            await field("source").fill(source);
            const before = await settings();
            await restore.click();
            await status.filter({ hasText: reason }).waitFor();
            assert.deepEqual(await settings(), before);
            assert.ok(await field("csv").isDisabled());
        }

        const log = panel.locator("[data-engine-log]");
        await field("source").fill("x'=100000\ndone\n");
        await field("method").selectOption("rungekutta");
        await field("total").fill("2");
        await field("dt").fill("0.05");
        await run.click();
        await status.filter({ hasText: es ? /Integración incompleta.*última muestra 0.*tiempo del integrador/ :
            /Integration incomplete.*X out of bounds.*last sample 0.*solver time/i }).waitFor();
        assert.ok(await field("csv").isDisabled());
        assert.equal(await log.isVisible(), es);
        if (es) {
            assert.match(await log.locator("pre").textContent(), /X out of bounds/i);
            assert.doesNotMatch(await status.textContent(), /out of bounds/i);
        }
        await field("source").fill("x'=0\ndone\n");
        assert.ok(await log.isHidden());
        await simulate(41);

        // Model symbols can have the same names as solver options. Check
        // both namespaces in the UI and in all of the downloaded samples.
        for (const method of ["rungekutta", "cvode"]) {
            const parameters = "par total=2,dt=3,nout=4,tol=.5,atol=.25,cvodeold=7";
            await upload(parameters + "\nx'=total+dt+nout+tol+atol+cvodeold\ninit x=0\n" +
                "@ total=.5,dt=.125,meth=" + method + ",tol=1e-8,atol=1e-10,cvodeold=0\ndone\n");
            await apply();
            assert.deepEqual(await settings(), ["0.5", "0.125", method]);
            const csv = await simulate(5);
            assert.equal(csv.trim(), ["T,X", ...Array.from({ length: 5 }, (_, i) =>
                i / 8 + "," + 16.75 * i / 8)].join("\n"));
            assert.equal(await panel.locator("[data-model-values] dd").last().textContent(),
                "total = 2, dt = 3, nout = 4, tol = 0.5, atol = 0.25, cvodeold = 7");
            if (method === "cvode")
                assert.match(await status.textContent(), es ?
                    /tolerancias CVODE corregidas \(relativa 1e-8, absoluta 1e-10\)/ :
                    /corrected CVODE tolerances \(relative 1e-8, absolute 1e-10\)/);
        }
        await upload("total'=dt\ndt'=0\ninit total=2,dt=3\n@ total=.5,dt=.125,meth=rungekutta\ndone\n");
        await apply();
        assert.equal((await simulate(5)).trim(), ["T,TOTAL,DT", ...Array.from({ length: 5 }, (_, i) =>
            i / 8 + "," + (2 + 3 * i / 8) + ",3")].join("\n"));
        await upload("par dt=3,total=2,nout=4\nx(t+1)=x+dt+total+nout\ninit x=0\n" +
            "@ total=4,dt=1,meth=discrete\ndone\n");
        await apply();
        assert.equal(await field("iterations").inputValue(), "4");
        assert.equal((await simulate(5)).trim(), "T,X\n0,0\n1,9\n2,18\n3,27\n4,36");
    }
    console.log(name + " reproduced RK4, CVODE and map downloads in both languages and verified recoverable native errors.");
}

// Exercise the real WebAssembly worker, keyboard controls, partial study
// export, cross-language replay and a visible integration failure.
import "./check_grid_contracts.mjs";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";

const [home, modules, output] = process.argv.slice(2);
const require = createRequire(path.resolve(modules, "package.json"));
const { chromium, firefox } = require("playwright");
const { source: axe } = require("axe-core");
await fs.mkdir(output, { recursive: true });

for (const [name, engine, options, viewport] of [
    ["chrome", chromium, { channel: "chrome" }, { width: 1366, height: 900 }],
    ["firefox", firefox, {}, { width: 393, height: 850 }],
]) {
    const browser = await engine.launch(options);
    try {
        const prefix = path.join(output, name + "-grid-");
        for (const es of [false, true]) {
            const page = await browser.newPage({ viewport, acceptDownloads: true });
            page.setDefaultTimeout(20000);
            const errors = [];
            page.on("pageerror", e => errors.push(e.message));
            const media = [];
            page.on("request", r => {
                if (/youtube|ytimg/.test(new URL(r.url()).hostname)) media.push(r.url());
            });
            await page.goto(new URL(es ? "learn/es/videoteca/" : "videos/", home).href);
            const card = page.locator("#study-wilson-cowan");
            for (const ext of ["ode", "ipynb"]) {
                const addr = await card.locator('[download="wilson_cowan.' + ext + '"]').evaluate(a => a.href);
                assert.ok((await page.request.get(addr)).ok());
            }
            await card.locator('a[href*="lesson=wilson_cowan"]').click();
            const panel = page.locator(".parameter-map");
            await panel.waitFor();
            const field = s => panel.locator(s);
            async function narrow() {
                await page.setViewportSize({ width: 320, height: 740 });
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
                const overflow = await panel.evaluate(el =>
                    [...el.querySelectorAll("table button, th, p")].filter(e => e.scrollWidth > e.clientWidth + 1 ||
                        (e.tagName === "BUTTON" && Math.min(e.clientWidth, e.clientHeight) < 24)).map(e => e.textContent));
                assert.deepEqual(overflow, []);
                await page.setViewportSize(viewport);
            }
            const picker = field("#grid-example"), status = panel.getByRole("status");
            const run = field("[data-run]"), open = field("#grid-file");
            const button = type => field('[data-download="' + type + '"]');
            const cell = i => field('[data-cell="' + i + '"]');
            const done = n => status.filter({ hasText: n + "/35 " }).waitFor();
            const complete = () => status.filter({ hasText: es ? "Mapa completo." : "Map complete." }).waitFor();
            const verified = () => status.filter({ hasText: es ? "Mapa guardado verificado." : "Saved map verified." }).waitFor();
            const upload = async record => {
                await open.setInputFiles({ name: "study.json", mimeType: "application/json",
                    buffer: Buffer.from(JSON.stringify(record)) });
            };
            const save = async (type, stem = "") => {
                const [file] = await Promise.all([page.waitForEvent("download"), button(type).click()]);
                const text = await fs.readFile(await file.path(), "utf8");
                if (stem) {
                    const target = prefix + stem + "." + type;
                    if (es) assert.equal(text, await fs.readFile(target, "utf8"), target);
                    else await fs.writeFile(target, text);
                }
                return text;
            };
            const route = lang => lang ? "learn/es/mapas-de-parametros/" : "lab/parameter-maps/";
            const counterpart = page.locator(".xl-language a[hreflang=" + (es ? "en" : "es") + "]");
            assert.equal(await picker.inputValue(), "wilson_cowan");
            assert.equal(await counterpart.evaluate(a => a.href), new URL(route(!es) + "?lesson=wilson_cowan", home).href);
            await picker.selectOption("harmonic");
            assert.equal(await counterpart.evaluate(a => a.href), new URL(route(!es) + "?lesson=harmonic", home).href);
            assert.equal(await field("[data-status=unrun]").count(), 35);
            await field("[data-row]").press("Enter");
            await done(7);
            assert.equal(await field("[data-status=unrun]").count(), 28);
            assert.match(await status.textContent(), es ? /parcial/ : /Partial/);
            const partial = JSON.parse(await save("json", "row"));
            assert.equal(partial.stop, "budget");
            assert.equal(partial.cells.filter(c => c.status === "measured").length, 7);
            await save("csv", "row");
            await save("py", "row");

            // Cancel through the visible button precisely after trial ten,
            // independent of worker speed or host load.
            await panel.evaluate(el => {
                const bar = el.querySelector("progress");
                const observer = new MutationObserver(() => {
                    if (bar.value !== 10) return;
                    observer.disconnect();
                    el.querySelector("[data-cancel]").click();
                });
                observer.observe(bar, { attributes: true, attributeFilter: ["value"] });
            });
            await run.press("Enter");
            await status.filter({ hasText: es ? "Cálculo cancelado." : "Calculation cancelled." }).waitFor();
            const stopped = JSON.parse(await save("json", "paused"));
            assert.equal(stopped.stop, "cancelled");
            assert.ok(stopped.cells.slice(10).every(c => c.status === "unrun" && c.value === null));
            assert.ok(stopped.cells.slice(0, 10).every(c => c.status === "measured"));
            await picker.selectOption("wilson_cowan");
            await open.setInputFiles(prefix + "paused.json");
            await verified();
            assert.equal(await picker.inputValue(), "harmonic");
            await run.press("Enter");
            await complete();
            await cell(0).focus();
            await cell(0).press("ArrowUp");
            await cell(7).press("ArrowRight");
            assert.equal(await cell(8).getAttribute("aria-pressed"), "true");
            assert.match(await field("[data-selected]").textContent(), /ω = 0\.75, X\(0\) = -0\.5/);
            assert.equal(await field("button[tabindex='0']").count(), 1);
            await narrow();
            const harmonic = JSON.parse(await save("json", "harmonic"));
            assert.deepEqual(harmonic.cells.slice(0, 10), stopped.cells.slice(0, 10));
            assert.equal(harmonic.selected, 8);
            for (const kind of ["csv", "py", "ode"]) await save(kind, "harmonic");
            for (const [index, measured] of harmonic.cells.entries()) {
                const omega = .5 + .25 * (index % 7), x0 = -.5 * (2 - Math.floor(index / 7));
                assert.equal(measured.status, "measured");
                assert.equal(measured.time, 8);
                assert.ok(Math.abs(measured.value - x0 * Math.cos(8 * omega)) < 2.5e-7);
            }
            const rejected = es ? /difieren|Abre un mapa/ : /differs|Choose a saved/;
            for (const change of [r => r.study.source += "# changed", r => r.engineSha256 = "0".repeat(64),
                r => r.cells[3].value += 1e-14, r => r.cells[5].diagnostics.solver_time = 7]) {
                const wrong = structuredClone(stopped);
                change(wrong);
                await upload(wrong);
                await status.filter({ hasText: rejected }).waitFor();
                assert.equal(await cell(8).getAttribute("aria-pressed"), "true");
                assert.equal(await field("[data-status=measured]").count(), 35);
            }
            await picker.selectOption("wilson_cowan");
            await run.click();
            await complete();
            await cell(20).click();
            assert.ok(await field("[data-trajectory]").isVisible());
            assert.equal((await field("polyline").getAttribute("points")).split(" ").length, 4097);
            assert.match(await field("[data-selected]").textContent(), /drive = 0\.09375, bias = 0/);
            await narrow();
            const rates = JSON.parse(await save("json", "wilson_cowan"));
            for (const kind of ["csv", "py", "ode"]) await save(kind, "wilson_cowan");
            assert.ok(rates.cells.every(c => c.status === "measured" && c.time >= 64 && c.time <= 128 &&
                c.diagnostics.samples === 4097 && c.value > 0 && c.value < 1));
            await picker.selectOption("harmonic");
            // Reopen the English Chrome archive on the phone and across languages.
            await open.setInputFiles(path.join(output, "chrome-grid-wilson_cowan.json"));
            await verified();
            assert.equal(await cell(20).getAttribute("aria-pressed"), "true");
            assert.equal(await picker.inputValue(), "wilson_cowan");
            await page.addScriptTag({ content: axe });
            for (const scheme of ["default", "slate"]) {
                // A closed navigation menu may suspend CSS transitions in Firefox.
                // Only inherited and local transitions can affect the map audit.
                await panel.evaluate(async (el, scheme) => {
                    document.body.setAttribute("data-md-color-scheme", scheme);
                    await new Promise(resolve => requestAnimationFrame(resolve));
                    const active = document.getAnimations().filter(a => {
                        const t = a.effect?.target;
                        return a instanceof CSSTransition && t instanceof Element && (el.contains(t) || t.contains(el));
                    });
                    await Promise.allSettled(active.map(a => a.finished));
                }, scheme);
                const issues = await panel.evaluate(async el =>
                    (await window.axe.run(el, { runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] }))
                        .violations.map(v => [v.id, v.nodes.map(n => [n.target, n.failureSummary])]));
                await panel.screenshot({ path: prefix + (es ? "es-" : "en-") + scheme + ".png",
                    style: ".md-header, .md-tabs, .md-top { visibility: hidden !important; }" });
                assert.deepEqual(issues, []);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
                assert.ok(await panel.evaluate(el => [...el.querySelectorAll("table button, th, p")].every(e =>
                    e.scrollWidth <= e.clientWidth + 1)));
            }
            const guidePage = await browser.newPage({ viewport });
            await guidePage.goto(new URL(es ? "learn/es/neurociencia/" : "learn/neuroscience/", home).href);
            const resource = guidePage.locator('.xl-companion a[href*="lesson=wilson_cowan"]');
            assert.equal(await resource.evaluate(a => a.href), new URL(route(es) + "?lesson=wilson_cowan", home).href);
            for (const ext of ["ode", "ipynb"]) {
                assert.equal(await guidePage.locator('[download="wilson_cowan.' + ext + '"]').count(), 1);
            }
            await guidePage.close();
            if (!es) {
                // A real native bound failure on the third trial must keep both
                // preceding observations and expose an empty, failed third cell.
                await page.route("**/grid-worker.mjs", async route => {
                    const source = await route.fetch();
                    const text = (await source.text()).replace("const code = wasm._xppe_run();",
                        'if (index === 2) check(call("xppe_set_number", "number", ["string", "number"], ["BOUND", .1]));\n' +
                        "const code = wasm._xppe_run();");
                    await route.fulfill({ response: source, body: text });
                });
                await picker.selectOption("harmonic");
                await run.click();
                await status.filter({ hasText: "A trial failed." }).waitFor();
                assert.ok(await button("py").isDisabled());
                const failed = JSON.parse(await save("json", "failed"));
                assert.equal(failed.stop, "failed");
                assert.equal(failed.cells[2].status, "failed");
                assert.match(failed.cells[2].error, /bound/i);
                assert.ok(failed.cells.slice(3).every(c => c.status === "unrun"));
                assert.match(await save("csv", "failed"), /1,3,1,-1,failed,,0\n1,4,1.25,-1,unrun,,0/);
                await page.unroute("**/grid-worker.mjs");
            }
            assert.deepEqual(errors, []);
            assert.deepEqual(media, []);
            console.log(name, es ? "es" : "en", "verified two parameter maps, interrupted replay, keyboard and accessibility.");
            await page.close();
        }
    } finally { await browser.close(); }
}

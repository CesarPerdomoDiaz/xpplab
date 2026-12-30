import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { outcome } from "../../docs/lab/assets/saddle-engine.mjs";
import { receiveDownload } from "./downloads.mjs";

const cases = [
    ["tilted", "completed", [65, 65, 65, 65], /3X \+ 4Y/],
    ["flip", "completed", [4, 4], /inverse map|aplicación inversa/],
    ["bounded", "partial", [37, 37, 19, 19], /BOUND/],
    ["neutral", "unresolved", [], /zero|cero/],
];

export async function checkSaddle(context, url, artifacts, name, _, setPalette, axe) {
    const binary = await context.request.get(new URL("assets/lab_engine.wasm", url).href);
    assert.ok(binary.ok());
    const sha = createHash("sha256").update(await binary.body()).digest("hex");
    await binary.dispose();
    for (const es of [false, true]) {
        const page = await context.newPage();
        const errors = [], lang = es ? "es" : "en";
        page.on("pageerror", e => errors.push(e.message));
        const panel = page.locator("#saddle-panel"), get = css => panel.locator(css);
        const select = get("#saddle-case"), slider = get("#saddle-index");
        const trace = panel.getByRole("button", { name: es ? "Calcular ramas" : "Trace branches" });
        try {
            await page.goto(new URL((es ? "../learn/es/laboratorio/" : "") + "#saddle", url).href);
            await trace.waitFor();
            await page.addScriptTag({ content: axe });
            assert.equal(await page.locator('.xl-language a[data-pair="lab"]').evaluate(a => a.hash), "#saddle");
            const main = page.locator("#xpplab-browser");
            await main.locator('button[type="submit"]').click();
            await main.locator('[name="csv"]:enabled').waitFor();
            const simulation = await main.getByRole("status").innerText();
            const model = await main.locator('[name="model"]').inputValue();
            for (const [scenario, result, lengths, meaning] of cases) {
                await select.selectOption(scenario);
                assert.ok(await get("[data-results]").isHidden());
                assert.ok(await get("[data-prediction]").innerText());
                await select.focus();
                await page.keyboard.press("Tab");
                assert.ok(await trace.evaluate(el => el === document.activeElement));
                await page.keyboard.press("Enter");
                await get("[data-results]:visible, [data-error]:visible").waitFor();
                assert.ok(await get("[data-error]").isHidden(), await get("[data-error] pre").textContent());
                assert.ok(await trace.evaluate(el => el === document.activeElement));
                await page.keyboard.press("Tab");
                assert.ok(await get(lengths.length ? "#saddle-side" : "[data-details] summary")
                    .evaluate(el => el === document.activeElement));
                const verdict = {
                    completed: es ? "Cálculo completo" : "Completed",
                    partial: es ? "Resultado parcial" : "Partial result",
                    unresolved: es ? "Sin determinar" : "Unresolved",
                }[result];
                assert.equal(await get("[data-verdict]").innerText(), verdict + " · " + lengths.length +
                    (es ? " ramas" : " branches"));
                assert.match(await get("[data-meaning]").innerText(), meaning);
                assert.match(await get("[data-spectrum]").innerText(), scenario === "flip" ?
                    es ? /multiplicadores/ : /multipliers/ : es ? /valores propios/ : /eigenvalues/);
                assert.equal(await get("[data-explorer]").isVisible(), !!lengths.length);
                assert.equal(await get('[data-download="csv"]').isEnabled(), !!lengths.length);
                await get("[data-details] summary").press("Enter");
                assert.equal(await get("[data-branches] li").count(), lengths.length);
                assert.match(await get("[data-evidence]").innerText(), /API \d+.*(residual|residuo) 0/);
                if (lengths.length) {
                    const map = scenario === "flip";
                    assert.equal(await get("svg .flow").count(), map ? 0 : 4);
                    assert.equal(await get("svg .iterate").count(), map ? 8 : 0);
                    assert.equal(await get("svg .start").count(), lengths.length);
                    const branch = get("#saddle-side");
                    assert.equal(await branch.locator("option").count(), lengths.length);
                    await branch.selectOption(String(lengths.length - 1));
                    const start = await get("svg .point").getAttribute(map ? "cy" : "cx");
                    await slider.press("End");
                    assert.equal(await slider.inputValue(), String(lengths.at(-1) - 1));
                    assert.notEqual(await get("svg .point").getAttribute(map ? "cy" : "cx"), start);
                    assert.equal(await slider.getAttribute("aria-valuetext"), await get("#saddle-point").innerText());
                    if (scenario === "bounded")
                        assert.match(await get("[data-stop]").innerText(), /BOUND.*-0[.,]0703125.*-0[.,]07421875.*-0[.,]25/);
                    await slider.press("Home");
                    await slider.press("ArrowRight");
                    assert.equal(await slider.inputValue(), "1");
                }
                for (const scheme of ["default", "slate"]) {
                    await setPalette(page, scheme);
                    const violations = await panel.evaluate(async el =>
                        (await window.axe.run(el, {
                            runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
                        })).violations.map(v => [v.id, v.nodes.map(n => [n.target, n.failureSummary])]));
                    assert.deepEqual(violations, []);
                    assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
                    if (scenario === "tilted") await get("figure").screenshot({
                        path: path.join(artifacts, [name, "saddle", lang, scheme].join("-") + ".png"),
                    });
                }
                async function save(extension) {
                    const script = extension === "py";
                    const filename = script ? "saddle.py" : "saddle-" + scenario + "." + extension;
                    const control = get('[data-download="' + extension + '"]');
                    const file = await receiveDownload(page, control, {
                        action: "Enter", artifact: filename, filename: script ? filename : undefined,
                    });
                    assert.equal(file.name, filename);
                    const dest = path.join(artifacts, name + "-" + filename);
                    if (es) assert.ok(file.bytes.equals(await fs.readFile(dest)), filename + " differs by language");
                    else await fs.writeFile(dest, file.bytes);
                    return file.bytes.toString("utf8");
                }
                const study = JSON.parse(await save("json"));
                assert.equal(study.scenario, scenario);
                assert.equal(study.outcome, result);
                assert.equal(study.engineSha256, sha);
                assert.deepEqual(study.branches.map(b => b.rows.length), lengths);
                assert.equal(study.source, await save("ode"));
                if (lengths.length) {
                    const rows = study.branches.flatMap(b => b.rows.map(r => [b.kind, b.side, b.diagnostics.status, ...r].join(",")));
                    assert.equal(await save("csv"), ["kind,side,status,T,X,Y", ...rows, ""].join("\n"));
                }
                if (scenario === "tilted") {
                    const size = page.viewportSize();
                    await page.setViewportSize({ width: 320, height: 640 });
                    assert.ok(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
                    await page.setViewportSize(size);
                    await save("py");
                    study.branches[0].diagnostics.solver_time = 0;
                    assert.equal(outcome(study), "partial");
                    study.branches[0].diagnostics.pair_visible = false;
                    assert.equal(outcome(study), "unresolved");
                }
            }
            // A second selection cancels an outstanding request without restoring stale results.
            await panel.evaluate(el => {
                el.querySelector("[data-trace]").click();
                const input = el.querySelector("#saddle-case");
                input.value = "flip";
                input.dispatchEvent(new Event("change"));
            });
            assert.ok(await get("[data-results]").isHidden());
            assert.equal(await get("[data-verdict]").textContent(), "");
            assert.equal(await main.getByRole("status").innerText(), simulation);
            assert.equal(await main.locator('[name="model"]').inputValue(), model);
            assert.deepEqual(errors, []);
        } catch (error) {
            console.error(name, lang, page.url());
            await page.screenshot({path: path.join(artifacts, name + "-saddle-failure.png")}).catch(() => {});
            throw error;
        } finally { await page.close(); }
    }
    console.log(name + " verified four bilingual saddle experiments, keyboard, WCAG checks and matching downloads.");
}

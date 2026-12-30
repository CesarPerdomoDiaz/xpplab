// Follow a real language switch. All replay assertions use numerical exports
// from this browser's first, English-language continuation run.
import assert from "node:assert/strict";
import path from "node:path";
import { checkOrbitFocus, inspectCycle } from "./check_floquet.mjs";

export async function checkBilingualContinuation({
    page, browser, name, url, output, axe, download, parseCsv, outbreak, clockRecord, radialBranches, radialMesh, lecar, torus,
}) {
    const panel = page.locator(".continuation-lab"), status = panel.getByRole("status");
    const route = new URL("../../learn/es/bifurcaciones/", url).href;
    const saved = await download("analysis", "budworm-selected");
    const chosen = JSON.parse(saved);
    assert.equal(chosen.version, 2);
    assert.equal(chosen.selected.type, "LP");
    assert.equal(chosen.selected.label, outbreak.filter(p => p.type === "LP")[1].label);
    assert.equal(chosen.endpoints.length, 1);
    assert.equal(chosen.endpoints[0].termination, chosen.terminations[0].reason);
    assert.equal(chosen.endpoints[0].termination, outbreak.at(-1).termination);
    assert.ok(outbreak.slice(0, -1).every(p => p.termination === ""));
    const counterpart = page.locator(".xl-language a[hreflang=es]");
    await counterpart.press("Enter");
    await page.waitForURL(route + "?lesson=budworm");
    await panel.locator("#lesson-guide").filter({ hasText: "Plaga forestal" }).waitFor();
    assert.equal(await page.locator("html").getAttribute("lang"), "es");

    const model = panel.getByLabel("Práctica", { exact: true });
    const sample = panel.getByLabel("Inspeccionar una muestra");
    const open = panel.getByLabel("Reabrir análisis guardado");
    const detail = panel.locator("[data-detail]");
    const file = (text, filename = "analysis.json") => ({
        name: filename, mimeType: filename.endsWith(".json") ? "application/json" : "text/plain", buffer: Buffer.from(text),
    });
    const reopen = async text => {
        await open.setInputFiles(file(text));
        await status.filter({ hasText: "Análisis guardado reproducido." }).waitFor();
    };
    await reopen(saved);
    assert.equal(await sample.inputValue(), String(chosen.view.index));
    assert.match(await detail.textContent(), /pliegue.*marginal/);
    assert.deepEqual(parseCsv(await download("diagram", "es-budworm")), outbreak);
    assert.equal(await download("analysis", "es-budworm"), saved);

    // Every visible sample can be reached without a pointer. Walk one step
    // and select the original LP by its plotted marker. No solver call here.
    let continuationWorkers = 0;
    page.on("worker", worker => { if (worker.url().includes("continuation-worker")) continuationWorkers++; });
    await panel.getByRole("button", { name: "Muestra anterior" }).press("Enter");
    assert.equal(await sample.inputValue(), String(chosen.view.index - 1));
    await panel.getByRole("button", { name: "Muestra siguiente" }).press("Enter");
    assert.equal(await sample.inputValue(), String(chosen.view.index));
    await sample.selectOption("0");
    const diagram = panel.locator("[data-diagram]");
    await diagram.scrollIntoViewIfNeeded();
    const [x, y] = await diagram.evaluate((svg, label) => {
        const marker = [...svg.querySelectorAll(".marker")].find(node => node.nextElementSibling.textContent === String(label));
        const box = marker.getBoundingClientRect();
        return [box.x + box.width / 2, box.y + box.height / 2];
    }, chosen.selected.label);
    await page.mouse.click(x, y);
    assert.equal(await sample.inputValue(), String(chosen.view.index));
    assert.equal(continuationWorkers, 0);
    await sample.selectOption(String(outbreak.length - 1));
    assert.match(await detail.textContent(), /Parada de la rama/);

    // Rejected files and cancellation must leave the previous form, selected
    // sample and its exported numbers intact, even across different models.
    const altered = JSON.parse(clockRecord);
    altered.selected.parameter += 0.01;
    await open.setInputFiles(file(JSON.stringify(altered)));
    await status.filter({ hasText: "difieren del análisis guardado" }).waitFor();
    assert.equal(await model.inputValue(), "scalar");
    assert.equal(await sample.inputValue(), String(outbreak.length - 1));
    await open.setInputFiles(file("{"));
    await status.filter({ hasText: "Formato de análisis no admitido" }).waitFor();
    await panel.getByLabel("Abrir .ode escalar").setInputFiles(file("#include external.ode\nx'=0\ndone\n", "bad.ode"));
    await status.filter({ hasText: "Línea 1" }).waitFor();
    assert.match(await status.textContent(), /inclusiones/);
    assert.deepEqual(parseCsv(await download("diagram", "es-retained")), outbreak);
    await panel.evaluate(el => {
        el.querySelector("form").requestSubmit();
        el.querySelector("[data-cancel]").click();
    });
    assert.match(await status.textContent(), /Continuación cancelada/);
    assert.equal(await sample.inputValue(), String(outbreak.length - 1));

    // Reopen the real imported radial cycle. The chosen orbit variable, the
    // period and every point must agree with the original English result.
    await reopen(clockRecord);
    assert.equal(await model.inputValue(), "planar");
    assert.equal(await sample.inputValue(), String(JSON.parse(clockRecord).view.index));
    assert.match(await panel.locator("[data-orbit-caption]").textContent(), /Y frente al tiempo/);
    assert.match(await panel.locator("[data-spectrum]").textContent(), /Multiplicadores de Floquet/);
    assert.deepEqual(parseCsv(await download("diagram", "es-clock")), radialBranches);
    assert.deepEqual(parseCsv(await download("orbit", "es-clock")), radialMesh);
    await panel.getByLabel("Variable del diagrama").selectOption("period");
    await panel.getByLabel("Rama visible").selectOption(String(radialBranches.at(-1).branch));
    const withFilter = await download("analysis", "es-clock-filtered");
    const filtered = JSON.parse(withFilter);
    assert.equal(filtered.view.variable, "period");
    assert.equal(filtered.view.branch, radialBranches.at(-1).branch);
    assert.equal(filtered.view.orbitVariable, "Y");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
    // The true period here is constant. Do not autoscale roundoff into
    // an apparent jump with every tick bearing the same label.
    const ticks = await diagram.locator("text[text-anchor=end]").allTextContents();
    assert.ok(ticks.length >= 3);
    assert.equal(new Set(ticks).size, ticks.length);
    assert.match(await status.textContent(), /equilibrios .*órbitas periódicas/);
    await panel.screenshot({
        path: path.join(output, name + "-es-planar.png"),
        style: ".md-header, .md-tabs, .md-top { visibility: hidden !important }",
    });

    await inspectCycle(panel, radialBranches[filtered.view.index], true);
    await page.addScriptTag({ content: axe });
    await page.addStyleTag({ content: "*, *::before, *::after { transition: none !important; }" });
    async function checkAccessibility(context) {
        for (const scheme of ["default", "slate"]) {
            await page.locator("body").evaluate((body, scheme) => body.setAttribute("data-md-color-scheme", scheme), scheme);
            const issues = await panel.evaluate(async el => (await window.axe.run(el, {
                runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
            })).violations.map(v => [v.id, v.nodes.map(n => n.target)]));
            assert.deepEqual(issues, [], name + " Spanish " + context + " " + scheme);
        }
    }
    await checkAccessibility("continuation");

    const source = panel.getByLabel("Código del modelo plano (.ode)");
    await source.fill(JSON.parse(clockRecord).source.replace("x^2", "x^9"));
    await status.filter({ hasText: /Línea 2.*potencias/ }).waitFor();
    assert.ok(await panel.locator("#auto-results").isHidden());
    await source.fill(JSON.parse(clockRecord).source);
    await panel.getByLabel("Límite inferior del parámetro").fill("0.1");
    await panel.getByRole("button", { name: "Continuar equilibrios" }).press("Enter");
    await status.filter({ hasText: "límites crecientes" }).waitFor();
    await panel.getByLabel("Límite inferior del parámetro").fill("-0.4");
    await panel.getByRole("button", { name: "Continuar equilibrios" }).press("Enter");
    await status.filter({ hasText: "muestras del diagrama" }).waitFor();
    await panel.getByRole("button", { name: "Continuar órbitas periódicas desde HB" }).press("Enter");
    await panel.locator("[data-orbit-panel]").waitFor();
    assert.deepEqual(parseCsv(await download("diagram", "es-rerun")), radialBranches);

    // Reopen the ordinary but unresolved Morris–Lecar cycle. Its raw sign,
    // the reason for withholding it and every numeric column survive translation.
    await reopen(lecar.saved);
    assert.equal(await sample.inputValue(), String(lecar.index));
    await inspectCycle(panel, lecar.diagram[lecar.index], true);
    assert.match(await detail.textContent(), /multiplicador de fase se aleja demasiado de \+1/);
    assert.match(await panel.locator("[data-raw-sign]").textContent(), /Lectura del motor · inestable/);
    assert.deepEqual(parseCsv(await download("diagram", "es-ambiguous")), lecar.diagram);
    const changed = JSON.parse(lecar.saved);
    changed.selected.floquet.flags = 0;
    await open.setInputFiles(file(JSON.stringify(changed)));
    await status.filter({ hasText: "difieren del análisis guardado" }).waitFor();
    assert.equal(await download("analysis", "es-retained-cycle"), lecar.saved);
    const first = lecar.diagram.findIndex(p => p.branch < 0);
    await sample.selectOption(String(first));
    await inspectCycle(panel, lecar.diagram[first], true);
    assert.match(await detail.textContent(), /Falta el espectro de multiplicadores/);
    await panel.getByRole("button", { name: "Muestra anterior" }).press("Enter");
    assert.ok(await panel.locator("[data-floquet]").isHidden());
    await panel.getByRole("button", { name: "Muestra siguiente" }).press("Enter");
    await inspectCycle(panel, lecar.diagram[first], true);

    await reopen(torus.saved);
    assert.equal(await model.inputValue(), "torus");
    await inspectCycle(panel, torus.diagram[torus.index], true);
    assert.match(await detail.textContent(), /integraciones independientes de las ecuaciones variacionales/);
    assert.deepEqual(parseCsv(await download("diagram", "es-torus")), torus.diagram);
    await checkAccessibility("independent checks");
    await checkOrbitFocus(panel);
    await panel.getByRole("button", { name: "Muestra anterior" }).press("Enter");
    await inspectCycle(panel, torus.diagram[torus.index - 1], true);
    assert.match(await detail.textContent(), /Estabilidad comprobada · estable/);
    const next = panel.getByRole("button", { name: "Muestra siguiente" });
    await next.press("Enter");
    await next.press("Enter");
    await inspectCycle(panel, torus.diagram[torus.index + 1], true);
    assert.match(await detail.textContent(), /Estabilidad comprobada · inestable/);

    // The counterpart must reflect the current lesson even after a selection
    // change. It must not contain the editor text or any other model inputs.
    await model.selectOption("period_doubling");
    assert.equal(await page.locator(".xl-language a[hreflang=en]").evaluate(a => a.href), url + "?lesson=period_doubling");
    await page.locator(".xl-language a[hreflang=en]").press("Enter");
    await page.waitForURL(url + "?lesson=period_doubling");
    assert.equal(await panel.getByLabel("Lesson", { exact: true }).inputValue(), "period_doubling");
    await panel.getByLabel("Reopen saved analysis").setInputFiles(file(withFilter));
    await status.filter({ hasText: "Saved analysis reproduced." }).waitFor();
    assert.equal(await panel.getByLabel("Diagram variable").inputValue(), "period");
    assert.equal(await panel.getByLabel("Visible branch").inputValue(), String(filtered.view.branch));
    assert.equal(await panel.getByLabel("Orbit variable").inputValue(), "1");
    assert.equal(await download("analysis", "en-roundtrip"), withFilter);

    const plain = await browser.newPage({ javaScriptEnabled: false });
    try {
        await plain.goto(route);
        assert.ok(await plain.locator(".continuation-lab").isHidden());
        for (const extension of ["ode", "ipynb"]) {
            const link = plain.locator('article a[download="budworm.' + extension + '"]');
            const address = new URL(await link.getAttribute("href"), plain.url());
            assert.equal((await plain.request.get(address.href)).status(), 200);
        }
        await plain.locator(".xl-language a[hreflang=en]").click();
        await plain.waitForURL(url);
        await plain.locator(".xl-language a[hreflang=es]").click();
        await plain.waitForURL(route);
    } finally { await plain.close(); }
    console.log(name + " passed bilingual continuation, numerical replay, selected endpoints, rejected files and keyboard/pointer checks.");
}

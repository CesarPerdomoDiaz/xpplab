// Shared by the local two-engine acceptance and the post-deployment browser jobs.
import {checkCycleIII} from "./cycle-iii-check.mjs";
import {checkCycleV} from "./cycle-v-check.mjs";
import {checkCycleIV} from "./cycle-iv-check.mjs";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {pathToFileURL} from "node:url";

export async function checkCycleII(page, compareC = true) {
    const comparisons = {};
    const run = async () => {
        await page.locator("#run").click();
        await page.waitForFunction(() => !document.querySelector("#run").disabled);
        assert.equal(
            await page.locator("#result").isVisible(), true, await page.locator("#status").textContent());
        return page.locator("#experiment").evaluate(a => fetch(a.href).then(r => r.json()));
    };
    const compareWithC = async key => {
        await page.locator("#analysis").selectOption("compare");
        const {comparison, observations} = await run();
        assert.equal(comparison.storageMismatches, 0);
        assert.ok(comparison.maxAbsolute < 1e-6 && comparison.cWorkerMs > 0 && comparison.rustWorkerMs > 0);
        comparisons[key] = {rows: observations.values.length, ...comparison};
    };
    await page.locator("#example").selectOption("oscillator");
    await page.locator("#parameters").fill("damp=0.4");
    const tr = await run();
    assert.deepEqual(tr.observations.names, ["time", "x", "v", "energy"]);
    assert.equal(tr.observations.values.length, 201);
    assert.ok(tr.observations.values.every(([, x, v, e]) => Math.abs(e - (x * x + v * v) / 2) < 1e-14));
    await page.locator("#axis").selectOption("1");
    await page.locator("#state").selectOption("2");
    assert.match(await page.locator("#plot").getAttribute("aria-label"), /v versus x/);
    await page.locator("#analysis").selectOption("equilibrium");
    const eq = (await run()).equilibrium;
    assert.equal(eq.stability, "stable");
    assert.ok(eq.residual <= 1e-10 && Math.abs(eq.eigenvalues[0][0] + 0.2) < 1e-8);
    await page.locator("#analysis").selectOption("refinement");
    await page.locator("#method").selectOption("euler");
    const refinement = await run();
    assert.ok(refinement.comparison.maxAbsolute > 0 && refinement.comparison.maxAbsolute < 0.02);
    await page.locator("#example").selectOption("map");
    await page.locator("#analysis").selectOption("trajectory");
    const map = await run(), values = map.observations.values;
    assert.equal(map.effectiveMethod, "discrete");
    assert.equal(values.length, 41);
    assert.equal(await page.locator("#axis").inputValue(), "cobweb");
    for (let i = 1; i < values.length; i++) {
        const x = values[i - 1][1];
        assert.equal(values[i][0], i);
        assert.ok(Math.abs(values[i][1] - 3.2 * x * (1 - x)) < 1e-14);
    }
    if (compareC) await compareWithC("logisticMap");
    await page.locator("#example").selectOption("logistic");
    await page.locator("#analysis").selectOption("trajectory");
    await page.locator("#method").selectOption("bs32");
    const adaptive = await run();
    assert.equal(adaptive.effectiveMethod,"bs32");
    assert.ok(Math.abs(adaptive.observations.values.at(-1)[1]-3/(1+2*Math.exp(-1)))<1e-5);
    await page.locator("#method").selectOption("source");
    if (compareC) await compareWithC("logisticGrowth");
    await page.locator("#analysis").selectOption("trajectory");
    return {
        oscillatorRows: tr.observations.values.length,
        stability: eq.stability,
        mapRows: values.length,
        comparedC: compareC,
        comparisons,
        cycleIII: await checkCycleIII(page), cycleIV: await checkCycleIV(page), cycleV: await checkCycleV(page)
    };
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
    const require = createRequire(import.meta.url), name = process.env.BROWSER_ENGINE || "chromium";
    const browser = await require(process.env.PLAYWRIGHT_MODULE || "playwright")[name].launch(
        {headless: true, executablePath: process.env.BROWSER_EXECUTABLE});
    try {
        const page = await browser.newPage();
        const response = await page.goto(process.argv[2]);
        assert.equal(response.status(), 200);
        const receipt = await checkCycleII(page);
        console.log(JSON.stringify({url: page.url(), browser: browser.version(), ...receipt}));
    } finally {
        await browser.close();
    }
}

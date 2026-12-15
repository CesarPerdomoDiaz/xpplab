import assert from "node:assert/strict";

export async function checkCycleIII(page) {
    const run = async () => {
        await page.locator("#run").click();
        await page.waitForFunction(() => !document.querySelector("#run").disabled);
        assert.equal(await page.locator("#result").isVisible(), true, await page.locator("#status").textContent());
        return page.locator("#experiment").evaluate(a => fetch(a.href).then(r => r.json()));
    };
    await page.locator("#example").selectOption("fold");
    const branch = (await run()).branch;
    assert.equal(branch.points.length, 41);
    const fold = branch.special.find(v => v.kind === "fold");
    assert.ok(fold && Math.abs(fold.point.parameter) < 1e-7);
    await page.locator("#example").selectOption("oscillator");
    await page.locator("#method").selectOption("dopri5");
    const adaptive = await run(), d = adaptive.diagnostics;
    assert.equal(adaptive.observations.values.length, 201);
    assert.equal(adaptive.rhsEvaluations, 1 + 6 * (d.accepted_steps + d.rejected_steps));
    const w = Math.sqrt(.99), expected = Math.exp(-.2) * (Math.cos(2*w) + .1 / w * Math.sin(2*w));
    assert.ok(Math.abs(adaptive.observations.values.at(-1)[1] - expected) < 2e-6);
    await page.locator("#example").selectOption("reset");
    const hybrid = await run();
    assert.equal(hybrid.diagnostics.dynamics, "hybrid");
    assert.ok(hybrid.observations.values.some(([t, x]) => t > 1 && x < .05));
    await page.locator("#source").fill("#include coefficients.inc\nx'=rate*x\ninit x=1\ndone");
    await page.locator("form details summary").click();
    await page.locator("#resources").setInputFiles({name:"coefficients.inc", mimeType:"text/plain", buffer:Buffer.from("par rate=-1\n")});
    const resource = await run();
    const hash = resource.diagnostics.dependencies["coefficients.inc"];
    assert.match(hash, /^[a-f0-9]{64}$/);
    assert.ok(Math.abs(resource.observations.values.at(-1)[1] - Math.exp(-2)) < 1e-8);
    await page.locator("#resources").setInputFiles([]);
    await page.locator("#source").fill("wiener noise\nx'=-x+noise\n@ meth=euler\ndone");
    await page.locator("#seed").fill("37");
    const first = await run(), second = await run();
    assert.equal(first.diagnostics.dynamics, "wiener");
    assert.equal(first.diagnostics.seed, 37);
    assert.deepEqual(first.observations, second.observations);
    await page.locator("#seed").fill("");
    await page.locator("form details summary").click();
    await page.locator("#example").selectOption("logistic");
    return {foldParameter:fold.point.parameter, branchPoints:branch.points.length,
            dopriRhs:adaptive.rhsEvaluations, resourceSha256:hash, stochasticRows:first.observations.values.length};
}

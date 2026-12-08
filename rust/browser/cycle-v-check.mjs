import assert from "node:assert/strict";

export async function checkCycleV(page) {
    const run = async analysis => {
        await page.locator("#analysis").selectOption(analysis);
        await page.locator("#run").click();
        await page.waitForFunction(()=>!document.querySelector("#run").disabled);
        assert.equal(await page.locator("#result").isVisible(),true,await page.locator("#status").textContent());
        const report = await page.locator("#experiment").evaluate(a=>fetch(a.href).then(r=>r.json()));
        assert.equal(report.science.backend,"rust");
        assert.match(report.science.source_sha256,/^[a-f0-9]{64}$/);
        assert.equal(report.science.source_sha256,report.diagnostics.source_sha256);
        assert.equal(report.effectiveMethod,report.science.method);
        assert.equal(report.science.termination,"completed");
        return report;
    };
    await page.locator("#example").selectOption("cycle");
    const mesh=await run("periodic-multiple");
    assert.ok(Math.abs(mesh.science.period-2*Math.PI)<1e-6);
    assert.ok(mesh.science.orbit.samples.length>10);
    await page.locator("#axis").selectOption("1");
    assert.match(await page.locator("#plot").getAttribute("aria-label"),/versus x/);
    const section=await run("section");
    assert.ok(Math.abs(section.science.mean_period-2*Math.PI)<1e-5);
    const adjoint=await run("phase-response");
    assert.ok(adjoint.science.normalization_error<1e-6);
    const drift=await run("phase-drift");
    assert.equal(drift.science.locks.length,2);
    assert.equal(drift.observations.values.length,5);
    const csv=await page.locator("#download").evaluate(a=>fetch(a.href).then(r=>r.text()));
    assert.match(csv,/^time,phase\n/);
    const spectrum=await run("spectrum");
    assert.ok(Math.abs(spectrum.science.rows.at(-1).rates.reduce((a,b)=>a+b,0)+2)<1e-5);
    const mimo=await run("mimo");
    assert.equal(mimo.science.frequency_response.length,3);
    await page.locator("#analysis").selectOption("spectrum");
    await page.locator("#science-duration").fill("100000");
    await page.locator("#run").click();
    await page.waitForFunction(()=>document.querySelector("#status").textContent.includes("8000"));
    assert.equal(await page.locator("#result").isVisible(),false);
    return {period:mesh.science.period,periodCrossings:section.science.mean_period,
        normalizationError:adjoint.science.normalization_error,locks:drift.science.locks,
        frequencySamples:mimo.science.frequency_response.length,lambda:spectrum.science.rows.at(-1).rates};
}

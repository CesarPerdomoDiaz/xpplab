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
    await page.locator("#rhs-evaluator").selectOption("register");
    const statistics=await run("statistics");
    assert.equal(statistics.science.rhs_evaluator,"register");
    assert.equal(statistics.science.histogram_counts.reduce((a,b)=>a+b),129);
    const study=await run("study");
    assert.equal(study.science.trials.length,3);
    const refinement=await run("convergence");
    assert.equal(refinement.science.levels.length,3);
    const amplitude=await run("phase-amplitude");
    assert.equal(amplitude.science.method,"first_order_unforced_recovery");
    const isochrons=await run("isochrons");
    assert.equal(isochrons.science.curves.length,2*isochrons.science.phases);
    assert.equal(new Set(isochrons.science.curves.map(c=>c.phase)).size,4);
    await page.locator("#rhs-evaluator").selectOption("stack");
    const mimo=await run("mimo");
    assert.equal(mimo.science.frequency_response.length,3);
    await page.locator("#analysis").selectOption("spectrum");
    await page.locator("#science-duration").fill("100000");
    await page.locator("#run").click();
    await page.waitForFunction(()=>document.querySelector("#status").textContent.includes("8000"));
    assert.equal(await page.locator("#result").isVisible(),false);
    await page.locator("#analysis").selectOption("trajectory");
    await page.locator("#source").fill("u(t)=1+int{u}\ninit u=1\n@ dt=.125,total=1\ndone");
    await page.locator("#method").selectOption("volterra");
    await page.locator("#dt").fill("0.125"); await page.locator("#steps").fill("8");
    await page.locator("#run").click();
    await page.waitForFunction(()=>!document.querySelector("#run").disabled);
    assert.equal(await page.locator("#result").isVisible(),true,await page.locator("#status").textContent());
    const integral=await page.locator("#experiment").evaluate(a=>fetch(a.href).then(r=>r.json()));
    assert.equal(integral.effectiveMethod,"volterra");
    assert.ok(Math.abs(integral.observations.values.at(-1)[1]-(1.0625/.9375)**8)<1e-10);
    return {volterraEndpoint:integral.observations.values.at(-1)[1],period:mesh.science.period,periodCrossings:section.science.mean_period,
        normalizationError:adjoint.science.normalization_error,locks:drift.science.locks,
        statisticRows:statistics.science.observations, studyTrials:study.science.trials.length, phaseCurves:isochrons.science.curves.length, frequencySamples:mimo.science.frequency_response.length,lambda:spectrum.science.rows.at(-1).rates};
}

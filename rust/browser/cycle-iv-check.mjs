import assert from "node:assert/strict";

export async function checkCycleIV(page) {
    const run=async()=>{
        await page.locator("#run").click();
        await page.waitForFunction(()=>!document.querySelector("#run").disabled);
        assert.equal(await page.locator("#result").isVisible(),true,await page.locator("#status").textContent());
        return page.locator("#experiment").evaluate(a=>fetch(a.href).then(r=>r.json()));
    };
    await page.locator("#example").selectOption("cycle");
    const orbit=(await run()).periodic;
    assert.equal(orbit.stability,"stable");
    assert.equal(orbit.times.length,257);
    assert.ok(Math.abs(orbit.period-2*Math.PI)<1e-6 && orbit.residual<1e-9);
    assert.ok(Math.abs(orbit.multipliers[1-orbit.neutral_index][0]-Math.exp(-4*Math.PI))<1e-9);
    assert.equal(await page.locator("#axis").inputValue(),"1");
    assert.equal(await page.locator("#state").inputValue(),"2");
    await page.locator("#analysis").selectOption("periodic-branch");
    await page.locator("#steps").fill("5");
    const branch=(await run()).periodic;
    assert.equal(branch.points.length,5);
    assert.equal(branch.termination,"completed");
    assert.equal(branch.source_sha256,orbit.source_sha256);
    for(const p of branch.points) assert.ok(Math.abs(p.maxima[0]**2-p.parameter)<1e-6);
    await page.locator("#example").selectOption("reset");
    await page.locator("#source").fill("x'=1\nglobal 1 x-.37 {arret=1}\n@ dt=.1,total=1\ndone");
    await page.locator("#dt").fill(".1");
    await page.locator("#steps").fill("10");
    await page.locator("#method").selectOption("dopri5");
    const hybrid=await run();
    assert.equal(hybrid.diagnostics.status,"event");
    assert.equal(hybrid.diagnostics.event_count,1);
    assert.ok(Math.abs(hybrid.diagnostics.solver_time-.37)<1e-7);
    await page.locator("#example").selectOption("logistic");
    return {period:orbit.period,neutralError:orbit.neutral_error,branchPoints:branch.points.length,
            terminalEventTime:hybrid.diagnostics.solver_time};
}

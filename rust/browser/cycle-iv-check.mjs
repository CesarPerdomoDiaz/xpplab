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
    assert.equal(hybrid.diagnostics.event_mode,"dopri5_dense");
    await page.locator("#source").fill("x'=1\nglobal 1 x-.37 {x=0}\n@ dt=.1,total=1\ndone");
    await page.locator("#method").selectOption("rk4");
    await page.locator("form details summary").click();
    await page.locator("#event-mode").selectOption("xppaut8");
    const historical=await run();
    assert.equal(historical.diagnostics.event_mode,"xppaut8_secant");
    assert.equal(historical.diagnostics.event_count,2);
    await page.locator("form details summary").click();
    await page.locator("#example").selectOption("logistic");
    await page.locator("#source").fill("par a=2,b=1\nf(z)=sqrt(a-b)+z\ntable tab % 3 0 2 f(t)\nx'=a+tab(0)\ninit x=1\n@ dt=.1,total=.2\ndone");
    await page.locator("#dt").fill(".1");
    await page.locator("#steps").fill("2");
    await page.locator("#parameters").fill("a=-1,b=-5");
    const coupled = await run();
    assert.ok(Math.abs(coupled.observations.values.at(-1)[1] - 1.2) < 1e-12);
    await page.locator("#parameters").fill("");
    await page.locator("#source").fill("x'=-x\ninit x=1\n@ meth=q,tol=1e-8,dtmin=1e-11,nout=3\ndone");
    await page.locator("#dt").fill(".25");
    await page.locator("#steps").fill("4");
    for (const selection of ["source","qualrk"]) {
        await page.locator("#method").selectOption(selection);
        const q=await run();
        assert.equal(q.effectiveMethod,"qualrk");
        assert.equal(q.diagnostics.tol,1e-8);
        assert.equal(q.diagnostics.nout,1);
        assert.equal(q.observations.values.length,5);
        assert.ok(Math.abs(q.observations.values.at(-1)[1]-Math.exp(-1))<2e-8);
    }
    await page.locator("#example").selectOption("reset");
    await page.locator("#example").selectOption("logistic");
    return {qualrk:true,coupledTableEndpoint:coupled.observations.values.at(-1)[1],period:orbit.period,neutralError:orbit.neutral_error,branchPoints:branch.points.length,
            historicalResets:historical.diagnostics.event_count,terminalEventTime:hybrid.diagnostics.solver_time};
}

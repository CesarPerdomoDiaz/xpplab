import assert from "node:assert/strict";
import { createRequire } from "node:module";

async function checkRestarts(page, run) {
    const first=await run("mesh-branch");
    const input=page.locator("#science-checkpoint");
    const status=page.locator("#status");
    const result=page.locator("#result");
    const submit=async () => {
        await page.locator("#run").click();
        await page.waitForFunction(()=>!document.querySelector("#run").disabled);
    };
    const checkpoint=first.science.checkpoint;
    assert.ok(checkpoint && first.science.checkpoint_index===3);
    await page.getByRole("button",{name:"Prepare restart from point 4"}).click();
    assert.equal(await input.inputValue(),checkpoint);
    assert.equal(await page.locator("#science-steps").evaluate(e=>e===document.activeElement),true);
    await page.locator("#science-remesh").fill("32");
    const resized=await run();
    assert.equal(resized.science.segments,32);
    assert.equal(resized.science.mesh_checks.length,2);
    assert.match(await page.locator("#measurement").textContent(),/16 to 32 intervals/);
    assert.ok(resized.science.mesh_checks[1].scaled_defect<resized.science.mesh_checks[0].scaled_defect);
    for (const p of resized.science.points) {
        assert.ok(Math.abs(p.period-2*Math.PI)<3e-5);
        for (const [x,y] of p.nodes) assert.ok(Math.abs(x*x+y*y-p.parameter)<2e-5);
    }

    const viewport=page.viewportSize();
    for (const [width,height] of [[393,850],[1366,900]]) {
        await page.setViewportSize({width,height});
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    if (viewport) await page.setViewportSize(viewport);
    if (process.env.AXE_MODULE) {
        const axe=createRequire(import.meta.url)(process.env.AXE_MODULE);
        await page.evaluate(axe.source);
        const violations=await page.evaluate(async ()=>(await window.axe.run(document)).violations);
        assert.deepEqual(violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),[]);
    }

    // Load only the checkpoint. Settings embedded in untrusted report JSON
    // cannot replace the original model or the user's parameter overrides.
    await page.locator("#analysis").selectOption("mesh-branch");
    await page.locator("#analysis").selectOption("mesh-restart");
    const file=page.locator("#restart-file");
    const load=async text=>file.setInputFiles({name:"experiment.json",mimeType:"application/json",
                                              buffer:Buffer.from(text)});
    await load("broken");
    await page.waitForFunction(()=>document.querySelector("#status").textContent==="The selected file is not valid JSON.");
    assert.equal(await input.inputValue(),"");
    await load(JSON.stringify({...first,parameters:"mu=3",source:"altered"}));
    await page.waitForFunction(()=>document.querySelector("#science-checkpoint").value.length>0);
    assert.equal(await input.inputValue(),checkpoint);
    const exact=await run();
    assert.deepEqual(exact.science.points[0],first.science.points.at(-1));
    await page.locator("#parameters").fill("mu=.5");
    await submit();
    assert.equal(await result.isHidden(),true);
    assert.match(await status.textContent(),/checkpoint source/);
    await page.locator("#parameters").fill("");
    await page.locator("#science-remesh").fill("128");
    await submit();
    assert.equal(await result.isHidden(),true);
    assert.match(await status.textContent(),/browser limit/);
    await page.locator("#science-remesh").fill("");
    await page.locator("#science-target-defect").fill("1e-6");
    const adapted=await run();
    const trial=adapted.science.mesh_checks.at(-1);
    assert.ok(trial.accepted && trial.scaled_defect<=1e-6 && trial.scaled_integrated_defect<=1e-6);
    await page.locator("#science-stability-grid").fill("2048");
    await submit();
    assert.match(await status.textContent(),/stability-grid exceeds the browser limit/);
    await page.locator("#science-stability-grid").fill("512");
    const stable=await run();
    assert.equal(stable.science.checkpoint,adapted.science.checkpoint);
    assert.ok(stable.science.planar_stability.points.every(p=>p.stability==="stable" && p.transverse_multiplier>0));
    assert.match(await page.locator("#measurement").textContent(),/4 stable, 0 unstable, 0 unresolved/);
    await page.locator("#analysis").selectOption("mesh-branch");
    await page.locator("#source").fill("par mu=-.2\ns=x*x+y*y\ng=mu+s-s*s\nx'=g*x-y\ny'=x+g*y\ninit x=.85065080835204,y=0\ndone");
    for (const [k,v] of Object.entries({steps:"10",segments:"32",ds:"-.025","turn-tol":"1e-6","stability-grid":"512"}))
        await page.locator("#science-"+k).fill(v);
    const localized=await run();
    const [turn]=localized.science.turn_localization.turns;
    assert.ok(turn.kind==="minimum" && turn.width<=1e-6);
    assert.ok(Math.abs(turn.point.parameter+.25)<2e-5);
    assert.match(await page.locator("#measurement").textContent(),/Mesh minimum/);
    const transverse=localized.science.planar_stability;
    assert.equal(transverse.points[0].stability,"stable");
    assert.equal(transverse.points.at(-1).stability,"unstable");
    const neutral=transverse.turns[0];
    assert.equal(neutral.stability,"unresolved");
    assert.equal(neutral.transverse_multiplier,null);
    assert.ok(Math.abs(neutral.fine.log_multiplier)<=neutral.log_resolution_margin);
    assert.match(await page.locator("#measurement").textContent(),/Transverse stability unresolved/);
    assert.match(await page.locator("#plot").getAttribute("aria-label"),/transverse_log_estimate versus parameter/);
    assert.equal(localized.observations.values[0][3],transverse.points[0].fine.log_multiplier);
    const csv=await page.locator("#download").evaluate(a=>fetch(a.href).then(r=>r.text()));
    assert.match(csv,/transverse_log_estimate,log_resolution_margin/);
    await page.locator("#planar-details summary").click();
    const estimates=page.locator("#planar-rows tr");
    assert.equal(await estimates.count(),11);
    assert.match(await estimates.last().textContent(),/Turn 1.*unresolved.*too close/);
    await page.setViewportSize({width:393,height:850});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    if (process.env.AXE_MODULE) {
        const violations=await page.evaluate(async ()=>(await window.axe.run(document)).violations);
        assert.deepEqual(violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),[]);
    }
    if (viewport) await page.setViewportSize(viewport);
    await page.locator("#science-stability-grid").fill("");
    await page.locator("#source").fill("par mu=-.2\ns=x*x+y*y\ng=mu+s-s*s\nw=1+.55*x*exp(-12*(s-.5)^2-1.6*(s-.5))\nx'=g*x-w*y\ny'=w*x+g*y\ninit x=.85065080835204,y=0\ndone");
    for (const [k,v] of Object.entries({steps:"12",grid:"128",tol:"1e-11",ds:"-.055",period:String(2*Math.PI),"guard-defect":"8.4e-5"}))
        await page.locator("#science-"+k).fill(v);
    const unresolved=await run(undefined,"turn_unresolved");
    assert.equal(unresolved.science.trace_termination,"completed");
    assert.equal(unresolved.science.turn_localization.turns.length,0);
    assert.deepEqual(unresolved.science.turn_localization.unresolved_bracket,[8,9]);
    assert.equal(unresolved.science.turn_localization.defect_checks[0].accepted,false);
    assert.match(await page.locator("#measurement").textContent(),/corrected turn/);
    await page.locator("#science-guard-defect").fill("9e-5");
    const verified=await run();
    assert.equal(verified.science.checkpoint,unresolved.science.checkpoint);
    assert.equal(verified.science.turn_localization.defect_checks[0].accepted,true);
    await page.locator("#source").fill("par mu=0\ng=.3*(1-x*x-y*y)\nw=1+mu*x\nx'=g*x-w*y\ny'=g*y+w*x\ninit x=1,y=0\ndone");
    for (const [k,v] of Object.entries({steps:"8",grid:"256",tol:"1e-11",ds:".25","guard-defect":"1e-4"}))
        await page.locator("#science-"+k).fill(v);
    const stopped=await run(undefined,"defect_limit");
    assert.ok(await page.locator("#planar-details").isHidden());
    assert.equal(await estimates.count(),0);
    assert.equal(stopped.science.checkpoint_index,2);
    assert.equal(stopped.science.defect_guard.checks.at(-1).accepted,false);
    assert.equal(stopped.science.defect_guard.suggested_intervals,64);
    assert.equal(stopped.science.turn_localization,null);
    assert.match(await page.locator("#measurement").textContent(),/rejected candidate is excluded/);
    await page.getByRole("button",{name:"Prepare restart from point 3"}).click();
    assert.equal(await page.locator("#science-remesh").inputValue(),"64");
    assert.equal(Number(await page.locator("#science-guard-defect").inputValue()),1e-4);
    const resumed=await run();
    assert.ok(resumed.science.defect_guard.checks.every(c=>c.accepted));
    assert.equal(resumed.science.segments,64);
    assert.ok(resumed.science.points[1].parameter>resumed.science.points[0].parameter);
    await page.locator("#science-guard-defect").fill("1e-20");
    const refused=await run(undefined,"defect_limit");
    assert.equal(refused.science.points.length,0);
    assert.equal(refused.science.checkpoint,null);
    assert.ok(await page.locator("#prepare-restart").isHidden());
    await page.locator("#example").selectOption("logistic");
    await page.locator("#example").selectOption("cycle");
    await page.locator("#analysis").selectOption("mesh-branch");
    const gap=page.locator("#science-min-half-period-separation");
    await gap.fill("1.94");
    await page.locator("#science-ds").fill("-.1");
    const limited=await run(undefined,"half_period_limit");
    const checks=limited.science.half_period_guard.checks;
    assert.equal(limited.science.checkpoint_index,0);
    assert.deepEqual(limited.observations.values.map(row=>row[3]),[checks[0].minimum]);
    assert.equal(limited.observations.names[3],"min_half_period_separation");
    assert.deepEqual(checks.map(s=>s.accepted),[true,false]);
    assert.match(await page.locator("#measurement").textContent(),/opposite mesh nodes/);
    await page.getByRole("button",{name:"Prepare restart from point 1"}).click();
    assert.equal(await gap.inputValue(),"1.94");
    const retry=await run(undefined,"half_period_limit");
    assert.deepEqual(retry.science.half_period_guard.checks, checks);
    assert.equal(retry.science.checkpoint,limited.science.checkpoint);
    await gap.fill("2.1");
    const rejected=await run(undefined,"half_period_limit");
    assert.equal(rejected.science.checkpoint,null);
    assert.ok(await page.locator("#prepare-restart").isHidden());
    assert.ok(await page.locator("#plot").isHidden());
    assert.ok(await page.locator("#download").isHidden());
    return {start:first.science.segments,resized:resized.science.segments,adapted:trial.intervals,
            minimum:turn.point.parameter,guardedPrefix:stopped.science.points.length,
            halfPeriodMinimum:checks[1].minimum,
            recoveredIntervals:resumed.science.segments,
            guardedTurn:verified.science.turn_localization.defect_checks[0].scaled_defect,
            planarTurn:neutral.stability,logMultiplier:neutral.fine.log_multiplier};
}

async function checkOrbitGuess(page,run,orbit,method) {
    await page.getByRole("button",{name:"Use orbit as a branch guess"}).click();
    assert.equal(await page.locator("#analysis").inputValue(),"mesh-branch");
    assert.equal(await page.locator("#science-method").inputValue(),method);
    assert.equal(await page.locator("#science-vary").evaluate(e=>e===document.activeElement),true);
    assert.ok(await page.locator("#mesh-seed-help").isVisible());
    const nodes=orbit.science.nodes;
    assert.equal(await page.locator("#science-nodes").inputValue(),nodes.map(row=>row.join(",")).join(";"));
    const times=method==="collocation"?orbit.science.normalized_edges:null;
    assert.equal(await page.locator("#science-knots").inputValue(),times?.join(",")??"");
    if (method==="collocation" && process.env.AXE_MODULE) {
        const axe=createRequire(import.meta.url)(process.env.AXE_MODULE);
        await page.evaluate(axe.source);
        const violations=await page.evaluate(async ()=>(await window.axe.run(document)).violations);
        assert.deepEqual(violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),[]);
    }
    const branch=await run();
    assert.deepEqual(branch.science.mesh_seed.nodes,nodes);
    assert.deepEqual(branch.science.mesh_seed.knots,times);
    assert.ok(branch.science.points.every(p=>Math.abs(p.period-2*Math.PI)<3e-5));
    assert.match(await page.locator("#measurement").textContent(),/supplied nodes/);
    if (times) {
        await page.getByRole("button",{name:"Prepare restart from point 4"}).click();
        const replay=await run();
        assert.deepEqual(replay.science.points[0],branch.science.points.at(-1));
        assert.deepEqual(replay.science.normalized_edges,times);
    }
    return nodes.length;
}

async function checkSwitch(page, run) {
    await page.locator("#example").selectOption("pitchfork");
    assert.equal(await page.locator("#analysis").inputValue(), "switch-equilibrium");
    const result = await run();
    const [minus, plus] = result.science.arms;
    assert.equal(result.science.family, "pitchfork_like");
    assert.deepEqual([minus.sign, plus.sign], [-1, 1]);
    assert.deepEqual([minus.parameter_direction, plus.parameter_direction], [1, 1]);
    assert.match(await page.locator("#plot").getAttribute("aria-label"), /Squares.*circles/);
    const details = page.locator("#switch-details");
    await page.locator("#switch-summary").click();
    assert.equal(await page.locator("#switch-rows tr").count(), 20);
    assert.match(await page.locator("#switch-head").textContent(), /da\/ds/);
    assert.equal(await page.locator("#download").getAttribute("download"), "equilibrium-arms.csv");
    const csv = await page.locator("#download").evaluate(a => fetch(a.href).then(r=>r.text()));
    const lines = csv.trim().split("\n");
    assert.equal(lines.length, 21);
    assert.match(lines[0], /arm_sign/);
    assert.equal(Number(lines[10].split(",")[2]), -1);
    assert.equal(Number(lines[11].split(",")[2]), 1);
    const language = page.locator("#switch-language");
    await language.selectOption("es");
    assert.match(await page.locator("#measurement").textContent(), /horquilla/);
    assert.match(await page.locator("#status").textContent(), /20 puntos corregidos/);
    assert.match(await page.locator("#endpoint").textContent(), /cuadrados.*círculos/);
    assert.match(await page.locator("#switch-rows").textContent(), /estable/);
    assert.equal(await page.locator("#switch-details").getAttribute("lang"), "es");
    const original = page.viewportSize();
    for (const [width,height] of [[393,850],[1366,900]]) {
        await page.setViewportSize({width,height});
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    }
    if (original) await page.setViewportSize(original);
    if (process.env.AXE_MODULE) {
        const axe=createRequire(import.meta.url)(process.env.AXE_MODULE);
        await page.evaluate(axe.source);
        const violations=await page.evaluate(async ()=>(await window.axe.run(document)).violations);
        assert.deepEqual(violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),[]);
    }
    const source = page.locator("#source"), slope = page.locator("#science-parent-slope");
    await source.fill("par a=-.4\nx'=x*(a-x)\ninit x=-.4\ndone");
    await slope.fill("1");
    const moving = await run();
    assert.equal(moving.science.family, "transcritical_like");
    for (const arm of moving.science.arms) {
        assert.equal(arm.parameter_direction, -arm.sign);
        assert.ok(arm.points.every(p=>Math.abs(p.state[0])<1e-12));
    }
    await page.locator("#science-steps").fill("13");
    await page.locator("#run").click();
    await page.waitForFunction(()=>!document.querySelector("#run").disabled);
    assert.match(await page.locator("#status").textContent(), /12 puntos/);
    assert.equal(await page.locator("#result").isVisible(), false);
    await page.locator("#science-steps").fill("12");
    await slope.fill("");
    await source.fill("par a=-.4\nx'=x*(a-x*x*x*x)\ndone");
    const unresolved = await run(undefined,"unresolved");
    assert.equal(unresolved.science.stage,"reduction");
    assert.equal(await details.isVisible(), false);
    assert.equal(await page.locator("#plot").isVisible(), false);
    assert.equal(await page.locator("#download").isVisible(), false);
    assert.equal(await page.locator("#experiment").isVisible(), true);
    assert.match(await page.locator("#measurement").textContent(), /tres escalas/);
    await language.selectOption("en");
    assert.match(await page.locator("#measurement").textContent(), /three displacement scales/);
    await source.fill("par a=-.4\nx'=x*(a-x*x)\ny'=(x-.125)*y\ndone");
    const partial = await run(undefined,"partial");
    assert.match(await page.locator("#measurement").textContent(), /unstable dimension/);
    const lengths = partial.science.arms.map(a=>a.points.length);
    assert.equal(lengths[0],12);
    assert.ok(lengths[1] > 1 && lengths[1] < lengths[0]);
    assert.equal(await page.locator("#switch-rows tr").count(), lengths[0] + lengths[1]);
    return {family:result.science.family, moving:moving.science.family,
        unresolved:unresolved.science.stage, partial:lengths};
}

async function checkDoubling(page, run) {
    await page.locator("#example").selectOption("flip");
    const language = page.locator("#switch-language");
    const parameters = page.locator("#parameters");
    const radius = page.locator("#science-verify-radius");
    const result = await run();
    const d = result.science;
    assert.equal(d.family, "supercritical_like");
    assert.equal(d.stability, "stable");
    assert.ok(Math.abs(d.period - 4*Math.PI) < 4e-8);
    assert.ok(Math.abs(d.orbit_parameter - .4025**2) < 1e-9);
    assert.equal(result.observations.values.length, 513);
    assert.equal(await page.locator("#state").inputValue(), "3");
    assert.match(await page.locator("#plot").getAttribute("aria-label"), /half-period/);
    await page.locator("#switch-summary").click();
    assert.equal(await page.locator("#switch-rows tr").count(), 16);
    await language.selectOption("es");
    assert.match(await page.locator("#measurement").textContent(), /supercrítico/);
    assert.match(await page.locator("#switch-head").textContent(), /Separación mínima/);
    assert.match(await page.locator("#plot").getAttribute("aria-label"), /medio periodo/);
    assert.equal(await page.locator("#switch-details").getAttribute("lang"), "es");
    const original = page.viewportSize();
    await page.setViewportSize({width:393, height:850});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth), true);
    if (process.env.AXE_MODULE) {
        const violations = await page.evaluate(async ()=>(await window.axe.run(document)).violations);
        assert.deepEqual(violations.map(v=>[v.id,v.nodes.map(n=>n.target)]), []);
    }
    if (original) await page.setViewportSize(original);
    await parameters.fill("sat=-1,A=.16");
    const sub = (await run()).science;
    assert.equal(sub.family, "subcritical_like");
    assert.equal(sub.stability, "unstable");
    assert.ok(Math.abs(sub.orbit_parameter - .3975**2) < 1e-9);
    assert.match(await page.locator("#measurement").textContent(), /subcrítico.*inestable/);
    const prepare = page.locator("#prepare-restart");
    assert.match(await prepare.textContent(), /órbita doble/);
    const source = await page.locator("#source").inputValue();
    await prepare.click();
    assert.equal(await page.locator("#source").inputValue(), source);
    assert.equal(await parameters.inputValue(), "sat=-1,a="+sub.orbit_parameter);
    assert.equal(await page.locator("#science-method").inputValue(), "multiple");
    assert.equal(await page.locator("#science-segments").inputValue(), "32");
    assert.equal(await page.locator("#science-ds").inputValue(), "-0.005");
    assert.equal(await page.locator("#science-ds").evaluate(e=>e===document.activeElement),true);
    const branch = (await run()).science;
    assert.equal(branch.parameter, "a");
    assert.equal(branch.mesh_seed.nodes.length, 32);
    assert.deepEqual(branch.mesh_seed.nodes, sub.samples.filter((_,i)=>i<512 && !(i%16)));
    assert.ok(Math.abs(branch.half_period_guard.target - .05)<1e-8);
    assert.ok(branch.half_period_guard.checks.every(c=>c.accepted));
    assert.ok(branch.points.at(-1).parameter < sub.orbit_parameter);
    for (const [j,p] of branch.points.entries()) {
        assert.ok(Math.abs(p.period - 4*Math.PI)<4e-8);
        const exact = 2*Math.sqrt(.4-Math.sqrt(p.parameter));
        assert.ok(Math.abs(exact-branch.half_period_guard.checks[j].minimum)<2e-7);
    }
    await page.locator("#example").selectOption("flip");
    await parameters.fill("sat=0");
    const neutral = (await run(undefined, "unresolved")).science;
    assert.equal(neutral.stage, "scaling");
    assert.equal(neutral.period, null);
    assert.match(await page.locator("#measurement").textContent(), /ley cuadrática/);
    assert.equal(await page.locator("#switch-rows tr").count(), 16);
    for (const id of ["plot", "download", "prepare-restart"])
        assert.equal(await page.locator("#"+id).isVisible(), false);
    await language.selectOption("en");
    assert.match(await page.locator("#measurement").textContent(), /resolution/);
    await parameters.fill("a=.1601");
    const offset = (await run(undefined, "unresolved")).science;
    assert.equal(offset.stage, "crossing");
    assert.equal(await page.locator("#switch-rows tr").count(), 10);
    await parameters.fill("");
    await radius.fill("");
    const plain = (await run()).science;
    assert.equal(plain.verification, undefined);
    assert.equal(await prepare.isVisible(), false);
    assert.deepEqual(plain.samples, d.samples);
    assert.equal(await page.locator("#switch-details").isVisible(), false);
    assert.match(await page.locator("#measurement").textContent(), /Single correction/);
    return {period:d.period, families:[d.family, sub.family], stops:[neutral.stage, offset.stage], mesh:branch.points.length};
}

export async function checkCycleV(page) {
    const run = async (analysis,termination="completed") => {
        if (analysis) await page.locator("#analysis").selectOption(analysis);
        await page.locator("#run").click();
        await page.waitForFunction(()=>!document.querySelector("#run").disabled);
        assert.equal(await page.locator("#result").isVisible(),true,await page.locator("#status").textContent());
        const report = await page.locator("#experiment").evaluate(a=>fetch(a.href).then(r=>r.json()));
        assert.equal(report.science.backend,"rust");
        assert.match(report.science.source_sha256,/^[a-f0-9]{64}$/);
        assert.equal(report.science.source_sha256,report.diagnostics.source_sha256);
        assert.equal(report.effectiveMethod,report.science.method);
        assert.equal(report.science.termination,termination);
        return report;
    };
    const switching=await checkSwitch(page,run);
    const doubling=await checkDoubling(page,run);
    await page.locator("#example").selectOption("cycle");
    const restart=await checkRestarts(page, run);
    const mesh=await run("periodic-multiple");
    assert.ok(Math.abs(mesh.science.period-2*Math.PI)<1e-6);
    assert.ok(mesh.science.orbit.samples.length>10);
    await page.locator("#axis").selectOption("1");
    assert.match(await page.locator("#plot").getAttribute("aria-label"),/versus x/);
    restart.shootingGuess=await checkOrbitGuess(page,run,mesh,"multiple");
    await page.locator("#analysis").selectOption("periodic-collocation");
    await page.locator("#science-redistributions").fill("1");
    restart.collocationGuess=await checkOrbitGuess(page,run,await run(),"collocation");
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
    await page.locator("#source").fill("x'=v\nv'=0\nbndry x-2\nbndry x'-5\ninit x=0,v=0\n@ dt=.1,total=1\ndone");
    const boundary=await run("bvp");
    assert.equal(boundary.science.status,"converged");
    assert.ok(Math.abs(boundary.science.states[0][1]-3)<1e-8);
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
    return {restart,switching,doubling,boundarySlope:boundary.science.states[0][1],volterraEndpoint:integral.observations.values.at(-1)[1],period:mesh.science.period,periodCrossings:section.science.mean_period,
        normalizationError:adjoint.science.normalization_error,locks:drift.science.locks,
        statisticRows:statistics.science.observations, studyTrials:study.science.trials.length, phaseCurves:isochrons.science.curves.length, frequencySamples:mimo.science.frequency_response.length,lambda:spectrum.science.rows.at(-1).rates};
}

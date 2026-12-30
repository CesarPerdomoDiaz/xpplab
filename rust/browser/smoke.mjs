import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { simulate } from "./engine.mjs";
import { switchGeometry } from "./equilibrium-switch.mjs";

const bytes = await readFile(process.argv[2]);
const { instance } = await WebAssembly.instantiate(bytes, {});
const wasm = instance.exports;
const model = "par rate=0.5, carrying=3\ninit x=1\nx'=rate*x*(1-x/carrying)\ndone";
const { csv, rhsEvaluations } = simulate(wasm, model, 0.01, 200);
const [header, ...rows] = csv.trim().split("\n");
assert.equal(header, "time,x");
assert.equal(rows.length, 201);
assert.equal(rhsEvaluations, 800);
let maxError = 0;
for (const [i, line] of rows.entries()) {
    const [t, x] = line.split(",").map(Number);
    assert.ok(Math.abs(t - i * .01) < 1e-13);
    maxError = Math.max(maxError, Math.abs(x - 3 / (1 + 2 * Math.exp(-.5 * t))));
}
assert.ok(maxError < 2e-11);
assert.throws(() => simulate(wasm, "wiener noise\n" + model, .01, 200));
assert.throws(() => simulate(wasm, model, .01, 8001));
assert.throws(() => simulate(wasm, "é".repeat(8193), .01, 1));
assert.throws(() => simulate(wasm, model, NaN, 1));
assert.equal(simulate(wasm, model, .01, 200).csv, csv);
const switched = (scienceOptions={}, source="par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n") =>
    simulate(wasm, source, .01, 1, {analysis:"switch-equilibrium",
        scienceOptions:{"--vary":"a", "--candidate":0, ...scienceOptions}}).science;
const pitchfork = switched({"--steps":12});
assert.equal(pitchfork.family,"pitchfork_like");
assert.equal(pitchfork.termination,"completed");
assert.deepEqual(pitchfork.arms.map(a=>[a.sign,a.parameter_direction]),[[-1,1],[1,1]]);
const armPoints = pitchfork.arms.flatMap(a=>a.points.map(p=>[p.parameter,p.state[0]]));
const paths = switchGeometry(pitchfork, armPoints, 0, 1);
assert.deepEqual(paths.critical,[[0,0]]);
assert.equal(paths.parent.length,7);
assert.equal(paths.arms.length,2);
for (const arm of paths.arms) {
    assert.equal(arm.samples.length,12);
    for (const [a,x] of arm.samples) {
        assert.ok(arm.sign*x>0);
        assert.ok(Math.abs(a-x*x)<2e-9);
    }
}
assert.deepEqual(switchGeometry(pitchfork,armPoints,0,2).parent,[]);
assert.throws(()=>switched({"--steps":13}),/12 points per arm/);
assert.throws(()=>switched({"--parent-slope":"1,0"}),/one finite parent slope/);
assert.equal(switched({},"par a=-.4\nx'=x*(a-x*x*x*x)\ndone").termination,"unresolved");
assert.deepEqual(switched({"--steps":12}),pitchfork);
const clock = "par a=1\nx'=a*x-y-(x*x+y*y)*x\ny'=x+a*y-(x*x+y*y)*y\ninit x=1,y=0\ndone\n";
const branch = (scienceOptions, source=clock) =>
    simulate(wasm, source, .01, 1, { analysis:"mesh-branch", scienceOptions }).science;
const seed = { "--method":"collocation", "--vary":"a", "--ds":.025, "--period":2*Math.PI,
               "--grid":256, "--segments":16 };
const whole = branch({...seed, "--steps":5});
const first = branch({...seed, "--steps":3});
const restart = {"--checkpoint":first.checkpoint, "--steps":3};
const tail = branch(restart);
assert.equal(tail.termination, "completed");
assert.deepEqual(tail.points, whole.points.slice(2));
assert.equal(tail.checkpoint, whole.checkpoint);
const refined = branch({...restart, "--remesh":32});
assert.equal(refined.segments, 32);
assert.ok(refined.mesh_checks[1].scaled_defect < refined.mesh_checks[0].scaled_defect);
for (const p of refined.points) {
    assert.ok(Math.abs(p.period - 2*Math.PI) < 3e-5);
    for (const [x,y] of p.nodes) assert.ok(Math.abs(x*x+y*y-p.parameter) < 2e-5);
}
assert.throws(() => branch(restart, clock + "\n"));
assert.throws(() => branch({...restart, "--remesh":128}));
assert.throws(() => branch({...restart, "--checkpoint":"a".repeat(8192)}));
assert.throws(() => branch({...restart, "--checkpoint":"a".repeat(22530)}));
assert.throws(() => branch({...restart, "--steps":13}));
assert.throws(() => branch({...restart, "--stability-grid":512, "--stability-blocks":2}),/browser/);
// The ordinary option budget stays at 8192 bytes. A legitimate full-state
// checkpoint for this five-dimensional control needs its own allowance.
const large = clock.replace("init", "u'=-u\nv'=-v\nw'=-w\ninit");
const largePrefix = branch({...seed, "--steps":1, "--segments":64}, large);
assert.ok(largePrefix.checkpoint.length > 8192);
const largeReplay = branch({"--checkpoint":largePrefix.checkpoint,"--steps":1}, large);
assert.deepEqual(largeReplay.points, largePrefix.points);
assert.throws(() => branch({...seed, "--vary":"a".repeat(8192)}));
assert.equal(branch(restart).checkpoint, tail.checkpoint);
const repeller="par a=2.5\ng=a*(x*x+y*y-1)\nx'=g*x-y\ny'=x+g*y\ninit x=1.001,y=0\ndone\n";
const setup={...seed,"--period":6.24,"--grid":1024,"--steps":2,"--segments":32};
const guesses=times=>times.slice(0,-1).map(t=>[1.001*Math.cos(2*Math.PI*t),1.001*Math.sin(2*Math.PI*t)]);
const times=Array.from({length:33},(_,i)=>i/32);
const knots=times.map(t=>t+.05*Math.sin(2*Math.PI*t));
const matrix=rows=>rows.map(row=>row.join(",")).join(";");
const guessed={...setup,"--nodes":matrix(guesses(knots)),"--knots":knots.join(",")};
assert.throws(()=>branch(setup,repeller),/nonfinite/);
const corrected=branch(guessed,repeller);
assert.equal(corrected.termination,"completed");
assert.deepEqual(corrected.mesh_seed.nodes,guesses(knots));
assert.deepEqual(corrected.normalized_edges,knots);
assert.ok(Math.abs(corrected.points[0].period-2*Math.PI)<2e-5);
const customRestart={"--checkpoint":corrected.checkpoint,"--steps":1};
assert.deepEqual(branch(customRestart,repeller).points[0],corrected.points.at(-1));
for (const key of ["--nodes","--knots"]) assert.throws(()=>branch({...customRestart,[key]:guessed[key]},repeller));
assert.throws(()=>branch({...guessed,"--method":"multiple"},repeller));
assert.throws(()=>branch({...guessed,"--knots":times.slice(1).join(",")},repeller));
assert.throws(()=>branch({...setup,"--nodes":"1,0;".repeat(2200)},repeller));
const shot=branch({...setup,"--method":"multiple","--nodes":matrix(guesses(times)),"--stability-grid":1024},repeller);
assert.ok(shot.planar_stability.points.every(p=>p.stability==="unstable"));
assert.throws(() => wasm.memory.grow(513), RangeError);
console.log(JSON.stringify({ engine: "Rust WebAssembly", rows: rows.length, rhsEvaluations, maxAnalyticalError: maxError }));

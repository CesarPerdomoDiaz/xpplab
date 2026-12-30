// Fast, deterministic checks. Run independently with Node or as the first
// part of the browser acceptance command. No solver or DOM is mocked here.
import assert from "node:assert/strict";
import { analysis, readAnalysis, verifyReplay } from "../../docs/lab/assets/continuation-analysis.mjs";
import { validateRequest } from "../../docs/lab/assets/continuation-models.mjs";
import { importedModel, scalarExample } from "../../docs/lab/assets/continuation-scalar.mjs";
import { stability } from "../../docs/lab/assets/continuation-plot.mjs";
import { cycleIssues, floquetRow, readFloquet, variationRow } from "../../docs/lab/assets/continuation-floquet.mjs";
import { summary } from "../../docs/lab/assets/continuation-text.mjs";
import { fileSettings, prepareFile, prepareSource, sourceFor } from "../../docs/lab/assets/models.mjs";

const settings = { model: "scalar", parameter: "a", source: scalarExample, seed: 0,
    lower: -.5, upper: .5, step: .012, limit: 50, hopf: 0, doubling: 0 };
const model = validateRequest(settings);
const rejected = (code, line) => error => error.code === code && error.line === line &&
    typeof error.es === "string" && error.es !== error.message;
assert.throws(() => validateRequest({ ...settings, model: ["hopf"] }), rejected("lesson"));
assert.throws(() => validateRequest({ ...settings, upper: -.2 }), rejected("bounds"));
const start = { model: "vanderpol", parameter: "mu", seed: 0, step: null, limit: 10, hopf: 0, doubling: 0, ntst: 64 };
assert.equal(validateRequest(start).start.X, 2.00862);
assert.equal(validateRequest({ ...start, seed: 2 }).start.X, 0);
for (const [invalid, code] of [
    [{ ntst: 32.5 }, "mesh"], [{ ntst: 1e9 }, "mesh"], [{ ntst: "64" }, "mesh"], [{ limit: 9 }, "mesh"],
    [{ parameter: "x" }, "seed"], [{ seed: 3 }, "seed"], [{ step: .02 }, "step"], [{ hopf: 1 }, "restart"],
    [{ doubling: 2 }, "restart"], [{ source: "x'=0" }, "unsupported_option"], [{ total: 99 }, "unsupported_option"],
]) assert.throws(() => validateRequest({ ...start, ...invalid }), rejected(code));
const shear = { model: "sheared", parameter: "a", seed: 0, step: null, limit: 17, hopf: 0, doubling: 0 };
assert.equal(validateRequest(shear).start.sense, -.03);
assert.equal(validateRequest({ ...shear, seed: 1 }).start.sense, 0);
for (const [invalid, code] of [
    [{ seed: 2 }, "seed"], [{ step: .02 }, "step"], [{ parameter: "sense" }, "seed"],
    [{ limit: 16 }, "point_limit"], [{ limit: 18 }, "point_limit"], [{ hopf: 2 }, "restart"],
    [{ sense: 1 }, "unsupported_option"], [{ crossing: { label: 2 } }, "unsupported_option"],
]) assert.throws(() => validateRequest({ ...shear, ...invalid }), rejected(code));
const population = { model: "wilson_cowan", parameter: "drive", seed: 0, step: .002, limit: 100, hopf: 0, doubling: 0 };
assert.equal(validateRequest(population).start.drive, -.08);
for (const [invalid, code] of [
    [{ parameter: "bias" }, "seed"], [{ seed: 1 }, "seed"], [{ step: .01 }, "step"],
    [{ limit: 101 }, "point_limit"], [{ start: { drive: .08 } }, "unsupported_option"],
    [{ numerics: { IAD: 3 } }, "unsupported_option"], [{ hopf: 2, doubling: 3 }, "restart"],
]) assert.throws(() => validateRequest({ ...population, ...invalid }), rejected(code));
for (const [invalid, code, line] of [
    ["#include local.ode\n" + scalarExample, "external", 1],
    ["# include local.ode\n" + scalarExample, "external", 1],
    ["# a comment ending in \\\n" + scalarExample, "external", 1],
    [scalarExample.replace("-.16", "1e-500"), "constant", 1],
    [scalarExample.replace("^2", "^9"), "power", 2],
    [scalarExample.replace("x-b", "q-b"), "expression", 2],
    [scalarExample + "par c=0", "after_done", 5],
    [scalarExample.replace("\n", "\r"), "source", undefined],
]) assert.throws(() => importedModel(invalid, "scalar"), rejected(code, line));

const measured = { branch: 1, point: -2, type: "", label: 0, parameter: -.16, periodic: 0, period: 0,
    low: [-.3], high: [-.3], real: [.45], imag: [0], nativeStability: "stable", termination: "" };
assert.equal(stability(measured), "stable");
for (const change of [{ type: "MX" }, { nativeStability: "unknown" }, { nativeStability: "unstable" },
    { real: [NaN] }, { imag: [NaN] }, { periodic: 1, real: [1] }]) {
    assert.equal(stability({ ...measured, ...change }), "unknown");
}
assert.equal(stability({ ...measured, real: [1.000002] }), "marginal");

// The phase estimate always occupies slot zero. A transverse +1 must
// never replace a badly resolved phase, even when AUTO's raw flag is set.
const band = 8 * Math.sqrt(Number.EPSILON);
const cycle = { ...measured, point: -2, branch: -1, periodic: 1, stable: 1, real: [1, .8], imag: [0, 0],
    floquet: readFloquet([0, 0, band, 1, .2, .8, 0]) };
assert.equal(stability(cycle), "stable");
assert.equal(stability({ ...cycle, guess: true }), "unknown");
assert.deepEqual(floquetRow(cycle), [0, 0, band, 1, .2, .8, 0, ""]);
assert.equal(stability({ ...cycle, point: 2, stable: 0, nativeStability: "unstable", real: [1, 1.2],
    floquet: readFloquet([0, 0, band, 1, .2, 1.2, 1]) }), "unstable");
const unresolved = { ...cycle, real: [1.02, 1], floquet: readFloquet([12, .02, .16, 1, 0, 1, 0]) };
assert.equal(stability(unresolved), "unknown");
assert.deepEqual(cycleIssues(unresolved), ["phase_error", "near_unit_circle"]);
assert.deepEqual(floquetRow(unresolved), [12, .02, .16, 1, 0, 1, 0, "phase_error|near_unit_circle"]);
for (const flags of [1, 2, 4, 8, 16, 32, 64, 128, 136, 256, 4096]) {
    const flagged = { ...cycle, floquet: { ...cycle.floquet, flags } };
    assert.equal(stability(flagged), "unknown");
    assert.equal(floquetRow(flagged)[0], flags);
}
assert.deepEqual(cycleIssues({ ...cycle, floquet: { ...cycle.floquet, flags: 136 } }),
    ["near_unit_circle", "unchecked_variation"]);
assert.deepEqual(cycleIssues({ ...cycle, floquet: { ...cycle.floquet, flags: 768 } }),
    ["disputed_variation", "unknown_flag"]);
for (const change of [{ floquet: undefined }, { type: "MX" }, { type: "LP" }, { stable: 0 },
    { nativeStability: "unknown" }, { real: [1, NaN] }, { imag: [] }])
    assert.equal(stability({ ...cycle, ...change }), "unknown");
for (const evidence of [{ phase_error: 1e-4 }, { gap: 1e-5 }, { nearest: 0 }, { nearest: 2 },
    { radius: NaN }, { outside: 1 }, { flags: null }])
    assert.equal(stability({ ...cycle, floquet: { ...cycle.floquet, ...evidence } }), "unknown");
assert.deepEqual(floquetRow({ ...cycle, floquet: readFloquet([2, NaN, NaN, NaN, NaN, NaN, NaN]) }),
    [2, "", "", "", "", "", "", "missing_spectrum"]);
assert.ok(floquetRow(measured).every(value => value === ""));
assert.ok(variationRow(cycle).every(value => value === ""));
const independent = [1e-9, 2e-10, 3e-10, 4e-10, .2, band, .8, 0, 5e-10, 1000];
const checked = { ...cycle, real: [1, .8, .7], imag: [0, 0, 0],
    floquet: readFloquet([0, 0, band, 1, .2, .8, 0], independent) };
assert.equal(stability(checked), "stable");
assert.deepEqual(variationRow(checked), independent);
for (const patch of [{ phase: 1e-4 }, { clearance: band }, { outside: 1 }, { evaluations: 0 }, { repeat: null }]) {
    const variation = { ...checked.floquet.variation, ...patch };
    assert.equal(stability({ ...checked, floquet: { ...checked.floquet, variation } }), "unknown");
}
assert.deepEqual(cycleIssues({ ...checked, floquet: cycle.floquet }), ["unchecked_variation"]);

const result = { settings, model, source: scalarExample, engineSha256: "a".repeat(64), initial: { X: -.25 },
    equilibrium: { state: [-.3], real: [-.8], imag: [0], residual: 0 }, parameters: model.values,
    numerics: { NMAX: settings.limit }, terminations: [{ action: "s", reason: "step_limit", points: 2 }],
    points: [{ ...measured, point: -1, real: [NaN], imag: [NaN] },
        { ...measured, type: "EP", label: 2, termination: "step_limit" }] };
const view = { index: 0, variable: "X", branch: 1, orbitVariable: "X" };
for (const choice of [undefined, view]) {
    const record = analysis(result, choice);
    const parsed = readAnalysis(JSON.stringify(record));
    assert.deepEqual(parsed.settings, settings);
    assert.equal(parsed.saved.version, choice ? 2 : 1);
    verifyReplay(parsed.saved, analysis(result, parsed.saved.view));
}
const saved = analysis(result, view);
assert.deepEqual(saved.selected.real, [null]);
assert.equal(saved.endpoints.length, 1);
for (const mutate of [
    record => { record.selected.high[0] += .01; },
    record => { record.endpoints[0].termination = "corrector_failure"; },
    record => { record.equilibrium.real[0] = 0; },
    record => { record.selected.real = [1]; },
]) {
    const altered = structuredClone(saved);
    mutate(altered);
    assert.throws(() => verifyReplay(altered, saved), rejected("mismatch"));
}
for (const change of [{ index: 5 }, { index: "0" }, { variable: "Y" }, { variable: "period" },
    { orbitVariable: "Q" }, { branch: -1 }]) {
    assert.throws(() => analysis(result, { ...view, ...change }), rejected("analysis"));
}
for (const reason of ["unknown", "corrector_failure", "cancelled", "numerical_failure", "new_reason"]) {
    const partial = { ...result, terminations: [{ reason }] };
    assert.match(summary(partial, false, saved), /^Partial result/);
    assert.doesNotMatch(summary(partial, false, saved), /reproduced/);
    assert.match(summary(partial, true, saved), /^Resultado parcial/);
}
assert.match(summary({ ...result, points: [{ ...measured, type: "MX" }] }, true), /^Resultado parcial/);

const ode = { model: "custom", source: "x'=-x\n@ total=+2,dt=.01,meth=cvode\ndone\n" };
assert.deepEqual(fileSettings(ode), { total: "2", dt: "0.01", method: "cvode" });
const discrete = { model: "custom", source: "x(t+1)=1-x\n@ total=30,meth=discrete,dt=1\ndone\n" };
assert.deepEqual(fileSettings(discrete), { iterations: "30" });
for (const input of [ode, discrete]) {
    const normalized = sourceFor({ ...input, ...fileSettings(input) });
    const reopened = { ...input, source: normalized };
    assert.equal(sourceFor({ ...reopened, ...fileSettings(reopened) }), normalized);
}
assert.throws(() => fileSettings({ ...ode, source: ode.source.replace("dt=.01", "dt=.01,dt=.02") }),
    rejected("duplicate", 2));
assert.throws(() => fileSettings({ ...ode, source: ode.source.replace("dt=.01", "dt=.0001") }),
    rejected("steps"));
assert.throws(() => fileSettings({ ...discrete, source: discrete.source.replace("dt=1", "dt=2") }),
    rejected("map_step"));
assert.throws(() => sourceFor({ ...ode, ...fileSettings(ode), source: "#\n".repeat(157) + "x'=-x\ndone\n" }),
    rejected("export_size"));
// Numeric constants must remain finite and nonzero literals cannot vanish.
for (const [source, code, line] of [
    ["par gain=1e-500\nx'=-gain*x", "constant", 1],
    ["x'=0\ninit x=-2E+999", "constant", 2],
    ["x'=-x+1e-500", "constant", 1],
    ["x(t+1)=.2e-999*x", "constant", 1],
    ["x'=0\n@ tol=1e-500", "tolerance", 2],
    ["x'=0\n@ tol=1e-6,TOLER=1e-4", "duplicate", 2],
    ["x'=0\n@ atoler=1e-8\n@ ATOL=1e-7", "duplicate", 3],
    ["x'=0\n@ cvodeold=1\n@ CvodeOld=0", "duplicate", 3],
]) {
    const input = { ...ode, iterations: "10", ...fileSettings(ode), source: source + "\ndone\n" };
    assert.throws(() => sourceFor(input), rejected(code, line));
}
assert.match(sourceFor({ ...ode, ...fileSettings(ode),
    source: "# 3e-500\nx'=rate1e999*x\npar rate1e999=0e-500\ndone\n" }), /rate1e999=0e-500/);
// Desktop plot options may describe the view without changing the model.
// Check mixed option lines, both input profiles and exact round trips.
const display = ["xp", "yp", "xlo", "xhi", "ylo", "yhi"];
for (const input of [ode, discrete]) {
    const source = input.source.replace("total=", "XP=t,yp=x,total=")
        .replace("done", "@ xlo=-.5,xhi=1e2,ylo=0,yhi=+3\ndone");
    const hinted = { ...input, source };
    const plan = prepareFile(hinted);
    assert.deepEqual(plan.settings, fileSettings(input));
    assert.deepEqual(plan.omittedAxes, display);
    const prepared = prepareSource({ ...hinted, ...plan.settings });
    assert.deepEqual(prepared.omittedAxes, display);
    assert.equal(prepared.source, sourceFor({ ...input, ...plan.settings }));
}
const mixed = { ...ode, source: ode.source.replace("done", "@ xp=t,yp=x,tol=1e-8,atol=1e-10\ndone") };
assert.match(sourceFor({ ...mixed, ...fileSettings(mixed) }), /^@ tol=1e-8,atol=1e-10$/m);
for (const [option, code] of [
    ["xP=x,xp=t","duplicate"], ["xlo=3,XLO=5","duplicate"], ["xp=x+1","axis"],
    ["yp=x(t)","axis"], ["xlo=NaN","axis"], ["yhi=1e309","axis"], ["yp=","axis"],
    ["xp=t,ds=.1","ode_options"], ["xp=t,bound=10","ode_options"],
    ["zp=x","ode_options"], ["yhi=1,maxstor=24001","ode_options"],
    ["yp=x,nout=2","ode_options"], ["xlo=0,parmin=-1","ode_options"],
]) {
    const input = { ...ode, source: ode.source.replace("done", "@ " + option + "\ndone") };
    assert.throws(() => fileSettings(input), rejected(code, 3));
    assert.throws(() => sourceFor({ ...input, ...fileSettings(ode) }), rejected(code, 3));
}
console.log("Passed local model, desktop axis, localized diagnostic, uncertainty, endpoint and replay contracts.");

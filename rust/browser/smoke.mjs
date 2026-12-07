import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { simulate } from "./engine.mjs";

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
assert.throws(() => wasm.memory.grow(513), RangeError);
console.log(JSON.stringify({ engine: "Rust WebAssembly", rows: rows.length, rhsEvaluations, maxAnalyticalError: maxError }));

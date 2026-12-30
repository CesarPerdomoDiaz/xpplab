// Check the stateful C API through the qualification module. The browser
// laboratory and the eleven-case command-line gate have separate targets.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";

if (process.argv.length !== 3) throw Error("Usage: node check_seed_replay.mjs engine_probe.mjs");
const { default: engine } = await import(pathToFileURL(process.argv[2]).href);
const seedError = /SEED must be an integer from 0 through 2147483646/;
const invalid = ["1.5", "bad", "-1", "2147483647"];

// Independent reference for ran1. JavaScript integers below 2^53 are
// exact, so direct modular multiplication suffices instead of Schrage's
// decomposition. The shuffle and the paired polar transform are explicit.
function reference(seed, noise) {
    const modulus = 2147483647;
    let state = seed || 1;
    const advance = () => state = 16807 * state % modulus;
    for (let j = 0; j < 8; j++) advance();
    const table = Array.from({ length: 32 }, advance).reverse();
    let previous = table[0];
    const uniform = () => {
        const index = Math.floor(previous / (1 + Math.floor((modulus - 1) / table.length)));
        previous = table[index];
        table[index] = advance();
        return Math.min(previous / modulus, 1 - 1.2e-12);
    };
    if (noise === "uniform") return [0, ...Array.from({ length: 6 }, () => Math.fround(uniform()))];
    const values = [0];
    let x = 0;
    while (values.length < 7) {
        const a = 2*uniform() - 1, b = 2*uniform() - 1;
        const radius = a*a + b*b;
        if (radius >= 1) continue;
        const factor = Math.sqrt(-2*Math.log(radius)/radius);
        for (const component of [b, a]) {
            x += factor * component * (noise === "wiener" ? Math.sqrt(.1) : .1);
            values.push(Math.fround(x));
        }
    }
    return values;
}

async function load(source, invalidFile = false) {
    const wasm = await engine({ print() {}, printErr() {} });
    wasm.FS.writeFile("/noise.ode", source);
    const call = (name, ...args) =>
        wasm.ccall("xppe_" + name, "number", args.map(value => typeof value), args);
    const error = () => wasm.ccall("xppe_error", "string", [], []);
    const rc = call("load", "/noise.ode", 0, 0);
    if (invalidFile) {
        assert.ok(rc < 0);
        assert.match(error(), seedError);
        return;
    }
    assert.equal(rc, 0, error());
    const buffer = wasm._malloc(8 * 8);
    assert.ok(buffer);
    return {
        run(column = 1) {
            assert.equal(call("run"), 0, error());
            const n = call("column", column, buffer, 8);
            assert.ok(n > 0, error());
            return Array.from(wasm.HEAPF64.slice(buffer / 8, buffer / 8 + n));
        },
        seed(value) { assert.equal(call("set", "seed", String(value)), 0, error()); },
        readSeed() {
            assert.equal(call("get", "seed", buffer), 0, error());
            return wasm.HEAPF64[buffer / 8];
        },
        preset(name) { assert.equal(call("apply_set", name), 0, error()); },
        reject() {
            for (const value of invalid) {
                assert.ok(call("set", "seed", value) < 0);
                assert.match(error(), seedError);
            }
            assert.ok(call("apply_set", "broken") < 0);
            assert.match(error(), seedError);
        },
        close() { wasm._free(buffer); },
    };
}

const wiener = "x'=w\nwiener w\n@ meth=euler,total=.3,dt=.1,seed=17\ndone\n";
for (const [noise, source] of [
    ["wiener", wiener],
    ["normal", "x'=normal(0,1)\n@ meth=euler,total=.3,dt=.1,seed=17\ndone\n"],
    ["uniform", "x'=ran(1)\n@ meth=discrete,total=3,seed=17\ndone\n"],
]) {
    const model = await load("set replay {seed=17}\nset broken {seed=-1}\n" + source);
    const first = model.run();
    assert.deepEqual(first, reference(17, noise).slice(0, 4));
    model.reject();
    const second = model.run();
    const uninterrupted = await load(source.replace("total=.3", "total=.6").replace("total=3", "total=6"));
    const whole = uninterrupted.run();
    assert.deepEqual(whole, reference(17, noise));
    uninterrupted.close();
    for (let i = 1; i <= 3; i++) {
        const increment = whole[i+3] - (noise === "uniform" ? 0 : whole[3]);
        // Only this subtraction uses two independently rounded output rows.
        assert.ok(Math.abs(increment - second[i]) < 1e-7);
    }
    for (const seed of [0, 1, 17, 2147483646]) {
        model.seed(seed);
        assert.deepEqual(model.run(), reference(seed, noise).slice(0, 4));
        model.preset("replay");
        assert.deepEqual(model.run(), first);
        assert.deepEqual(model.run(), second);
    }
    model.close();
    console.log(noise + " matched independent, continuous and explicitly reset draws");
}

for (const [declaration, column] of [["par seed=2\n", 1], ["seed'=0\ninit seed=2\n", 2]]) {
    const model = await load(declaration + "set uservalue {seed=-2.75}\n" + wiener);
    const plain = await load(wiener);
    assert.deepEqual(model.run(column), plain.run());
    model.seed(-1.25);
    assert.equal(model.readSeed(), -1.25);
    model.preset("uservalue");
    assert.equal(model.readSeed(), -2.75);
    assert.deepEqual(model.run(column), plain.run());
    model.close();
    plain.close();
}
for (const value of invalid) await load(wiener.replace("seed=17", "seed=" + value), true);
console.log("User input precedence and invalid option diagnostics passed");

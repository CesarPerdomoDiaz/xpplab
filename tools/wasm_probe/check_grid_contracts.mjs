// Guard against plausible-looking prefixes and mislabeled study files.
import assert from "node:assert/strict";
import { blank, coordinates, experiment, observe, readSnapshot, same, snapshot, toCSV } from "../../docs/lab/assets/grid-study.mjs";
import { pythonReplay } from "../../docs/lab/assets/grid-replay.mjs";

const rejected = error => error.code === "grid" && Boolean(error.es);
for (const id of ["custom", "__proto__", ["harmonic"], null]) assert.throws(() => experiment(id), rejected);
const s = experiment("harmonic");
for (const i of [-1, 0.5, 35]) assert.throws(() => coordinates(s, i), rejected);
assert.deepEqual(coordinates(s, 10), { row: 1, column: 3, x: 1.25, y: -.5 });
assert.match(experiment("harmonic", 10).source, /par omega=1\.25\ninit X=-0\.5,Y=0/);
const zero = new Float64Array(513);
const cols = [Float64Array.from(zero, (_, i) => i/64), zero, zero];
const info = { status: "completed", method: "rungekutta", nout: 1, trans: 0, start_time: 0, samples: 513,
    dt: 1/64, requested_end_time: 8, solver_time: 8, last_sample_time: 8, output_coordinate: "time",
    event: 0, poincare_mode: 0 };
const complete = observe(s, 17, info, cols);
assert.equal(complete.status, "measured");
assert.equal(complete.value, 0);
for (const change of [{ status: "event" }, { method: "cvode" }, { nout: 2 }, { trans: 1 }, { start_time: -1 },
    { samples: 512 }, { dt: .016 }, { requested_end_time: 9 }, { solver_time: 7 }, { last_sample_time: 7 },
    { output_coordinate: "map" }, { event: 1 }, { poincare_mode: 1 }]) {
    const cell = observe(s, 17, { ...info, ...change }, cols);
    assert.equal(cell.status, "unresolved");
    assert.equal(cell.value, null);
}
assert.equal(observe(s, 3, info, cols).status, "unresolved"); // wrong initial condition
for (const change of [c => c.pop(), c => c[0][70] = 0, c => c[1][12] = NaN, c => c[2] = c[2].slice(0, -1)]) {
    const copy = cols.map(c => c.slice());
    change(copy);
    assert.equal(observe(s, 17, info, copy).status, "unresolved");
}
const w = experiment("wilson_cowan");
const times = Float64Array.from({ length: 4097 }, (_, i) => i/32);
const u = new Float64Array(4097).fill(.25);
u[0] = Math.fround(.27);
u[2047] = .9; // outside the measurement window
u[2048] = u[4096] = .5;
const maximum = observe(w, 10, { ...info, dt: 1/32, samples: 4097,
    requested_end_time: 128, solver_time: 128, last_sample_time: 128 }, [times, u, new Float64Array(4097).fill(.25)]);
assert.equal(maximum.value, .5);
assert.equal(maximum.time, 64);

const data = { study: s, cells: blank(s), selected: 0, stop: "cancelled", engineSha256: "a".repeat(64) };
data.cells[0] = complete;
const file = snapshot(data);
assert.equal(readSnapshot(JSON.stringify(file)).attempted, 1);
assert.ok(same(file, structuredClone(file)));
assert.equal(toCSV(data).split("\n")[1], "1,1,0.5,-1,measured,0,0");
assert.equal(toCSV(data).split("\n")[2], "1,2,0.75,-1,unrun,,0");
for (const change of [x => x.extra = true, x => x.schema = 2, x => x.study.source += "# changed",
    x => x.study.dt *= 2, x => x.study.axes[1].values.reverse(), x => x.cells.pop(),
    x => x.selected = 35, x => x.cells[3] = complete, x => x.stop = "completed",
    x => x.cells[2].value = 0, x => x.engineSha256 = "stale"]) {
    const copy = structuredClone(file);
    change(copy);
    assert.throws(() => readSnapshot(JSON.stringify(copy)), rejected);
}
for (const status of ["failed", "unresolved"]) {
    data.stop = status;
    data.cells[1] = { status, value: null, diagnostics: null };
    assert.equal(readSnapshot(JSON.stringify(snapshot(data))).attempted, 2);
    assert.equal(toCSV(data).split("\n")[2], "1,2,0.75,-1," + status + ",,0");
    assert.throws(() => pythonReplay(data));
}
console.log("Passed map diagnostics, stored sampling grid, first maximum, missing cells and interrupted file checks.");

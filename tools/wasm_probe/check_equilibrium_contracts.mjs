// Synthetic ABI boundary checks only. Physical eigenvalues and roots are
// tested separately against equations and the downloaded native models.
import assert from "node:assert/strict";
import { recordCheck } from "../../docs/lab/assets/equilibrium.mjs";

const root = {
    apiVersion: 33, state: [0, 0],
    native: { real: [-1, -2], imag: [0, 0] },
    checked: { real: [-1, -2], imag: [0, 0] },
    evidence: [0, 0, 0, 0, .5, 0, 0, 1e-5, 1, 2, 0, 1],
};

const record = input => recordCheck(input, [1, 2], [1, 2], [.1, 0]);
const flags = n => ({ ...root, evidence: [n, ...root.evidence.slice(1)] });
const ok = record(root);
assert.equal(ok.stability, "stable");
assert.equal(ok.driftFromFirst, .1);
assert.equal(ok.displacementFromSample, 2);
assert.equal(ok.type, "real");
for (let mask = 1; mask < 256; ++mask) {
    const item = record(flags(mask));
    assert.equal(item.stability, mask === 64 ? "stable" : "unresolved", String(mask));
    assert.equal(item.type, "unresolved");
}
for (const flag of [1, 128]) {
    const item = record({ ...root, checked: { real: [null, null], imag: [null, null] },
        evidence: [flag, ...Array(11).fill(null)] });
    assert.equal(item.stability, "unresolved");
    assert.equal(item.checks.residualInf, null);
    assert.equal(item.checks.stableCount, null);
}
for (const index of [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]) {
    const evidence = [...root.evidence];
    evidence[index] = null;
    assert.equal(record({ ...root, evidence }).stability, "unresolved");
}
assert.equal(record({ ...root, checked: { real: [1, 2], imag: [0, 0] } }).stability, "unresolved");
assert.equal(record({ ...root, checked: { real: [-1e-10, -2], imag: [0, 0] } }).stability, "unresolved");
assert.throws(() => record({ ...root, apiVersion: 32 }));
const cluster = [...root.evidence];
cluster[11] = 0;
assert.equal(record({ ...root, evidence: cluster }).type, "unresolved");
const conflict = [...root.evidence];
conflict[8] = 0;
assert.equal(record({ ...root, evidence: conflict }).stability, "unresolved");
assert.throws(() => record({ ...root, native: { real: [0, NaN], imag: [0, 0] } }));
assert.throws(() => record({ ...root, state: [1, Infinity] }));
assert.throws(() => record({ ...root, evidence: [] }));
assert.throws(() => record(flags(256)));
assert.throws(() => record(flags(null)));

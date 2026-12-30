import { recordCheck } from "./equilibrium.mjs";
import { sourceFor } from "./models.mjs";

// Keep this exercise separate from arbitrary local models and map fields.
// Both saddle files come from tests/models at link time.
export function saddleSource(wasm, scenario) {
    switch (scenario) {
        case "tilted":
        case "bounded": return wasm.FS.readFile("/tilted_saddle.ode", { encoding: "utf8" });
        case "flip": return wasm.FS.readFile("/flip_saddle.ode", { encoding: "utf8" });
        case "neutral": return sourceFor({
            model: "harmonic", par_omega: "1", init_X: "0", init_Y: "0",
            method: "rungekutta", total: ".25", dt: ".00390625",
        });
        default: throw Error("Unknown saddle exercise.");
    }
}

export function outcome({ equilibrium, branches, discrete }) {
    if (equilibrium.stability !== "saddle" || equilibrium.type !== "real" || equilibrium.checks.flags ||
        !branches.length || branches.some(b => b.diagnostics.pair_visible !== true)) return "unresolved";
    // A verified, isolated real direction needs both sides. A forward map
    // has no backwards branch. Never treat a numerical prefix as a full run.
    if (branches.filter(b => b.kind === "unstable").length !== 2 ||
        branches.filter(b => b.kind === "stable").length !== (discrete ? 0 : 2)) return "partial";
    return branches.every(({ code, diagnostics: d, rows }) =>
        code === 0 && d.status === "completed" && !d.message && rows.length === (discrete ? 4 : 65) &&
        d.requested_end_time === d.solver_time && d.solver_time === d.last_sample_time) ? "completed" : "partial";
}

export function traceSaddle(wasm, checked, solve, scenario) {
    const discrete = scenario === "flip", guess = [0, 0];
    const options = scenario === "bounded" ? { bound: .00045 } : {};
    if (options.bound) checked(wasm.ccall("xppe_set_number", "number", ["string", "number"], ["bound", options.bound]));
    const equilibrium = recordCheck(solve(wasm, checked, guess), guess, guess, null, discrete);
    if (equilibrium.apiVersion < 37) throw Error("This exercise requires engine API 37.");
    const study = { schema: "xpplab.browser-saddle", version: 1, scenario, discrete, options, equilibrium, branches: [] };
    if (equilibrium.stability === "saddle" && equilibrium.type === "real" && !equilibrium.checks.flags) {
        const n = checked(wasm._xppe_manifold_count());
        if (n > (discrete ? 2 : 4) || n % 2) throw Error("Unexpected number of saddle branches.");
        const dest = wasm._malloc(66 * 8);
        if (!dest) throw Error("No memory for a saddle branch.");
        try {
            for (let k = 0; k < n; ++k)
                study.branches.push(branch(wasm, checked, k, dest, discrete));
        } finally { wasm._free(dest); }
    }
    return { ...study, outcome: outcome(study) };
}

// Each call replaces the native table and its diagnostics. Snapshot both
// before tracing the next side, including any points retained at BOUND.
function branch(wasm, checked, k, dest, discrete) {
    wasm.HEAP32[dest / 4] = 0;
    const code = wasm._xppe_manifold(k, dest);
    if (code !== -7) checked(code); // XPPE_ERR_BOUND
    const direction = wasm.HEAP32[dest / 4];
    const kind = direction === 1 ? "unstable" : "stable";
    const d = JSON.parse(wasm.ccall("xppe_run_diagnostics", "string", ["number"], [0]));
    const n = checked(wasm._xppe_rows());
    if (!d || Math.abs(direction) !== 1 || (discrete && direction < 0) || d.manifold !== kind ||
        d.output_coordinate !== (discrete ? "iteration" : "time") || d.samples !== n ||
        !n || n > (discrete ? 4 : 65) || d.start_time !== 0 || !Number.isFinite(d.solver_time) ||
        d.dt !== (discrete ? 1 : direction / 256) || d.requested_end_time !== (discrete ? 3 : direction / 4))
        throw Error("Inconsistent branch diagnostics.");
    const rows = Array.from({ length: n }, () => []);
    for (let col = 0; col < 3; ++col) {
        if (checked(wasm._xppe_column(col, dest + 8, n)) !== n) throw Error("Incomplete saddle output.");
        rows.forEach((row, i) => row.push(wasm.HEAPF64[dest / 8 + 1 + i]));
    }
    if (rows.some((row, i) => !row.every(Number.isFinite) || row[0] !== i * d.dt) ||
        rows.at(-1)[0] !== d.last_sample_time) throw Error("Invalid saddle samples.");
    return { kind, side: 1 + k % 2, code, diagnostics: d, rows };
}

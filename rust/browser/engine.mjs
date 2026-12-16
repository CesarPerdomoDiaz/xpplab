export function simulate(wasm, source, dt, steps, options = {}) {
    if (typeof source !== "string" || source.length > 16384) throw Error("Source exceeds 16 KiB.");
    if (!(Number.isFinite(dt) && (dt > 0 || (["branch","periodic-branch"].includes(options.analysis) && dt < 0))) || !Number.isInteger(steps) || steps < 1 || steps > 8000) {
        throw Error("Use a positive step size and 1 to 8000 steps.");
    }
    const bytes = new TextEncoder().encode(source);
    if (bytes.length > 16384) throw Error("UTF-8 source exceeds 16 KiB.");
    wasm.xpplab_web_reset();
    for (const byte of bytes) {
        if (!wasm.xpplab_web_push(byte)) throw Error("The numerical engine refused this source.");
    }
    if (options.evaluator==="register" && !wasm.xpplab_web_input(5,1)) throw Error("Register evaluator unavailable.");
    if (options.evaluator && !["stack","register"].includes(options.evaluator)) throw Error("Unknown RHS evaluator.");
    const overrides = options.parameters || "";
    if (typeof overrides !== "string" || overrides.length > 1024) throw Error("Parameter overrides exceed 1024 characters.");
    for (const byte of new TextEncoder().encode(overrides)) {
        if (!wasm.xpplab_web_override_byte(byte)) throw Error("Parameter overrides must be short ASCII assignments.");
    }
    const methods = ["source", "rk4", "euler", "modeuler", "discrete", "bs32", "dopri5", "qualrk", "volterra"];
    const method = methods.indexOf(options.method || "source");
    if (method < 0) throw Error("Unknown numerical method.");
    if (options.seed != null && (!Number.isInteger(options.seed) || options.seed < 1 || options.seed > 2147483646 || !wasm.xpplab_web_seed(options.seed)))
        throw Error("Seed must be an integer from 1 to 2147483646.");
    const send = (field, text, limit) => {
        if (typeof text !== "string" || text.length > limit) throw Error("Resource or parameter exceeds its limit.");
        for (const byte of new TextEncoder().encode(text))
            if (!wasm.xpplab_web_input(field, byte)) throw Error("Invalid or oversized local input.");
    };
    const resources = options.resources ?? [];
    if (!Array.isArray(resources) || resources.length > 8) throw Error("Select at most eight local resource files.");
    for (const {name, content} of resources) {
        send(1, name, 192);
        send(2, content, 16384);
        if (!wasm.xpplab_web_input(3, 0)) throw Error("Invalid local resource.");
    }
    const advanced = new Set(["bvp","mesh-branch","switch-equilibrium","study","convergence","statistics","phase-amplitude","isochrons","periodic-double","spectrum","phase-response","phase-interaction","phase-drift","hopf","hopf-orbit","section","mimo","periodic-multiple","periodic-collocation"]);
    const analysis = advanced.has(options.analysis) ? 5 : ({equilibrium:1, branch:2, periodic:3, "periodic-branch":4})[options.analysis] ?? 0;
    if (analysis === 2 || analysis === 4) send(0, options.vary, 10);
    if (analysis === 5) {
        const parts = [options.analysis];
        for (const [k,v] of Object.entries(options.scienceOptions ?? {})) {
            if (!/^--[a-z]+(?:-[a-z]+)*$/.test(k) || String(v).includes("\0")) throw Error("Invalid scientific option.");
            parts.push(k,String(v));
        }
        const checkpoint=options.analysis==="mesh-branch" ? options.scienceOptions?.["--checkpoint"] : null;
        if (checkpoint != null && (typeof checkpoint!=="string" || checkpoint.length>22528 ||
            checkpoint.length%2 || !/^[0-9a-f]+$/i.test(checkpoint)))
            throw Error("Expected a bounded hexadecimal mesh checkpoint.");
        send(4,parts.join("\0")+"\0",8192+(checkpoint?.length ?? 0));
    }
    if (analysis === 3 || analysis === 4) {
        const grid=options.grid ?? 256, tol=options.tol ?? 1e-9;
        if (!Number.isInteger(grid) || !wasm.xpplab_web_shooting(options.period, grid, tol))
            throw Error("Use a positive period, a grid of 32 to 1024, and tolerance between 1e-14 and 1e-3.");
    }
    if (options.eventMode) {
        const mode=["", "refined", "xppaut8"].indexOf(options.eventMode);
        if (mode<1 || !wasm.xpplab_web_event_mode(mode)) throw Error("Unknown event convention.");
    }
    const ok = wasm.xpplab_web_execute(dt, steps, method, analysis);
    const view = new Uint8Array(wasm.memory.buffer, wasm.xpplab_web_output_ptr(), wasm.xpplab_web_output_len());
    const text = new TextDecoder("utf-8", { fatal: true }).decode(view);
    if (!ok) throw Error(text);
    const metadata = { method: methods[wasm.xpplab_web_method()], rhsEvaluations: wasm.xpplab_web_rhs_evaluations() };
    metadata.diagnostics = JSON.parse(new TextDecoder().decode(new Uint8Array(wasm.memory.buffer,
        wasm.xpplab_web_diagnostics_ptr(), wasm.xpplab_web_diagnostics_len())));
    if (analysis === 5) {
        const payload=JSON.parse(text);
        return {...metadata,...payload,method:payload.science.method,rhsEvaluations:payload.science.evaluations ?? null};
    }
    if (analysis === 3 || analysis === 4) {
        const periodic = JSON.parse(text);
        return {...metadata, periodic, method:periodic.method, rhsEvaluations:periodic.evaluations ?? null};
    }
    if (analysis === 1) return {equilibrium: JSON.parse(text), ...metadata};
    if (analysis === 2) return {branch: JSON.parse(text), ...metadata};
    return {csv: text, ...metadata};
}

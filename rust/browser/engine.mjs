export function simulate(wasm, source, dt, steps, options = {}) {
    if (typeof source !== "string" || source.length > 16384) throw Error("Source exceeds 16 KiB.");
    if (!(Number.isFinite(dt) && dt > 0) || !Number.isInteger(steps) || steps < 1 || steps > 8000) {
        throw Error("Use a positive step size and 1 to 8000 steps.");
    }
    const bytes = new TextEncoder().encode(source);
    if (bytes.length > 16384) throw Error("UTF-8 source exceeds 16 KiB.");
    wasm.xpplab_web_reset();
    for (const byte of bytes) {
        if (!wasm.xpplab_web_push(byte)) throw Error("The numerical engine refused this source.");
    }
    const overrides = options.parameters || "";
    if (typeof overrides !== "string" || overrides.length > 1024) throw Error("Parameter overrides exceed 1024 characters.");
    for (const byte of new TextEncoder().encode(overrides)) {
        if (!wasm.xpplab_web_override_byte(byte)) throw Error("Parameter overrides must be short ASCII assignments.");
    }
    const methods = ["source", "rk4", "euler", "modeuler", "discrete", "bs32"];
    const method = methods.indexOf(options.method || "source");
    if (method < 0) throw Error("Unknown numerical method.");
    const ok = wasm.xpplab_web_execute(dt, steps, method, Number(options.analysis === "equilibrium"));
    const view = new Uint8Array(wasm.memory.buffer, wasm.xpplab_web_output_ptr(), wasm.xpplab_web_output_len());
    const text = new TextDecoder("utf-8", { fatal: true }).decode(view);
    if (!ok) throw Error(text);
    const metadata = { method: methods[wasm.xpplab_web_method()], rhsEvaluations: wasm.xpplab_web_rhs_evaluations() };
    return options.analysis === "equilibrium" ? { equilibrium: JSON.parse(text), ...metadata } : { csv: text, ...metadata };
}

export function simulate(wasm, source, dt, steps) {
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
    const ok = wasm.xpplab_web_run(dt, steps);
    const view = new Uint8Array(wasm.memory.buffer, wasm.xpplab_web_output_ptr(), wasm.xpplab_web_output_len());
    const text = new TextDecoder("utf-8", { fatal: true }).decode(view);
    if (!ok) throw Error(text);
    return { csv: text, rhsEvaluations: wasm.xpplab_web_rhs_evaluations() };
}

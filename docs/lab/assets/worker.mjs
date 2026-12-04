import makeEngine from "./lab_engine.mjs";
import { isMapModel, MAX_COLUMNS, MAX_SOURCE_BYTES, MAX_STATES, MAX_STEPS, sourceFor } from "./models.mjs";

self.onmessage = async ({ data }) => {
    try {
        const source = sourceFor(data);
        if (new TextEncoder().encode(source).length > MAX_SOURCE_BYTES + 128) throw Error("The model is too large.");
        const wasm = await makeEngine({ print: () => {}, printErr: () => {} });
        wasm.FS.writeFile("/model.ode", source);
        function checked(value, context = "") {
            if (value < 0) throw Error(context + (wasm.ccall("xppe_error", "string", [], []) || "The engine stopped."));
            return value;
        }
        checked(wasm.ccall("xppe_load", "number", ["string", "number", "number"], ["/model.ode", 0, 0]));
        // xppe.h list identifiers for variables, parameters and output columns.
        const list = kind => Array.from({ length: wasm._xppe_count(kind) }, (_, i) =>
            wasm.ccall("xppe_name", "string", ["number", "number"], [kind, i]));
        if (wasm._xppe_count(0) < 1 || wasm._xppe_count(0) > MAX_STATES ||
            wasm._xppe_count(1) > 32 || wasm._xppe_count(2) > MAX_COLUMNS) {
            throw Error("Use at most 8 states, 32 parameters and 16 model output columns.");
        }
        const states = list(0), names = list(2);
        const values = data.model === "custom" ? readValues(wasm, checked, states, list(1)) : null;
        if (data.inspect) {
            self.postMessage({ values });
            return;
        }
        const runCode = wasm._xppe_run();
        const count = wasm._xppe_rows();
        const mapStop = isMapModel(data.model, data.source) && count !== Number(data.iterations) + 1
            ? `The map stopped after ${Math.max(0, count - 1)} of ${data.iterations} iterations.` : "";
        checked(runCode, mapStop ? mapStop + " " : "");
        if (wasm._xppe_halt_flag()) throw Error("XPPAUT stopped before completing the run.");
        if (mapStop) throw Error(mapStop);
        if (count < 2 || count > MAX_STEPS + 1) throw Error("The engine returned an unexpected number of samples.");
        const dest = wasm._malloc(count * 8);
        if (!dest) throw Error("The browser engine ran out of memory.");
        try {
            const columns = names.map((_, col) => {
                if (checked(wasm._xppe_column(col, dest, count)) !== count) throw Error("The trajectory is incomplete.");
                const values = wasm.HEAPF64.slice(dest / 8, dest / 8 + count);
                if (!values.every(Number.isFinite)) throw Error("The trajectory has non-finite values.");
                return values;
            });
            let mapCurve;
            if (data.model === "logistic_map") {
                // Sample the loaded recurrence through the native RHS. Keep the
                // returned trajectory intact; these evaluations do not advance it.
                mapCurve = Array.from({ length: 129 }, (_, i) => {
                    wasm.HEAPF64[dest / 8] = i / 128;
                    checked(wasm._xppe_rhs(0, dest, dest + 8));
                    return [i / 128, wasm.HEAPF64[dest / 8 + 1]];
                });
            }
            self.postMessage({ columns, names, states, values, mapCurve }, columns.map(column => column.buffer));
        } finally {
            wasm._free(dest);
        }
    } catch (error) {
        self.postMessage({ error: error.message || String(error) });
    }
};

function readValues(wasm, checked, states, parameters) {
    const dest = wasm._malloc(8);
    if (!dest) throw Error("The browser engine ran out of memory.");
    try {
        const value = name => {
            checked(wasm.ccall("xppe_get", "number", ["string", "number"], [name, dest]));
            return [name, wasm.HEAPF64[dest / 8]];
        };
        return { initial: states.map(value), parameters: parameters.map(value) };
    } finally {
        wasm._free(dest);
    }
}

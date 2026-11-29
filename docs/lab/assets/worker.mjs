import makeEngine from "./lab_engine.mjs";
import { MAX_STEPS, sourceFor } from "./models.mjs";

self.onmessage = async ({ data }) => {
    try {
        const source = sourceFor(data);
        if (new TextEncoder().encode(source).length > 4096) throw Error("The model is too large.");
        const wasm = await makeEngine({ print: () => {}, printErr: () => {} });
        wasm.FS.writeFile("/model.ode", source);
        function checked(value) {
            if (value < 0) throw Error(wasm.ccall("xppe_error", "string", [], []) || "The engine stopped.");
            return value;
        }
        checked(wasm.ccall("xppe_load", "number", ["string", "number", "number"], ["/model.ode", 0, 0]));
        checked(wasm._xppe_run());
        if (wasm._xppe_halt_flag()) throw Error("The integration stopped before reaching the end time.");
        const count = wasm._xppe_rows();
        if (count < 2 || count > MAX_STEPS + 1) throw Error("The engine returned an unexpected number of samples.");
        const dest = wasm._malloc(count * 8);
        if (!dest) throw Error("The browser engine ran out of memory.");
        try {
            const columns = [0, 1, 2].map(col => {
                if (checked(wasm._xppe_column(col, dest, count)) !== count) throw Error("The trajectory is incomplete.");
                const values = wasm.HEAPF64.slice(dest / 8, dest / 8 + count);
                if (!values.every(Number.isFinite)) throw Error("The trajectory has non-finite values.");
                return values;
            });
            self.postMessage({ columns }, columns.map(column => column.buffer));
        } finally {
            wasm._free(dest);
        }
    } catch (error) {
        self.postMessage({ error: error.message || String(error) });
    }
};

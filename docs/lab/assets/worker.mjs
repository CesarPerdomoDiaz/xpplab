import { problem, failure } from "./diagnostics.mjs";
import makeEngine from "./lab_engine.mjs";
import { isMapModel, MAX_COLUMNS, MAX_SOURCE_BYTES, MAX_STATES, MAX_STEPS, samplePhaseField, sourceFor } from "./models.mjs";

self.onmessage = async ({ data }) => {
    let diagnostics = null, operation = "load";
    try {
        const source = sourceFor(data);
        if (new TextEncoder().encode(source).length > MAX_SOURCE_BYTES + 128) throw problem("size", "The model is too large.",
            "El modelo es demasiado grande.");
        const wasm = await makeEngine({ print: () => {}, printErr: () => {} });
        wasm.FS.writeFile("/model.ode", source);
        function checked(value, context = "") {
            if (value < 0) {
                const error = Error(context + (wasm.ccall("xppe_error", "string", [], []) || "The engine stopped."));
                throw Object.assign(error, { code: operation });
            }
            return value;
        }
        checked(wasm.ccall("xppe_load", "number", ["string", "number", "number"], ["/model.ode", 0, 0]));
        // xppe.h list identifiers for variables, parameters and output columns.
        const list = kind => Array.from({ length: wasm._xppe_count(kind) }, (_, i) =>
            wasm.ccall("xppe_name", "string", ["number", "number"], [kind, i]));
        if (wasm._xppe_count(0) < 1 || wasm._xppe_count(0) > MAX_STATES ||
            wasm._xppe_count(1) > 32 || wasm._xppe_count(2) > MAX_COLUMNS) {
            throw problem("dimension", "Use at most 8 states, 32 parameters and 16 model output columns.",
            "Usa como máximo 8 estados, 32 parámetros y 16 columnas de salida del modelo.");
        }
        const states = list(0), names = list(2);
        const values = data.model === "custom" ? readValues(wasm, checked, states, list(1)) : null;
        if (data.inspect) {
            self.postMessage({ values });
            return;
        }
        operation = "integration";
        const runCode = wasm._xppe_run();
        const info = wasm.ccall("xppe_run_diagnostics", "string", ["number"], [0]);
        diagnostics = info ? JSON.parse(info) : null;
        const count = wasm._xppe_rows();
        const intentional = diagnostics?.status === "event" || diagnostics?.status === "section";
        const mapStop = !intentional && isMapModel(data.model, data.source) && count !== Number(data.iterations) + 1
            ? `The map stopped after ${Math.max(0, count - 1)} of ${data.iterations} iterations.` : "";
        checked(runCode, mapStop ? mapStop + " " : "");
        if (mapStop) throw problem("map_stop", mapStop,
            `El mapa se detuvo tras ${Math.max(0, count - 1)} de ${data.iterations} iteraciones.`);
        if (intentional && !count) {
            if (diagnostics.status === "event") throw problem("event",
                `Global event ${diagnostics.event} stopped the integration before a sample was saved.`,
                `El evento global ${diagnostics.event} detuvo la integración antes de guardar una muestra.`);
            throw problem("section", "The requested section was reached before a sample was saved.",
                "Se alcanzó la sección solicitada antes de guardar una muestra.");
        }
        if (count < (intentional ? 1 : 2) || count > MAX_STEPS + 1) throw problem("count", "The engine returned an unexpected number of samples.",
            "El motor devolvió un número de muestras inesperado.");
        // Planar RHS work needs two inputs followed by two outputs, even on a short run.
        const dest = wasm._malloc(Math.max(count, 4) * 8);
        if (!dest) throw problem("memory", "The browser engine ran out of memory.",
            "El motor del navegador se quedó sin memoria.");
        try {
            const columns = names.map((_, col) => {
                if (checked(wasm._xppe_column(col, dest, count)) !== count) throw problem("trajectory", "The trajectory is incomplete.",
            "La trayectoria está incompleta.");
                const values = wasm.HEAPF64.slice(dest / 8, dest / 8 + count);
                if (!values.every(Number.isFinite)) throw problem("nonfinite", "The trajectory has non-finite values.",
            "La trayectoria contiene valores no finitos. Revisa las ecuaciones y el paso de tiempo.");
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
            let phaseField;
            try {
                phaseField = samplePhaseField(data.model, columns, (x, y) => {
                    wasm.HEAPF64.set([x, y], dest / 8);
                    checked(wasm._xppe_rhs(0, dest, dest + 16));
                    return [wasm.HEAPF64[dest / 8 + 2], wasm.HEAPF64[dest / 8 + 3]];
                });
            } catch {
                // Refuse the entire overlay but preserve the completed integration.
                phaseField = { failed: true };
            }
            self.postMessage({ columns, names, states, values, mapCurve, diagnostics, phaseField },
                columns.map(column => column.buffer));
        } finally {
            wasm._free(dest);
        }
    } catch (error) {
        self.postMessage({ ...failure(error), diagnostics });
    }
};

function readValues(wasm, checked, states, parameters) {
    const dest = wasm._malloc(8);
    if (!dest) throw problem("memory", "The browser engine ran out of memory.",
            "El motor del navegador se quedó sin memoria.");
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

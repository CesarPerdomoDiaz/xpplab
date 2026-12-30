import { problem, failure } from "./diagnostics.mjs";
import makeEngine from "./lab_engine.mjs";
import { saddleSource, traceSaddle } from "./saddle-engine.mjs";
import { auditNullclineMesh, isMapModel, MAX_COLUMNS, MAX_SOURCE_BYTES, MAX_STATES, MAX_STEPS,
    MODELS, samplePhaseField, sourceFor } from "./models.mjs";

self.onmessage = async ({ data }) => {
    let diagnostics = null, operation = "load", engineSha256 = null;
    try {
        const saddle = Object.hasOwn(data, "saddle");
        if (saddle && Object.keys(data).length !== 1) throw Error("Unexpected saddle settings.");
        const model = saddle ? null : sourceFor(data);
        if (model && new TextEncoder().encode(model).length > MAX_SOURCE_BYTES + 128) throw problem("size", "The model is too large.",
            "El modelo es demasiado grande.");
        const config = { print: () => {}, printErr: () => {} };
        if ((data.equilibrium || saddle) && self.crypto?.subtle) {
            // Hash the very bytes the engine will execute, without a second fetch.
            const response = await fetch(new URL("./lab_engine.wasm", import.meta.url));
            if (!response.ok) throw problem("engine_load", "Could not load the simulation engine.",
                "No se pudo cargar el motor de simulación.");
            config.wasmBinary = await response.arrayBuffer();
            const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", config.wasmBinary));
            engineSha256 = Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
        }
        const wasm = await makeEngine(config);
        const source = saddle ? saddleSource(wasm, data.saddle) : model;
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
        if (saddle) {
            operation = "equilibrium";
            if (states.join() !== "X,Y" || names.join() !== "T,X,Y") throw Error("Unexpected saddle variables.");
            const study = traceSaddle(wasm, checked, equilibrium, data.saddle);
            self.postMessage({ ...study, engineSha256, source });
            return;
        }
        const values = data.model === "custom" ? readValues(wasm, checked, states, list(1)) : null;
        if (data.inspect) {
            self.postMessage({ values });
            return;
        }
        if (data.equilibrium) {
            operation = "equilibrium";
            // Only reviewed autonomous planar presets have phase bounds.
            if (!MODELS[data.model]?.phaseBounds || states.length !== 2 || data.nullclines)
                throw Error("The equilibrium request needs a reviewed planar preset.");
            self.postMessage({ equilibrium: equilibrium(wasm, checked, data.equilibrium), engineSha256 });
            return;
        }
        if (data.nullclines) {
            // A separate worker reopens the exact preset without integrating it.
            if (!MODELS[data.model]?.phaseBounds || states.length !== 2)
                throw Error("The nullcline request needs a reviewed planar preset.");
            self.postMessage({ curves: nullclines(wasm, checked, data.nullclines) });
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
        self.postMessage({ ...failure(error), diagnostics, ...(data.equilibrium ? { engineSha256 } : {}) });
    }
};

// One requested Newton solve and its independent native verification. Protect
// against incomplete writes and keep missing measurements distinct from zero.
function equilibrium(wasm, checked, guess) {
    if (!Array.isArray(guess) || guess.length !== 2 || !guess.every(Number.isFinite))
        throw Error("Expected two finite starting coordinates.");
    const size = 22, dest = wasm._malloc(size * 8);
    if (!dest) throw Error("No memory for an equilibrium check.");
    try {
        const first = dest / 8;
        wasm.HEAPF64.fill(NaN, first, first + size);
        wasm.HEAPF64.set(guess, first);
        const re = dest + 16, im = re + 16, checkedRe = im + 16, checkedIm = checkedRe + 16;
        const evidence = checkedIm + 16;
        if (checked(wasm._xppe_equilibrium(dest, re, im)) !== 0 ||
            !wasm.HEAPF64.subarray(first, first + 6).every(Number.isFinite))
            throw Error("Invalid Newton candidate or spectrum.");
        if (checked(wasm._xppe_equilibrium_check(dest, re, im, checkedRe, checkedIm, evidence, 12)) !== 0)
            throw Error("The equilibrium check failed.");
        const read = (address, count = 2) => Array.from(
            wasm.HEAPF64.subarray(address / 8, address / 8 + count),
            value => Number.isFinite(value) ? value : null);
        return {
            apiVersion: wasm._xppe_api_version(), state: read(dest),
            native: { real: read(re), imag: read(im) },
            checked: { real: read(checkedRe), imag: read(checkedIm) },
            evidence: read(evidence, 12),
        };
    } finally { wasm._free(dest); }
}

// At most one native segment per cell on these odd meshes. Even 95² stays
// below XPPAUT's 10,000-segment cap. The extra slot detects any overflow.
function nullclines(wasm, checked, { grid, lo, hi }) {
    if (![31, 95].includes(grid) || !Number.isFinite(lo) || !Number.isFinite(hi) || !(lo < hi))
        throw Error("Invalid nullcline grid.");
    const capacity = grid * grid + 1, bytes = 16 * capacity;
    const dest = wasm._malloc(bytes + 32);
    if (!dest) throw Error("No memory for nullclines.");
    try {
        const work = dest + bytes;
        const rhs = (x, y) => {
            wasm.HEAPF64.set([x, y], work / 8);
            checked(wasm._xppe_rhs(0, work, work + 16));
            const u = wasm.HEAPF64[work / 8 + 2], v = wasm.HEAPF64[work / 8 + 3];
            if (!Number.isFinite(u) || !Number.isFinite(v)) throw Error("Invalid nullcline derivative.");
            return [u, v];
        };
        const mesh = auditNullclineMesh(grid, lo, hi, rhs);
        const epsilon = 8 * 2 ** -23 * Math.max(1, Math.abs(lo), Math.abs(hi));
        return mesh.map((diagnostics, k) => {
            const n = checked(wasm._xppe_nullcline(k, 0, 1, lo, hi, lo, hi, grid, dest, capacity));
            if (n >= capacity) throw Error("Too many nullcline segments.");
            const positions = wasm.HEAPF32.slice(dest / 4, dest / 4 + 4 * n);
            let peak = 0, boundary = 0, collapsed = 0, duplicate = 0;
            const segments = [], seen = new Set();
            for (let i = 0; i < positions.length; i += 4) {
                const xy = positions.subarray(i, i + 4);
                if (!xy.every(t => Number.isFinite(t) && t >= lo - epsilon && t <= hi + epsilon))
                    throw Error("Invalid nullcline segment.");
                if (xy.some(t => t <= lo + epsilon || t >= hi - epsilon)) ++boundary;
                const [x1, y1, x2, y2] = xy;
                if (x1 === x2 && y1 === y2) ++collapsed;
                const key = [x1 + "," + y1, x2 + "," + y2].sort().join("|");
                if (seen.has(key)) ++duplicate;
                seen.add(key);
                const start = rhs(x1, y1)[k], end = rhs(x2, y2)[k];
                const mid = rhs((x1 + x2) / 2, (y1 + y2) / 2)[k];
                peak = Math.max(peak, Math.abs(start), Math.abs(mid), Math.abs(end));
                // Keep native order and signed samples, including degenerate segments.
                segments.push([x1, y1, x2, y2, start, mid, end]);
            }
            return { segments, peak, boundary, collapsed, duplicate, ...diagnostics };
        });
    } finally {
        wasm._free(dest);
    }
}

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

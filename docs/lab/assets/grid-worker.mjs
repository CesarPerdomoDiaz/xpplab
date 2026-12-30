// An independent XPPAUT run for each coordinate. The page acknowledges
// one trial at a time and can terminate the active worker at any point.
import makeEngine from "./lab_engine.mjs";
import { experiment, coordinates, observe } from "./grid-study.mjs";
import { MODELS } from "./models.mjs";

let study, wasm, buffer;
const call = (name, type, types = [], args = []) => wasm.ccall(name, type, types, args);
function check(code) {
    if (code !== 0) throw Error(call("xppe_error", "string") || "XPPAUT error " + code);
}

async function start(id) {
    study = experiment(id);
    const response = await fetch(new URL("./lab_engine.wasm", import.meta.url));
    if (!response.ok) throw Error("Simulation engine unavailable.");
    const wasmBinary = await response.arrayBuffer();
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", wasmBinary));
    const engineSha256 = Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
    wasm = await makeEngine({ wasmBinary, print() {}, printErr() {} });
    wasm.FS.writeFile("/model.ode", study.source);
    check(call("xppe_load", "number", ["string", "number", "number"], ["/model.ode", 0, 0]));
    const names = ["T", ...Object.keys(MODELS[id].states)];
    if (wasm._xppe_count(2) !== names.length ||
        names.some((name, i) => call("xppe_name", "string", ["number", "number"], [2, i]) !== name))
        throw Error("Unexpected output columns.");
    buffer = wasm._malloc((study.total / study.dt + 1) * 8);
    if (!buffer) throw Error("Insufficient memory.");
    self.postMessage({ engineSha256 });
}

function trial(index) {
    let diagnostics = null;
    try {
        const { x, y } = coordinates(study, index);
        const initial = { ...MODELS[study.id].states, [study.axes[0].name]: x, [study.axes[1].name]: y };
        // Reapply both state variables on every trial, even after a zero start.
        for (const [name, value] of Object.entries(initial)) {
            check(call("xppe_set_number", "number", ["string", "number"], [name, value]));
            check(call("xppe_get", "number", ["string", "number"], [name, buffer]));
            if (wasm.HEAPF64[buffer / 8] !== value) throw Error("Unexpected value for " + name);
        }
        const code = wasm._xppe_run();
        diagnostics = JSON.parse(call("xppe_run_diagnostics", "string", ["number"], [0]));
        check(code);
        const rows = wasm._xppe_rows(), columns = [];
        if (rows === study.total / study.dt + 1) {
            for (let k = 0; k < 3; ++k) {
                if (wasm._xppe_column(k, buffer, rows) !== rows) break;
                columns.push(wasm.HEAPF64.slice(buffer / 8, buffer / 8 + rows));
            }
        }
        const cell = observe(study, index, diagnostics, columns);
        const trace = cell.status === "measured" ? columns[1] : null;
        self.postMessage({ index, cell, trace }, trace ? [trace.buffer] : []);
    } catch (error) {
        self.postMessage({ index, cell: { status: "failed", value: null, diagnostics, error: error.message } });
    }
}

self.onmessage = async ({ data }) => {
    try {
        if (data.id && !study) await start(data.id);
        else if (wasm && buffer) trial(data.index);
        else throw Error("Start a parameter map first.");
    } catch (error) { self.postMessage({ error: error.message }); }
};

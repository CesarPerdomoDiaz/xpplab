// Two bounded examples use the same source generator as the simulator.
// Grid points are binary fractions so native linspace and JS agree exactly.
import { MODELS, sourceFor } from "./models.mjs";
import { problem } from "./diagnostics.mjs";

export const examples = {
    harmonic: {
        axes: [{ name: "omega", values: [.5, .75, 1, 1.25, 1.5, 1.75, 2] },
            { name: "X", values: [-1, -.5, 0, .5, 1] }],
        variable: "X", measure: "final", transient: 0, total: 8, dt: 1/64,
    },
    wilson_cowan: {
        axes: [{ name: "drive", values: [-3, -2, -1, 0, 1, 2, 3].map(x => x / 32) },
            { name: "bias", values: [-2, -1, 0, 1, 2].map(x => x / 32) }],
        variable: "U", measure: "max", transient: 64, total: 128, dt: 1/32,
    },
};

export function experiment(id, index) {
    if (typeof id !== "string" || !Object.hasOwn(examples, id)) throw invalid();
    const settings = { model: id, method: "rungekutta",
        total: String(examples[id].total), dt: String(examples[id].dt) };
    for (const [key, [value]] of Object.entries(MODELS[id].parameters)) settings["par_" + key] = String(value);
    for (const [key, value] of Object.entries(MODELS[id].states)) settings["init_" + key] = String(value);
    if (index !== undefined) {
        const { x, y } = coordinates(examples[id], index);
        for (const [i, value] of [x, y].entries()) {
            const key = examples[id].axes[i].name;
            settings[(Object.hasOwn(MODELS[id].states, key) ? "init_" : "par_") + key] = String(value);
        }
    }
    return { id, ...examples[id], source: sourceFor(settings), method: settings.method, nout: 1 };
}

export function coordinates(study, index) {
    const [x, y] = study.axes;
    const column = index % x.values.length, row = Math.floor(index / x.values.length);
    if (!Number.isInteger(index) || index < 0 || row >= y.values.length) throw invalid();
    return { row, column, x: x.values[column], y: y.values[row] };
}

export function blank(study) {
    const [x, y] = study.axes;
    return Array.from({ length: x.values.length * y.values.length }, () => ({ status: "unrun", value: null }));
}

// A native success code alone does not establish an observation. Verify
// the declared problem, every timestamp and state, and the original start.
export function observe(study, index, info, columns) {
    const { total, dt, transient, method, measure } = study;
    const n = total / dt + 1;
    const { y } = coordinates(study, index);
    const start = study.id === "harmonic" ? [y, 0] : [.27, .25];
    if (info?.status !== "completed" || info.method !== method || info.dt !== dt ||
        info.nout !== 1 || info.trans !== 0 || info.start_time !== 0 || info.samples !== n ||
        info.requested_end_time !== total || info.solver_time !== total || info.last_sample_time !== total ||
        info.output_coordinate !== "time" || info.event !== 0 || info.poincare_mode !== 0 ||
        columns.length !== 3 || columns.some(c => c.length !== n || !c.every(Number.isFinite)) ||
        !columns[0].every((t, i) => t === i * dt) ||
        !start.every((v, i) => columns[i + 1][0] === Math.fround(v)))
        return { status: "unresolved", value: null, diagnostics: info };
    const values = columns[1];
    let best = n - 1;
    if (measure === "max") {
        best = transient / dt;
        for (let i = best + 1; i < n; ++i) if (values[i] > values[best]) best = i;
    }
    return { status: "measured", value: values[best], time: columns[0][best], diagnostics: info };
}

// CSV follows GridStudy.to_csv including empty values and one-based row/column.
export function toCSV({ study, cells }) {
    const [x, y] = study.axes;
    const header = ["row", "column", "x(" + x.name + ")", "y(" + y.name + ")", "status",
        study.measure + "(" + study.variable + ")", "transient"];
    const rows = cells.map((cell, index) => {
        const c = coordinates(study, index);
        return [c.row + 1, c.column + 1, c.x, c.y, cell.status, cell.value ?? "", study.transient];
    });
    return [header, ...rows].map(row => row.join(",")).join("\n") + "\n";
}

function invalid() {
    return problem("grid", "Choose a saved parameter map from this laboratory.",
        "Abre un mapa de parámetros guardado en este laboratorio.");
}

export function same(a, b) {
    if (a === b) return true;
    return Boolean(a && b && typeof a === "object" && typeof b === "object" &&
        Array.isArray(a) === Array.isArray(b) && Object.keys(a).length === Object.keys(b).length &&
        Object.keys(b).every(key => Object.hasOwn(a, key) && same(a[key], b[key])));
}

export function snapshot({ study, engineSha256, cells, stop, selected }) {
    return { schema: "xpplab.browser-parameter-map/1", study, engineSha256, cells, stop, selected };
}

// File content never supplies executable model text or worker settings.
// The caller recomputes every attempted cell and compares the full record
// before replacing the current display or enabling resume.
export function readSnapshot(text) {
    let saved;
    try { saved = JSON.parse(text); } catch { throw invalid(); }
    const study = experiment(saved?.study?.id), count = blank(study).length;
    if (!same(saved, snapshot(saved)) || !same(saved.study, study) ||
        typeof saved.engineSha256 !== "string" || !/^[0-9a-f]{64}$/.test(saved.engineSha256) ||
        !Array.isArray(saved.cells) || saved.cells.length !== count ||
        !Number.isInteger(saved.selected) || saved.selected < 0 || saved.selected >= count) throw invalid();
    const first = saved.cells.findIndex(c => c?.status !== "measured");
    const measured = first === -1 ? count : first;
    const terminal = saved.cells[measured]?.status;
    const interrupted = terminal === "unrun" && ["cancelled", "budget"].includes(saved.stop);
    const stop = measured === count ? "completed" : interrupted ? saved.stop : terminal;
    if (!["failed", "unresolved", "budget", "cancelled", "completed"].includes(stop) || saved.stop !== stop)
        throw invalid();
    const attempted = measured + Number(stop === "failed" || stop === "unresolved");
    if (saved.cells.slice(attempted).some(c => !same(c, { status: "unrun", value: null }))) throw invalid();
    return { saved, study, attempted };
}

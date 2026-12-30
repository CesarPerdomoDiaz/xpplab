import { problem } from "./diagnostics.mjs";

export const MODELS = {
    harmonic: {
        phaseBounds: [-2, 2],
        title: "Harmonic oscillator", states: { X: 1, Y: 0 }, parameters: { omega: [1, 0.1, 10] },
        equations: ["x'=y", "y'=-omega^2*x"],
    },
    logistic: {
        title: "Logistic growth", states: { X: 1 },
        parameters: { rate: [0.5, 0, 5], carrying: [3, 0.1, 10] },
        equations: ["x'=rate*x*(1-x/carrying)"],
    },
    pendulum: {
        phaseBounds: [-Math.PI, Math.PI],
        title: "Nonlinear pendulum", states: { Theta: 1.5, V: 0 }, parameters: { damping: [0.1, 0, 5] },
        equations: ["theta'=v", "v'=-sin(theta)-damping*v"],
    },
    hoop: {
        phaseBounds: [-Math.PI, Math.PI],
        title: "Bead on a rotating hoop", states: { TH: 0.1, V: 0 },
        parameters: { spin: [2, 0, 4], drag: [0.8, 0, 3] },
        equations: ["th'=v", "v'=sin(th)*(spin*cos(th)-1)-drag*v"],
    },
    henon: {
        title: "Hénon map", kind: "map", states: { X: 0, Y: 0 },
        parameters: { a: [1.4, -2, 2], b: [0.3, -1, 1] },
        equations: ["x(t+1)=1-a*x^2+y", "y(t+1)=b*x"],
    },
    logistic_map: {
        title: "Logistic map", kind: "map", states: { X: 0.1 }, parameters: { r: [2.5, 0, 4] },
        equations: ["x(t+1)=r*x*(1-x)"],
    },
    clock: {
        phaseBounds: [-2, 2],
        title: "Radial clock", states: { X: 0.5, Y: 0 }, parameters: { rate: [1, 0.1, 5] },
        equations: ["x'=rate*x*(1-x^2-y^2)-y", "y'=rate*y*(1-x^2-y^2)+x"],
    },
    wilson_cowan: {
        phaseBounds: [0, 1],
        title: "Wilson-Cowan population rhythms", states: { U: 0.27, V: 0.25 },
        parameters: { drive: [0.08, -1, 1], bias: [0, -1, 1] },
        // Inline the sigmoid so the downloaded model also fits the local file profile.
        equations: [
            "u'=-u+(.5+.5*tanh((12*(u-.25)-8*(v-.25)+drive-1.0986122886681098)/2))",
            "v'=-v+(.5+.5*tanh((8*(u-.25)-(4/3)*(v-.25)+bias-1.0986122886681098)/2))",
        ],
    },
    lorenz: {
        title: "Lorenz attractor", states: { X: 1, Y: 1, Z: 1 },
        parameters: { s: [10, 1, 20], r: [28, 0, 40], b: [8 / 3, 0.1, 5] },
        equations: ["x'=s*(y-x)", "y'=x*(r-z)-y", "z'=x*y-b*z"],
    },
    budworm: {
        title: "Spruce budworm (three independent starts)",
        states: { UA: 1.99, UB: 2.01, UC: 2 },
        parameters: { r: [0.5, 0, 1], k: [10, 0.1, 25] },
        // Same physical time for all three copies. Only AUTO uses a rescaled field.
        equations: ["ua", "ub", "uc"].map(u =>
            `${u}'=r*${u}*(1-${u}/k)-${u}*${u}/(1+${u}*${u})`),
    },
};

// Only reviewed autonomous planar presets have phaseBounds. A planar projection
// or a local model might have hidden state, explicit time or a map recurrence.
// Rows are in model order, with the first state varying fastest.
export function samplePhaseField(model, columns, rhs) {
    const bounds = MODELS[model]?.phaseBounds;
    if (!bounds) return null;
    if (columns.length !== 3) throw Error("Unexpected phase coordinates.");
    const center = (bounds[0] + bounds[1]) / 2;
    let radius = bounds[1] - center, extent = 0, excursion = 0;
    for (const column of columns.slice(1)) {
        const lo = Math.min(...column), hi = Math.max(...column);
        extent = Math.max(extent, center - lo, hi - center);
        excursion = Math.max(excursion, hi - lo);
    }
    if (extent > radius) radius = 1.05 * extent;
    const coordinates = Array.from({ length: 17 }, (_, i) => center + (i - 8) * radius / 8);
    const vectors = [];
    let scale = 1;
    for (const y of coordinates) for (const x of coordinates) {
        const [u, v] = rhs(x, y);
        if (!Number.isFinite(u) || !Number.isFinite(v)) throw Error("Non-finite derivative.");
        scale = Math.max(scale, Math.abs(u), Math.abs(v));
        vectors.push([u, v]);
    }
    return { coordinates, vectors, threshold: 1e-10 * scale, relativeSpan: excursion / (2 * radius) };
}

// Inspect signs only. XPPAUT's xppe_nullcline is the sole source of segments.
// Use its binary32 grid and preserve vertices on zero, since an exact zero
// may touch more than one edge. Alternating signs admit two possible pairings.
export function auditNullclineMesh(grid, lo, hi, rhs) {
    const f = Math.fround;
    const step = f(f(f(hi) - f(lo)) / grid);
    const diagnostics = [0, 1].map(() => ({ zeroVertices: 0, alternating: 0 }));
    let previous;
    for (let j = 0; j <= grid; ++j) {
        const y = f(f(hi) - f(j * step));
        const row = [];
        for (let i = 0; i <= grid; ++i) {
            const x = f(f(lo) + f(i * step));
            const point = rhs(x, y).map(f);
            if (!point.every(Number.isFinite)) throw Error("Invalid nullcline mesh.");
            row.push(point);
            for (let k = 0; k < 2; ++k) {
                if (point[k] === 0) ++diagnostics[k].zeroVertices;
                if (!i || !j) continue;
                const a = Math.sign(previous[i - 1][k]), b = Math.sign(previous[i][k]);
                const c = Math.sign(point[k]), d = Math.sign(row[i - 1][k]);
                if (a && a === c && b === d && a === -b) ++diagnostics[k].alternating;
            }
        }
        previous = row;
    }
    return diagnostics;
}

export const MAX_STEPS = 8000;
export const MAX_SOURCE_BYTES = 16 * 1024;
export const MAX_STATES = 8;
export const MAX_COLUMNS = 17;

const identifier = "[A-Za-z][A-Za-z0-9_]{0,9}";
const decimal = "[+-]?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)(?:[eE][+-]?[0-9]+)?";
const scalar = `${identifier}\\s*=\\s*${decimal}`;
const expression = "[A-Za-z0-9_().,+*/^<>=&|! \\t-]+";
const differential = new RegExp(`^(?:${identifier}'|d${identifier}/dt)\\s*=\\s*${expression}$`, "i");
const mapEquation = new RegExp(`^${identifier}\\(t\\+1\\)\\s*=\\s*${expression}$`, "i");
const values = new RegExp(`^(par|param|params|parameter|init|initial)\\s+${scalar}(?:(?:\\s*,\\s*|\\s+)${scalar})*$`, "i");
const initial = new RegExp(`^${identifier}\\(0\\)\\s*=\\s*${decimal}$`, "i");
const formula = new RegExp(`^(?:aux\\s+)?${identifier}\\s*=\\s*${expression}$`, "i");
const localOption = new RegExp(`^(?:(?:total|dt)=${decimal}|meth=(?:rungekutta|cvode)|nout=1|maxstor=${MAX_STEPS + 2})$`, "i");
const toleranceOption = new RegExp(`^(?:a?tol(?:er)?=${decimal}|cvodeold=[01])$`, "i");
const mapOption = new RegExp(`^(?:(?:total|dt)=${decimal}|meth=discrete|nout=1|maxstor=[1-9][0-9]*)$`, "i");
const axisColumn = new RegExp(`^(?:xp|yp)=${identifier}$`, "i");
const axisLimit = new RegExp(`^(?:xlo|xhi|ylo|yhi)=${decimal}$`, "i");
const axisNames = new Set(["xp", "yp", "xlo", "xhi", "ylo", "yhi"]);

export function isMapModel(name, source) {
    if (name !== "custom") return MODELS[name]?.kind === "map";
    return typeof source === "string" && source.length <= MAX_SOURCE_BYTES &&
        source.split(/\r?\n/).some(line => mapEquation.test(line.trim()));
}

export function validateText(raw) {
    if (typeof raw !== "string" || raw.length > MAX_SOURCE_BYTES ||
        new TextEncoder().encode(raw).length > MAX_SOURCE_BYTES) throw problem("size", "The model exceeds 16 KiB.", "El modelo supera los 16 KiB.");
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(raw) || /\r(?!\n)/u.test(raw)) {
        throw problem("text", "The model must be plain text with Windows or Unix line endings.",
            "Usa texto sin formato con saltos de línea de Windows o Unix.");
    }
}

// Avoid changing a tiny nonzero coefficient into an exact zero, e.g. a
// vanishing damping term. Ignore digits belonging to identifiers.
const literal = new RegExp("(?<![A-Za-z0-9_.])" + decimal + "(?![A-Za-z0-9_.])", "g");
function representable(text) {
    const n = Number(text);
    return Number.isFinite(n) && !(n === 0 && /[1-9]/.test(text.split(/[eE]/)[0]));
}

function localSource(raw, integration, map) {
    validateText(raw);
    const lines = raw.split(/\r?\n/);
    if (lines.length > 160) throw problem("lines", "Use at most 160 lines.", "Usa como máximo 160 líneas.");
    const stateEquation = map ? mapEquation : differential;
    const option = map ? mapOption : localOption;
    const omitted = new Set(), tolerancesSeen = new Set();
    let states = 0, end = false;
    const output = [];
    for (const [index, line] of lines.entries()) {
        const trimmed = line.trim();
        const error = (code, message, es) => problem(code, message, es, index + 1);
        if (line.length > 480) throw error("length", "Use at most 480 characters per line.",
                "Usa como máximo 480 caracteres por línea.");
        if (line.includes("\\")) throw error("path", "Line continuations and paths are unavailable in the browser.",
                "No se admiten rutas ni líneas continuadas en el navegador.");
        if (/^#\s*include\b/i.test(trimmed)) throw error("include", "Includes are unavailable in the browser.",
                "No se admiten inclusiones de archivos en el navegador.");
        if (!trimmed || trimmed.startsWith("#")) {
            output.push(line);
        } else if (end) {
            throw error("done", "Use only comments or blank lines after DONE.",
                "Después de DONE solo se admiten comentarios y líneas en blanco.");
        } else if (/^done$/i.test(trimmed)) {
            end = true;
            output.push(integration, line);
        } else if (trimmed.startsWith("@")) {
            const settings = trimmed.slice(1).trim().split(/[\s,]+/);
            const tolerances = [];
            for (const setting of settings) {
                if (option.test(setting)) continue;
                if (!map && toleranceOption.test(setting)) {
                    const [name, value] = setting.toLowerCase().split("=");
                    const key = name.replace(/^(a?tol)er$/, "$1");
                    if (tolerancesSeen.has(key)) throw error("duplicate", "Keep a single value for " + key + ".",
                        "Conserva un único valor de " + key + ".");
                    if (!representable(value) || Number(value) < 0)
                        throw error("tolerance", "Use nonnegative tolerances within the numeric range.",
                            "Usa tolerancias no negativas dentro del intervalo numérico.");
                    tolerancesSeen.add(key);
                    tolerances.push(setting);
                    continue;
                }
                // Validate the six desktop display options individually. Never
                // pass their text or any other unrecognized directive to XPPAUT.
                const [key, value] = setting.toLowerCase().split("=");
                if (axisNames.has(key)) {
                    if (!axisColumn.test(setting) && !(axisLimit.test(setting) && Number.isFinite(Number(value))))
                        throw error("axis", "Use a column name for xp and yp and a finite number for each axis limit.",
                            "Usa nombres de columna para xp e yp y números finitos para los límites de los ejes.");
                    if (omitted.has(key)) throw error("duplicate", "Keep a single value for " + key + ".",
                        "Conserva un único valor de " + key + ".");
                    omitted.add(key);
                    continue;
                }
                if (map) throw error("map_options", "Use discrete map settings or axis limits and names. The Iterations control sets the run length.",
                    "Usa los ajustes de mapas discretos o los nombres y límites de los ejes. El control Iteraciones fija la duración.");
                throw error("ode_options", "Use browser integration settings or desktop axis names and limits only.",
                    "Usa solo ajustes de integración del navegador o nombres y límites de los ejes de escritorio.");
            }
            if (tolerances.length) output.push("@ " + tolerances.join(","));
        } else if (trimmed.match(literal)?.some(token => !representable(token))) {
            throw error("constant", "A numeric constant overflows or rounds to zero. Check the exponent.",
                "Una constante numérica se desborda o se redondea a cero. Revisa el exponente.");
        } else if (stateEquation.test(trimmed)) {
            states++;
            output.push(line);
        } else if (map && differential.test(trimmed)) {
            throw error("mixed", "Use either map equations or differential equations in a model. Mixed systems are unavailable.",
                "Usa mapas o ecuaciones diferenciales en un mismo modelo. No se admiten sistemas mixtos.");
        } else if (values.test(trimmed) || initial.test(trimmed) || formula.test(trimmed)) {
            output.push(line);
        } else {
            throw error("syntax", "Use scalar ODEs or x(t+1) map equations, numeric parameters and initial values, fixed expressions or auxiliary outputs. Supporting files and other directives are unavailable.",
                "Usa ecuaciones diferenciales escalares o mapas x(t+1), parámetros e inicializaciones numéricos, expresiones fijas o salidas auxiliares. No se admiten archivos adicionales ni otras directivas.");
        }
    }
    if (!end) throw problem("done", "End the model with DONE.", "Termina el modelo con DONE.");
    if (!states || states > MAX_STATES) throw problem("states",
        `Use between one and ${MAX_STATES} ${map ? "map" : "differential"} equations.`,
        `Usa entre una y ${MAX_STATES} ecuaciones ${map ? "de mapa" : "diferenciales"}.`);
    // The exported model must still fit when the user opens it again.
    const normalized = output.join("\n");
    if (output.length > 160 || new TextEncoder().encode(normalized).length > MAX_SOURCE_BYTES)
        throw problem("export_size", "Leave room for the run settings within 160 lines and 16 KiB.",
            "Reserva espacio para los ajustes de ejecución dentro del límite de 160 líneas y 16 KiB.");
    return { source: normalized, omittedAxes: [...omitted] };
}

function number(text, min, max, label, labelEs = label) {
    if (typeof text !== "string" || !text.trim()) throw problem("number", `Enter ${label}.`, `Introduce un valor para ${labelEs}.`);
    const value = Number(text);
    if (!representable(text) || value < min || value > max) {
        throw problem("range", `${label} must be between ${min} and ${max}.`,
            `${labelEs} debe estar entre ${min} y ${max}.`);
    }
    return value;
}

function integrationFor(inputs, map) {
    if (map) {
        const iterations = number(inputs.iterations, 1, MAX_STEPS, "Iterations", "Iteraciones");
        if (!Number.isInteger(iterations)) throw problem("iterations", "Iterations must be a whole number.",
            "El número de iteraciones debe ser entero.");
        return `@ total=${iterations},dt=1,meth=discrete,nout=1,maxstor=${MAX_STEPS + 2}`;
    }
    const { method } = inputs;
    if (method !== "rungekutta" && method !== "cvode") throw problem("method", "Choose an integration method.",
        "Elige un método de integración.");
    const total = number(inputs.total, 0.01, 1000, "End time", "Tiempo final");
    const dt = number(inputs.dt, 0.0001, 1, "Time step", "Paso de tiempo");
    if (dt > total || Math.ceil(total / dt) > MAX_STEPS) {
        throw problem("steps", `Use at least one and at most ${MAX_STEPS.toLocaleString()} steps.`,
            `Usa entre uno y ${MAX_STEPS} pasos. Aumenta el paso de tiempo o reduce el tiempo final.`);
    }
    return `@ total=${total},dt=${dt},meth=${method},nout=1,maxstor=${MAX_STEPS + 2}`;
}

export function sourceFor(inputs) {
    return prepareSource(inputs).source;
}

export function prepareSource(inputs) {
    const name = inputs.model;
    if (name !== "custom" && !Object.hasOwn(MODELS, name)) throw problem("model", "Choose a model.", "Elige un modelo.");
    const map = isMapModel(name, inputs.source);
    const integration = integrationFor(inputs, map);
    if (name === "custom") return localSource(inputs.source, integration, map);
    const model = MODELS[name];
    const par = Object.entries(model.parameters).map(([key, [, min, max]]) =>
        `${key}=${number(inputs[`par_${key}`], min, max, key)}`);
    const init = Object.keys(model.states).map(key =>
        `${key}=${number(inputs[`init_${key}`], -10, 10, `${key} at t=0`, `${key} en t=0`)}`);
    const source = ["# " + model.title, ...model.equations, "par " + par.join(","),
        "init " + init.join(","), integration,
        "done", ""].join("\n");
    return { source, omittedAxes: [] };
}

// Explicit opt-in. Opening a local file keeps the current controls until the
// user asks to copy the run settings. Parsing still goes through prepareSource,
// including the same state, size, method, step and iteration constraints.
export function fileSettings(inputs) {
    return prepareFile(inputs).settings;
}

export function prepareFile(inputs) {
    if (inputs.model !== "custom" || typeof inputs.source !== "string" || inputs.source.length > MAX_SOURCE_BYTES)
        throw problem("source", "Open a local model of up to 16 KiB.", "Abre un modelo local de hasta 16 KiB.");
    const map = isMapModel("custom", inputs.source), selected = {};
    for (const [index, raw] of inputs.source.split(/\r?\n/).entries()) {
        const text = raw.trim().toLowerCase();
        if (!text.startsWith("@")) continue;
        for (const option of text.slice(1).trim().split(/[\s,]+/)) {
            const [name, value] = option.split("=");
            if (!["total", "dt", "meth"].includes(name)) continue;
            if (Object.hasOwn(selected, name))
                throw problem("duplicate", "Keep a single value for " + name + ".",
                    "Conserva un único valor de " + name + ".", index + 1);
            selected[name] = value;
        }
    }
    const settings = {};
    if (map) {
        if (selected.dt !== undefined && Number(selected.dt) !== 1)
            throw problem("map_step", "Discrete maps require dt=1.", "Los mapas discretos requieren dt=1.");
        if (selected.total !== undefined) settings.iterations = selected.total;
    } else {
        if (selected.total !== undefined) settings.total = selected.total;
        if (selected.dt !== undefined) settings.dt = selected.dt;
        if (selected.meth !== undefined) settings.method = selected.meth;
    }
    if (!Object.keys(settings).length)
        throw problem("settings", "No run length or integration settings found. Use the controls below.",
            "No se encontró la duración ni los ajustes de integración. Usa los controles que hay debajo del código.");
    const { omittedAxes } = prepareSource({ ...inputs, ...settings });
    // HTML number inputs do not accept every XPPAUT spelling, such as +2.
    for (const key of ["total", "dt", "iterations"]) {
        if (key in settings) settings[key] = String(Number(settings[key]));
    }
    return { settings, omittedAxes };
}

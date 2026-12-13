export const MODELS = {
    harmonic: {
        title: "Harmonic oscillator", states: { X: 1, Y: 0 }, parameters: { omega: [1, 0.1, 10] },
        equations: ["x'=y", "y'=-omega^2*x"],
    },
    logistic: {
        title: "Logistic growth", states: { X: 1 },
        parameters: { rate: [0.5, 0, 5], carrying: [3, 0.1, 10] },
        equations: ["x'=rate*x*(1-x/carrying)"],
    },
    pendulum: {
        title: "Nonlinear pendulum", states: { Theta: 1.5, V: 0 }, parameters: { damping: [0.1, 0, 5] },
        equations: ["theta'=v", "v'=-sin(theta)-damping*v"],
    },
    hoop: {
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
        title: "Radial clock", states: { X: 0.5, Y: 0 }, parameters: { rate: [1, 0.1, 5] },
        equations: ["x'=rate*x*(1-x^2-y^2)-y", "y'=rate*y*(1-x^2-y^2)+x"],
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
const mapOption = new RegExp(`^(?:(?:total|dt|xlo|xhi|ylo|yhi)=${decimal}|(?:xp|yp)=${identifier}|meth=discrete|nout=1|maxstor=[1-9][0-9]*)$`, "i");

export function isMapModel(name, source) {
    if (name !== "custom") return MODELS[name]?.kind === "map";
    return typeof source === "string" && source.length <= MAX_SOURCE_BYTES &&
        source.split(/\r?\n/).some(line => mapEquation.test(line.trim()));
}

function localSource(raw, integration, map) {
    if (typeof raw !== "string" || raw.length > MAX_SOURCE_BYTES ||
        new TextEncoder().encode(raw).length > MAX_SOURCE_BYTES) throw Error("The model exceeds 16 KiB.");
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/u.test(raw) || /\r(?!\n)/u.test(raw)) {
        throw Error("The model must be plain text with Windows or Unix line endings.");
    }
    const lines = raw.split(/\r?\n/);
    if (lines.length > 160) throw Error("Use at most 160 lines.");
    const stateEquation = map ? mapEquation : differential;
    const option = map ? mapOption : localOption;
    let states = 0, end = false;
    const output = [];
    for (const [index, line] of lines.entries()) {
        const trimmed = line.trim();
        const error = reason => Error(`Line ${index + 1}: ${reason}`);
        if (line.length > 480) throw error("Use at most 480 characters per line.");
        if (line.includes("\\")) throw error("Line continuations and paths are unavailable in the browser.");
        if (/^#\s*include\b/i.test(trimmed)) throw error("Includes are unavailable in the browser.");
        if (!trimmed || trimmed.startsWith("#")) {
            output.push(line);
        } else if (end) {
            throw error("Use only comments or blank lines after DONE.");
        } else if (/^done$/i.test(trimmed)) {
            end = true;
            output.push(integration, line);
        } else if (trimmed.startsWith("@")) {
            const settings = trimmed.slice(1).trim().split(/[\s,]+/);
            const tolerances = map ? [] : settings.filter(setting => toleranceOption.test(setting));
            if (!settings.every(setting => option.test(setting) || tolerances.includes(setting))) {
                if (map) throw error("Use discrete map settings or axis limits and names. The Iterations control sets the run length.");
                throw error("Only browser integration settings may appear in an option line. Use the controls below the source.");
            }
            if (tolerances.length) {
                for (const setting of tolerances) {
                    const value = Number(setting.split("=")[1]);
                    if (!Number.isFinite(value) || value < 0) throw error("Tolerances must be finite and nonnegative.");
                }
                output.push("@ " + tolerances.join(","));
            }
        } else if (stateEquation.test(trimmed)) {
            states++;
            output.push(line);
        } else if (map && differential.test(trimmed)) {
            throw error("Use either map equations or differential equations in a model. Mixed systems are unavailable.");
        } else if (values.test(trimmed) || initial.test(trimmed) || formula.test(trimmed)) {
            output.push(line);
        } else {
            throw error("Use scalar ODEs or x(t+1) map equations, numeric parameters and initial values, fixed expressions or auxiliary outputs. Supporting files and other directives are unavailable.");
        }
    }
    if (!end) throw Error("End the model with DONE.");
    if (!states || states > MAX_STATES) throw Error(`Use between one and ${MAX_STATES} ${map ? "map" : "differential"} equations.`);
    return output.join("\n");
}

function number(text, min, max, label) {
    if (typeof text !== "string" || !text.trim()) throw Error(`Enter ${label}.`);
    const value = Number(text);
    if (!Number.isFinite(value) || value < min || value > max) {
        throw Error(`${label} must be between ${min} and ${max}.`);
    }
    return value;
}

function integrationFor(inputs, map) {
    if (map) {
        const iterations = number(inputs.iterations, 1, MAX_STEPS, "Iterations");
        if (!Number.isInteger(iterations)) throw Error("Iterations must be a whole number.");
        return `@ total=${iterations},dt=1,meth=discrete,nout=1,maxstor=${MAX_STEPS + 2}`;
    }
    const { method } = inputs;
    if (method !== "rungekutta" && method !== "cvode") throw Error("Choose an integration method.");
    const total = number(inputs.total, 0.01, 1000, "End time");
    const dt = number(inputs.dt, 0.0001, 1, "Time step");
    if (dt > total || Math.ceil(total / dt) > MAX_STEPS) {
        throw Error(`Use at least one and at most ${MAX_STEPS.toLocaleString()} steps.`);
    }
    return `@ total=${total},dt=${dt},meth=${method},nout=1,maxstor=${MAX_STEPS + 2}`;
}

export function sourceFor(inputs) {
    const name = inputs.model;
    if (name !== "custom" && !Object.hasOwn(MODELS, name)) throw Error("Choose a model.");
    const map = isMapModel(name, inputs.source);
    const integration = integrationFor(inputs, map);
    if (name === "custom") return localSource(inputs.source, integration, map);
    const model = MODELS[name];
    const par = Object.entries(model.parameters).map(([key, [, min, max]]) =>
        `${key}=${number(inputs[`par_${key}`], min, max, key)}`);
    const init = Object.keys(model.states).map(key =>
        `${key}=${number(inputs[`init_${key}`], -10, 10, `${key} at t=0`)}`);
    return ["# " + model.title, ...model.equations, "par " + par.join(","),
        "init " + init.join(","), integration,
        "done", ""].join("\n");
}

export const MODELS = {
    harmonic: {
        title: "Harmonic oscillator", states: { X: 1, Y: 0 }, parameters: { omega: [1, 0.1, 10] },
        equations: ["x'=y", "y'=-omega^2*x"],
    },
    pendulum: {
        title: "Nonlinear pendulum", states: { Theta: 1.5, V: 0 }, parameters: { damping: [0.1, 0, 5] },
        equations: ["theta'=v", "v'=-sin(theta)-damping*v"],
    },
    clock: {
        title: "Radial clock", states: { X: 0.5, Y: 0 }, parameters: { rate: [1, 0.1, 5] },
        equations: ["x'=rate*x*(1-x^2-y^2)-y", "y'=rate*y*(1-x^2-y^2)+x"],
    },
};

export const MAX_STEPS = 8000;

function number(text, min, max, label) {
    if (typeof text !== "string" || !text.trim()) throw Error(`Enter ${label}.`);
    const value = Number(text);
    if (!Number.isFinite(value) || value < min || value > max) {
        throw Error(`${label} must be between ${min} and ${max}.`);
    }
    return value;
}

export function sourceFor(inputs) {
    const { model: name, method } = inputs;
    if (!Object.hasOwn(MODELS, name)) throw Error("Choose a bundled model.");
    if (method !== "rungekutta" && method !== "cvode") throw Error("Choose an integration method.");
    const model = MODELS[name];
    const total = number(inputs.total, 0.01, 1000, "End time");
    const dt = number(inputs.dt, 0.0001, 1, "Time step");
    if (dt > total || Math.ceil(total / dt) > MAX_STEPS) {
        throw Error(`Use at least one and at most ${MAX_STEPS.toLocaleString()} steps.`);
    }
    const par = Object.entries(model.parameters).map(([key, [, min, max]]) =>
        `${key}=${number(inputs[`par_${key}`], min, max, key)}`);
    const init = Object.keys(model.states).map(key =>
        `${key}=${number(inputs[`init_${key}`], -10, 10, `${key} at t=0`)}`);
    return ["# " + model.title, ...model.equations, "par " + par.join(","),
        "init " + init.join(","), `@ total=${total},dt=${dt},meth=${method},nout=1,maxstor=${MAX_STEPS + 2}`,
        "done", ""].join("\n");
}

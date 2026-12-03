import { lessons, restart, validateRequest } from "./continuation-models.mjs";
import { diagram, fmt, orbit, stability } from "./continuation-plot.mjs";

const panel = document.querySelector(".continuation-lab");
const get = selector => panel.querySelector(selector);
const form = get("form"), controls = form.elements;
const status = get("[role=status]"), results = get("#auto-results");
const sample = get("[data-sample]"), special = get("[data-special]"), variable = get("[data-variable]");
const orbitVariable = get("[data-orbit-variable]"), restartButton = get("[data-restart]");
let active, timer, result;

function options(select, choices) {
    select.replaceChildren(...choices.map(([value, name]) => new Option(name, value)));
}
function selectedModel() { return lessons[controls.model.value]; }
function readSettings() {
    return { model: controls.model.value, parameter: controls.parameter.value,
        seed: Number(controls.seed.value), limit: controls.limit.valueAsNumber,
        step: controls.step.value === "" ? null : Number(controls.step.value), hopf: 0, doubling: 0 };
}
function clearResult() {
    result = null;
    results.hidden = true;
    status.textContent = "Choose a lesson and continue its equilibria.";
}
function changeModel() {
    const model = selectedModel();
    options(controls.parameter, model.parameters.map(p => [p, p]));
    options(controls.seed, (model.seeds ?? ["Model's equilibrium (Newton solve)"]).map((name, i) => [i, name]));
    controls.limit.value = controls.limit.max = model.max;
    options(controls.step, model.steps?.map(step => [step, String(step)]) ?? [["", "Model default"]]);
    get("#lesson-guide").textContent = model.instructions;
    clearResult();
}
options(controls.model, Object.entries(lessons).map(([id, model]) => [id, model.title]));
const linked = new URL(location.href).searchParams.get("lesson");
if (Object.hasOwn(lessons, linked)) controls.model.value = linked;
changeModel();
controls.model.addEventListener("change", changeModel);
for (const input of [controls.seed, controls.limit, controls.parameter, controls.step]) input.addEventListener("change", clearResult);

function stop() {
    clearTimeout(timer);
    active?.terminate();
    active = null;
    for (const element of form.querySelectorAll("input,select,button")) element.disabled = false;
    get("[data-cancel]").disabled = true;
    restartButton.disabled = false;
}
get("[data-cancel]").onclick = () => { stop(); status.textContent = "Continuation cancelled."; };
window.addEventListener("pagehide", stop);

function compute(settings) {
    try {
        validateRequest(settings);
        const worker = new Worker(new URL("./continuation-worker.mjs", import.meta.url), { type: "module" });
        active = worker;
        const previousCount = (settings.hopf && result) ? result.points.length : 0;
        for (const element of form.querySelectorAll("input,select,button")) element.disabled = true;
        get("[data-cancel]").disabled = false;
        restartButton.disabled = true;
        status.textContent = "Computing continuation…";
        function fail(message) {
            if (worker !== active) return;
            stop();
            status.textContent = message;
        }
        timer = setTimeout(() => fail("Continuation exceeded the 45-second limit. Try a smaller point budget."), 45000);
        worker.onerror = () => fail("The continuation worker could not finish. Check that the engine is available and try again.");
        worker.onmessage = ({ data }) => {
            if (worker !== active) return;
            if (data.error) { fail(data.error); return; }
            stop();
            result = { ...data, settings };
            showResult(previousCount);
        };
        worker.postMessage(settings);
    } catch (error) {
        stop();
        status.textContent = error.message;
    }
}
form.onsubmit = event => { event.preventDefault(); compute(readSettings()); };

function pointName(p) {
    return [p.type || (p.label ? "Saved" : "Sample"), p.label ? "#" + p.label : "",
        "· branch " + p.branch, "· step " + Math.abs(p.point), "· " + fmt(p.parameter)].filter(Boolean).join(" ");
}

function showResult(firstNew) {
    results.hidden = false;
    const { points, equilibrium, settings } = result;
    const vars = lessons[settings.model].variables;
    get("[data-seed]").textContent = "Starting equilibrium: " + vars.map((v, i) => v + " = " + fmt(equilibrium.state[i])).join(", ") +
        ". Jacobian eigenvalues: " + equilibrium.real.map((re, i) => complex(re, equilibrium.imag[i])).join(", ") + ".";
    options(variable, vars.map((name, i) => [i, name]));
    options(orbitVariable, vars.map((name, i) => [i, name]));
    if (settings.doubling) orbitVariable.value = "2";
    options(sample, points.map((p, i) => [i, pointName(p)]));
    options(special, [["", "Choose a saved point"], ...points.flatMap((p, i) => p.label ? [[i, pointName(p)]] : [])]);
    const next = points.findIndex((p, i) => i >= firstNew && restart(p, points, settings));
    const crossing = points.findIndex((p, i) => i >= firstNew && ["LP", "TR"].includes(p.type));
    sample.value = String(next >= 0 ? next : crossing >= 0 ? crossing : points.length - 1);
    const branches = new Set(points.map(p => p.branch)).size;
    status.textContent = points.length + " diagram samples on " + branches +
        (branches === 1 ? " branch." : " branches.") + " Choose a sample to inspect.";
    showPoint();
}
function complex(re, im) {
    if (!Number.isFinite(re) || !Number.isFinite(im)) return "unmeasured";
    return fmt(re) + (im < 0 ? " − " : " + ") + fmt(Math.abs(im)) + "i";
}
function showPoint() {
    const { points, settings, orbits } = result;
    const vars = lessons[settings.model].variables;
    const index = Number(sample.value), p = points[index];
    const axis = Number(variable.value), state = stability(p);
    special.value = p.label ? sample.value : "";
    diagram(get("[data-diagram]"), points, index, axis);
    get("[data-diagram-caption]").textContent = vars[axis] + " versus " + settings.parameter;
    const amplitude = p.periodic ? ", " + vars[axis] + " minimum " + fmt(p.low[axis]) + ", maximum " + fmt(p.high[axis]) + ", period " + fmt(p.period) :
        ", " + vars[axis] + " = " + fmt(p.high[axis]);
    get("[data-detail]").textContent = pointName(p) + ". " + (p.periodic ? "Periodic orbit" : "Equilibrium") + amplitude +
        ". Stability: " + state + (state === "marginal" ? " (inspect neighboring samples)." : ".");
    get("[data-spectrum]").textContent = (p.periodic ? "Floquet multipliers" : "AUTO exp(λ)") + ": " +
        (p.real.every(Number.isFinite) ? p.real.map((re, i) => complex(re, p.imag[i]) +
            " (modulus " + fmt(Math.hypot(re, p.imag[i])) + ")").join(", ") : "unmeasured at this sample") + ".";
    const action = restart(p, points, settings);
    restartButton.hidden = !action;
    if (action) restartButton.textContent = action === "hopf" ? "Continue periodic orbits from HB" : "Switch to doubled branch from PD";
    const mesh = orbits[p.label];
    get("[data-orbit-panel]").hidden = !mesh;
    if (mesh) {
        const col = Number(orbitVariable.value);
        orbit(get("[data-orbit]"), mesh, col);
        get("[data-orbit-caption]").textContent = vars[col] + " versus time at label " + p.label;
    }
    reproduction(p);
}
function reproduction(point) {
    const { settings: s, points } = result;
    const model = lessons[s.model];
    const desktop = ["auto set nmax=" + s.limit + (s.step ? " ds=" + s.step : "")];
    const python = ["import xpplab as xs", 'm = xs.load("' + s.model + '.ode")'];
    if (model.set) { desktop.push("use " + model.set); python.push('m.apply_set("' + model.set + '")'); }
    if (s.seed) { desktop.push("set x=0.4"); python.push("m.set(x=0.4)"); }
    desktop.push("auto steady " + s.parameter);
    python.push('steady = m.auto.equilibria("' + s.parameter + '", nmax=' + s.limit + (s.step ? ", ds=" + s.step : "") + ')');
    if (s.hopf) {
        desktop.push("auto from " + s.hopf + " periodic");
        python.push('primary = m.auto.continue_from(steady.first("HB"), "periodic")');
    }
    if (s.doubling) {
        desktop.push("auto from " + s.doubling + " doubling");
        python.push('doubled = m.auto.continue_from(primary.first("PD"), "doubling")');
    }
    if (point.periodic && point.label) {
        desktop.push("auto orbit " + point.label);
        const branch = s.doubling && point.branch === points.at(-1).branch ? "doubled" : "primary";
        python.push("# Select the corresponding saved point on this branch.", "cycle = m.auto.orbit(" + branch + ".label(" + point.label + "))");
    }
    python.push('m.auto.diagram.to_csv("diagram.csv")');
    get("[data-desktop]").textContent = desktop.join("\n");
    get("[data-python]").textContent = python.join("\n");
}
special.onchange = () => { if (special.value !== "") { sample.value = special.value; showPoint(); } };
for (const select of [sample, variable, orbitVariable]) select.onchange = showPoint;
restartButton.onclick = () => {
    const p = result.points[Number(sample.value)], action = restart(p, result.points, result.settings);
    if (action) compute({ ...result.settings, [action]: p.label });
};

function asCsv(rows) { return rows.map(row => row.join(",")).join("\n") + "\n"; }
function download(kind) {
    const { points, settings, equilibrium, numerics, source, orbits } = result;
    const model = lessons[settings.model], vars = model.variables;
    let suffix, text, mime;
    if (kind === "model") { suffix = ".ode"; text = source; mime = "text/plain"; }
    if (kind === "settings") {
        suffix = "-settings.json"; mime = "application/json";
        text = JSON.stringify({ format: 1, ...settings, parameterSet: model.set ?? null, numerics, equilibrium }, null, 2) + "\n";
    }
    if (kind === "diagram") {
        suffix = "-diagram.csv"; mime = "text/csv";
        text = asCsv([["branch", "point", "type", "label", settings.parameter, "period", "stability",
            ...vars.map(v => "min_" + v), ...vars.map(v => "max_" + v),
            ...vars.map((_, i) => "spectrum_real_" + (i + 1)), ...vars.map((_, i) => "spectrum_imag_" + (i + 1))],
            ...points.map(p => [p.branch, p.point, p.type, p.label, p.parameter, p.period, stability(p),
                ...p.low, ...p.high, ...p.real, ...p.imag])]);
    }
    if (kind === "orbit") {
        const p = points[Number(sample.value)], cols = orbits[p.label];
        suffix = "-orbit-" + p.label + ".csv"; mime = "text/csv";
        text = asCsv([["T", ...vars], ...cols[0].map((_, i) => cols.map(col => col[i]))]);
    }
    const a = document.createElement("a");
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    a.href = url; a.download = settings.model + suffix; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}
for (const button of panel.querySelectorAll("[data-download]")) button.onclick = () => download(button.dataset.download);

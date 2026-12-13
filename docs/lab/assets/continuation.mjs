import { lessons, restart, validateRequest } from "./continuation-models.mjs";
import { diagram, fmt, orbit, stability } from "./continuation-plot.mjs";
import { scalarExample, budwormExample, planarExample, importedModel, importNumerics, isImported } from "./continuation-scalar.mjs";
import { analysis, readAnalysis, verifyReplay } from "./continuation-analysis.mjs";

const panel = document.querySelector(".continuation-lab");
const get = selector => panel.querySelector(selector);
const form = get("form"), controls = form.elements;
const status = get("[role=status]"), results = get("#auto-results");
const sample = get("[data-sample]"), special = get("[data-special]"), variable = get("[data-variable]");
const orbitVariable = get("[data-orbit-variable]"), restartButton = get("[data-restart]");
let active, timer, result;
const importSources = { scalar: scalarExample, planar: planarExample };

function options(select, choices) {
    select.replaceChildren(...choices.map(([value, name]) => new Option(name, value)));
}
function readSettings() {
    return { model: controls.model.value, parameter: controls.parameter.value,
        ...(isImported(controls.model.value) ? { source: importSources[controls.model.value],
            lower: controls.lower.valueAsNumber, upper: controls.upper.valueAsNumber } : {}),
        seed: Number(controls.seed.value), limit: controls.limit.valueAsNumber,
        step: controls.step.value === "" ? null : Number(controls.step.value), hopf: 0, doubling: 0 };
}
function clearResult() {
    result = null;
    results.hidden = true;
    status.textContent = "Choose a lesson and continue its equilibria.";
}
function changeModel() {
    clearResult();
    const id = controls.model.value, imported = isImported(id);
    get("[data-planar-guide]").hidden = id !== "planar";
    get("[data-import]").hidden = get("[data-import]").disabled = !imported;
    if (imported) {
        controls.source.value = importSources[id];
        get("[data-source-label]").textContent = id === "planar" ? "Planar model source (.ode)" : "Scalar model source (.ode)";
        get("[data-file-label]").textContent = "Open " + id + " .ode";
        get("[data-dimension]").textContent = id === "planar" ? "two distinct states" : "one state";
    }
    get("#lesson-guide").textContent = !imported ? lessons[id].instructions :
        id === "scalar" && importSources.scalar === budwormExample ?
        "Spruce budworm. Continue in r and select both LP points. Multiply V by 10 for the original density. Time is rescaled, so use the original model for trajectories." :
        id === "scalar" ?
        "Newton starts at the initial state. Continue in either direction and inspect the state and stability across a fold." :
        "Continue a planar polynomial model through folds and Hopf points. The radial example also supports periodic restart in its growth parameter. Inspect the cycle radius and period after the Hopf point.";
    let model;
    try { model = imported ? importedModel(controls.source.value, id) : lessons[id]; }
    catch (error) { options(controls.parameter, []); status.textContent = error.message; return; }
    options(controls.parameter, model.parameters.map(p => [p, p]));
    options(controls.seed, (model.seeds ?? ["Model's equilibrium (Newton solve)"]).map((name, i) => [i, name]));
    controls.limit.value = controls.limit.max = model.max;
    options(controls.step, model.steps?.map(step => [step, String(step)]) ?? [["", "Model default"]]);
}
controls.source.value = scalarExample;
options(controls.model, [...Object.entries(lessons).map(([id, model]) => [id, model.title]), ["scalar", "Your scalar model"], ["planar", "Your planar model"]]);
const linked = new URL(location.href).searchParams.get("lesson");
if (Object.hasOwn(lessons, linked) || isImported(linked)) controls.model.value = linked;
if (linked === "budworm") {
    controls.model.value = "scalar";
    importSources.scalar = budwormExample;
    controls.upper.value = "0.65";
}
changeModel();
controls.model.addEventListener("change", changeModel);
controls.source.oninput = () => {
    const { parameter, step, limit } = readSettings();
    importSources[controls.model.value] = controls.source.value;
    changeModel();
    if ([...controls.parameter.options].some(o => o.value === parameter)) controls.parameter.value = parameter;
    if (step !== null) controls.step.value = String(step);
    if (Number.isFinite(limit)) controls.limit.value = limit;
};
for (const input of [controls.seed, controls.limit, controls.parameter, controls.step, controls.lower, controls.upper])
    input.addEventListener("input", clearResult);

async function loadFile(input, size, accept) {
    const file = input.files[0], selectedModel = controls.model.value;
    if (!file) return;
    stop();
    clearResult();
    try {
        if (file.size > size) throw Error("File exceeds the " + size / 1024 + " KiB limit.");
        const text = await file.text();
        if (input.files[0] !== file || active || (input === controls.modelFile && controls.model.value !== selectedModel)) return;
        accept(text);
    } catch (error) { status.textContent = error.message; }
    finally { input.value = ""; }
}
controls.modelFile.onchange = () => loadFile(controls.modelFile, 4096, source => {
    importSources[controls.model.value] = source;
    changeModel();
});
controls.analysisFile.onchange = () => loadFile(controls.analysisFile, 65536, text => {
    const { saved, settings } = readAnalysis(text);
    controls.model.value = settings.model;
    if (isImported(settings.model)) {
        importSources[settings.model] = settings.source;
        controls.lower.value = settings.lower;
        controls.upper.value = settings.upper;
    }
    changeModel();
    controls.parameter.value = settings.parameter;
    controls.seed.value = settings.seed;
    controls.step.value = settings.step ?? "";
    controls.limit.value = settings.limit;
    compute(settings, saved);
});

function stop() {
    clearTimeout(timer);
    active?.terminate();
    active = null;
    for (const element of form.querySelectorAll("input,select,textarea,button")) element.disabled = false;
    get("[data-cancel]").disabled = true;
    restartButton.disabled = false;
}
get("[data-cancel]").onclick = () => { stop(); status.textContent = "Continuation cancelled."; };
window.addEventListener("pagehide", stop);

function compute(settings, saved = null) {
    try {
        const model = validateRequest(settings);
        const worker = new Worker(new URL("./continuation-worker.mjs", import.meta.url), { type: "module" });
        active = worker;
        const previousCount = (settings.hopf && result) ? result.points.length : 0;
        for (const element of form.querySelectorAll("input,select,textarea,button")) element.disabled = true;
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
            const completed = { ...data, settings, model };
            try { if (saved) verifyReplay(saved, analysis(completed)); }
            catch (error) { fail(error.message); return; }
            stop();
            result = completed;
            showResult(previousCount);
            if (saved) status.textContent += " Saved analysis reproduced.";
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
    const vars = result.model.variables;
    get("[data-seed]").textContent = "Starting equilibrium: " + vars.map((v, i) => v + " = " + fmt(equilibrium.state[i])).join(", ") +
        ". Jacobian eigenvalues: " + equilibrium.real.map((re, i) => complex(re, equilibrium.imag[i])).join(", ") + "." +
        (equilibrium.residual !== undefined ? " Absolute residual: " + fmt(equilibrium.residual) + "." : "");
    options(variable, [...vars.map((name, i) => [i, name]), ...(points.some(p => p.periodic) ? [["period", "Period"]] : [])]);
    options(get("[data-branch]"), [["", "All branches"], ...[...new Set(points.map(p => p.branch))].map(id => [id, "Branch " + id])]);
    options(orbitVariable, vars.map((name, i) => [i, name]));
    if (settings.doubling) orbitVariable.value = "2";
    filterSamples();
    const next = points.findIndex((p, i) => i >= firstNew && restart(p, points, settings, result.model));
    const crossing = points.findIndex((p, i) => i >= firstNew && ["LP", "TR"].includes(p.type));
    sample.value = String(next >= 0 ? next : crossing >= 0 ? crossing : points.length - 1);
    const branches = new Set(points.map(p => p.branch)).size;
    status.textContent = points.length + " diagram samples on " + branches +
        (branches === 1 ? " branch." : " branches.") + " AUTO stopped at " +
        result.terminations.map(t => t.reason.replaceAll("_", " ")).join(", then ") +
        ". Choose a sample to inspect.";
    showPoint();
}
function visible(point) {
    const branch = get("[data-branch]").value;
    return (!branch || String(point.branch) === branch) && (variable.value !== "period" || point.periodic);
}
function filterSamples() {
    const current = sample.value;
    const rows = result.points.map((p, i) => [i, p]).filter(([, p]) => visible(p));
    options(sample, rows.map(([i, p]) => [i, pointName(p)]));
    options(special, [["", "Choose a saved point"], ...rows.filter(([, p]) => p.label).map(([i, p]) => [i, pointName(p)])]);
    if (rows.some(([i]) => String(i) === current)) sample.value = current;
}
function complex(re, im) {
    if (!Number.isFinite(re) || !Number.isFinite(im)) return "unmeasured";
    return fmt(re) + (im < 0 ? " − " : " + ") + fmt(Math.abs(im)) + "i";
}
function showPoint() {
    const { points, settings, orbits } = result;
    const vars = result.model.variables;
    const index = Number(sample.value), p = points[index];
    const period = variable.value === "period", axis = period ? 0 : Number(variable.value), state = stability(p);
    special.value = p.label ? sample.value : "";
    const shown = points.filter(visible);
    diagram(get("[data-diagram]"), shown, shown.indexOf(p), axis, period);
    get("[data-diagram-caption]").textContent = (period ? "Period" : vars[axis]) + " versus " + settings.parameter;
    const amplitude = p.periodic ? ", " + vars[axis] + " minimum " + fmt(p.low[axis]) + ", maximum " + fmt(p.high[axis]) + ", period " + fmt(p.period) :
        ", " + vars[axis] + " = " + fmt(p.high[axis]);
    get("[data-detail]").textContent = pointName(p) + ". " + (p.periodic ? "Periodic orbit" : "Equilibrium") + amplitude +
        ". Stability: " + state + (state === "marginal" ? " (inspect neighboring samples)." : ".");
    get("[data-spectrum]").textContent = (p.periodic ? "Floquet multipliers" : "AUTO exp(λ)") + ": " +
        (p.real.every(Number.isFinite) ? p.real.map((re, i) => complex(re, p.imag[i]) +
            " (modulus " + fmt(Math.hypot(re, p.imag[i])) + ")").join(", ") : "unmeasured at this sample") + ".";
    const action = restart(p, points, settings, result.model);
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
    const model = result.model;
    const values = isImported(s.model) ? importNumerics(s) : s.step ? { DS: s.step } : {};
    const numerics = Object.entries({ NMAX: s.limit, ...values }).map(([key, value]) => key.toLowerCase() + "=" + value);
    const desktop = ["auto set " + numerics.join(" ")];
    const python = ["import xpplab as xs", 'm = xs.load("' + s.model + '.ode")'];
    if (model.set) { desktop.push("use " + model.set); python.push('m.apply_set("' + model.set + '")'); }
    if (s.seed) { desktop.push("set x=0.4"); python.push("m.set(x=0.4)"); }
    desktop.push("auto steady " + s.parameter);
    python.push('steady = m.auto.equilibria("' + s.parameter + '", ' + numerics.join(", ") + ')');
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
for (const select of [sample, orbitVariable]) select.onchange = showPoint;
variable.onchange = () => {
    if (!result.points.some(visible)) get("[data-branch]").value = "";
    filterSamples();
    showPoint();
};
get("[data-branch]").onchange = () => {
    if (!result.points.some(visible)) variable.value = "0";
    filterSamples();
    showPoint();
};
restartButton.onclick = () => {
    const p = result.points[Number(sample.value)], action = restart(p, result.points, result.settings, result.model);
    if (action) compute({ ...result.settings, [action]: p.label });
};

function asCsv(rows) { return rows.map(row => row.join(",")).join("\n") + "\n"; }
function download(kind) {
    const { points, settings, equilibrium, numerics, source, orbits } = result;
    const model = result.model, vars = model.variables;
    let suffix, text, mime;
    if (kind === "model") { suffix = ".ode"; text = source; mime = "text/plain"; }
    if (kind === "analysis") { suffix = "-analysis.json"; text = JSON.stringify(analysis(result), null, 2) + "\n"; mime = "application/json"; }
    if (kind === "python") { suffix = "-replay.py"; text = get("[data-python]").textContent + "\n"; mime = "text/plain"; }
    if (kind === "settings") {
        suffix = "-settings.json"; mime = "application/json";
        text = JSON.stringify({ format: 1, ...settings, parameterSet: model.set ?? null, numerics, equilibrium,
            terminations: result.terminations }, null, 2) + "\n";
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

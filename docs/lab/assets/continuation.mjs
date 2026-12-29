import { lessons, restart, validateRequest } from "./continuation-models.mjs";
import { diagram, fmt, orbit, stability } from "./continuation-plot.mjs";
import { scalarExample, budwormExample, planarExample, importedModel, importNumerics, isImported } from "./continuation-scalar.mjs";
import { analysis, readAnalysis, verifyReplay } from "./continuation-analysis.mjs";
import { lessonGuide, description, stateText, stopText, summary, cycleWarning } from "./continuation-text.mjs";
import { cycleIssues, floquetColumns, floquetRow, variationColumns, variationRow } from "./continuation-floquet.mjs";
import { showCrossing } from "./continuation-crossing-view.mjs";
import { branchOrigin, cycleWorkflows, showTrial } from "./continuation-trial.mjs";
import { clearReport, problem, report } from "./diagnostics.mjs";

const panel = document.querySelector(".continuation-lab");
const get = selector => panel.querySelector(selector);
const form = get("form"), controls = form.elements;
const status = get("[role=status]"), results = get("#auto-results");
const sample = get("[data-sample]"), special = get("[data-special]"), variable = get("[data-variable]");
const branch = get("[data-branch]"), orbitVariable = get("[data-orbit-variable]"), restartButton = get("[data-restart]");
const es = document.documentElement.lang === "es";
let active, timer, result, attempt;
const cycleLesson = () => controls.model.value === "vanderpol";
const importSources = { scalar: scalarExample, planar: planarExample };

function options(select, choices) {
    select.replaceChildren(...choices.map(([value, name]) => new Option(name, value)));
}
function readSettings() {
    return { model: controls.model.value, parameter: controls.parameter.value,
        ...(isImported(controls.model.value) ? { source: importSources[controls.model.value],
            lower: controls.lower.valueAsNumber, upper: controls.upper.valueAsNumber } : {}),
        ...(cycleLesson() ? { ntst: Number(controls.ntst.value) } : {}),
        seed: Number(controls.seed.value), limit: controls.limit.valueAsNumber,
        step: controls.step.value === "" ? null : Number(controls.step.value), hopf: 0, doubling: 0 };
}
function clearResult() {
    result = null;
    results.hidden = true;
    if (cycleLesson()) { prepareTrial(); return; }
    attempt = null;
    get("[data-trial]").hidden = true;
    clearReport(panel);
    status.textContent = es ? "Elige una práctica y continúa sus equilibrios." : "Choose a lesson and continue its equilibria.";
}

// Refusing a trajectory does not invalidate the last accepted diagram.
// Its exports always use the settings that produced it.
function prepareTrial() {
    clearReport(panel);
    attempt = null;
    get("[data-trial]").hidden = true;
    status.textContent = (es ? "Inicia el cálculo para comprobar la trayectoria." : "Start to check the trial trajectory.") +
        (result ? (es ? " Se conserva el último diagrama aceptado." : " The last accepted diagram is still shown.") : "");
}

function shareLesson(id) {
    // Only the public lesson identifier can travel in a URL. Never share
    // an imported source, an edited parameter or an analysis implicitly.
    const url = new URL(location.href);
    if (url.searchParams.get("lesson") === id) return;
    url.searchParams.set("lesson", id);
    history.replaceState(history.state, "", url);
    document.dispatchEvent(new Event("xpplab:lesson"));
}

function changeModel(updateLink = true) {
    clearResult();
    const id = controls.model.value, imported = isImported(id);
    const budworm = id === "scalar" && importSources.scalar === budwormExample;
    if (updateLink) shareLesson(budworm ? "budworm" : id);
    const cycle = cycleLesson();
    get("[data-cycle-controls]").hidden = !cycle;
    get("[data-numerics]").hidden = cycle || id === "sheared";
    controls.ntst.value = "64";
    get('label[for="auto-init"]').textContent = cycle ?
        (es ? "Trayectoria de prueba" : "Trial trajectory") : (es ? "Equilibrio inicial" : "Starting equilibrium");
    get('button[type="submit"]').textContent = cycle ?
        (es ? "Empezar desde un ciclo" : "Start from one cycle") : (es ? "Continuar equilibrios" : "Continue equilibria");
    get("[data-planar-guide]").hidden = id !== "planar";
    get("[data-import]").hidden = get("[data-import]").disabled = !imported;
    if (imported) {
        const planar = id === "planar";
        if (controls.source.value !== importSources[id]) controls.source.value = importSources[id];
        get("[data-source-label]").textContent = es ?
            (planar ? "Código del modelo plano (.ode)" : "Código del modelo escalar (.ode)") :
            (planar ? "Planar model source (.ode)" : "Scalar model source (.ode)");
        get("[data-file-label]").textContent = es ?
            (planar ? "Abrir .ode plano" : "Abrir .ode escalar") : "Open " + id + " .ode";
        get("[data-dimension]").textContent = es ?
            (planar ? "dos estados distintos" : "un estado") : (planar ? "two distinct states" : "one state");
    }
    get("#lesson-guide").textContent = lessonGuide(lessons[id], id, budworm, es);
    let model;
    try { model = imported ? importedModel(controls.source.value, id) : lessons[id]; }
    catch (error) {
        options(controls.parameter, []);
        options(controls.seed, []);
        report(panel, error, es);
        return;
    }
    options(controls.parameter, model.parameters.map(p => [p, p]));
    const seeds = (es ? model.seedsEs : model.seeds) ??
        [es ? "Equilibrio del modelo (Newton)" : "Model's equilibrium (Newton solve)"];
    options(controls.seed, seeds.map((name, i) => [i, name]));
    controls.limit.value = controls.limit.max = model.max;
    options(controls.step, model.steps?.map(step => [step, String(step)]) ??
        [["", es ? "Predeterminado del modelo" : "Model default"]]);
}

function restoreSettings(settings) {
    controls.model.value = settings.model;
    if (isImported(settings.model)) {
        importSources[settings.model] = settings.source;
        controls.lower.value = settings.lower;
        controls.upper.value = settings.upper;
    }
    changeModel();
    controls.parameter.value = settings.parameter;
    controls.seed.value = settings.seed;
    if (cycleLesson()) controls.ntst.value = settings.ntst;
    controls.step.value = settings.step ?? "";
    controls.limit.value = settings.limit;
}

controls.source.value = scalarExample;
options(controls.model, [...Object.entries(lessons).map(([id, model]) => [id, es ? model.titleEs : model.title]),
    ["scalar", es ? "Tu modelo escalar" : "Your scalar model"], ["planar", es ? "Tu modelo plano" : "Your planar model"]]);
const linked = new URL(location.href).searchParams.get("lesson");
if (Object.hasOwn(lessons, linked) || isImported(linked)) controls.model.value = linked;
if (linked === "budworm") {
    controls.model.value = "scalar";
    importSources.scalar = budwormExample;
    controls.upper.value = "0.65";
}
changeModel(false);
panel.hidden = false;
controls.model.addEventListener("change", () => changeModel());
controls.source.oninput = () => {
    const { parameter, step, limit } = readSettings();
    importSources[controls.model.value] = controls.source.value;
    changeModel();
    if ([...controls.parameter.options].some(o => o.value === parameter)) controls.parameter.value = parameter;
    if (step !== null) controls.step.value = String(step);
    if (Number.isFinite(limit)) controls.limit.value = limit;
};
for (const input of [controls.seed, controls.limit, controls.parameter, controls.step, controls.lower, controls.upper, controls.ntst])
    input.addEventListener("input", () => cycleLesson() ? prepareTrial() : clearResult());

function start(job) {
    active = job;
    clearReport(panel);
    for (const element of form.querySelectorAll("input,select,textarea,button")) element.disabled = true;
    get("[data-cancel]").disabled = false;
    restartButton.disabled = true;
}
function stop() {
    clearTimeout(timer);
    active?.worker?.terminate();
    active = null;
    for (const element of form.querySelectorAll("input,select,textarea,button")) element.disabled = false;
    get("[data-cancel]").disabled = true;
    restartButton.disabled = false;
}
get("[data-cancel]").onclick = () => {
    stop();
    status.textContent = es ? "Continuación cancelada." : "Continuation cancelled.";
};
window.addEventListener("pagehide", stop);

async function loadFile(input, size, accept) {
    const file = input.files[0];
    if (!file || active) return;
    input.value = "";
    const job = {};
    start(job);
    status.textContent = es ? "Leyendo el archivo…" : "Reading the file…";
    let text;
    try {
        if (file.size > size) throw problem("size", "File exceeds the " + size / 1024 + " KiB limit.",
            "El archivo supera el límite de " + size / 1024 + " KiB.");
        const bytes = await file.arrayBuffer();
        if (active !== job) return;
        text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    } catch (error) {
        if (active !== job) return;
        stop();
        report(panel, error.es ? error : { error: error.message, code: "read" }, es);
        return;
    }
    stop();
    try { accept(text); }
    catch (error) { report(panel, error, es); }
}
controls.modelFile.onchange = () => loadFile(controls.modelFile, 4096, source => {
    importedModel(source, controls.model.value);
    importSources[controls.model.value] = source;
    changeModel();
});
controls.analysisFile.onchange = () => loadFile(controls.analysisFile, 65536, text => {
    const { saved, settings } = readAnalysis(text);
    compute(settings, saved);
});

function compute(settings, saved = null) {
    if (active) return;
    try {
        const model = validateRequest(settings);
        const worker = new Worker(new URL("./continuation-worker.mjs", import.meta.url), { type: "module" });
        const job = { worker };
        start(job);
        const previousCount = (!saved && settings.hopf && result) ? result.points.length : 0;
        status.textContent = es ? "Calculando la continuación…" : "Computing continuation…";
        function fail(error) {
            if (job !== active) return;
            stop();
            report(panel, error, es);
        }
        timer = setTimeout(() => fail(problem("deadline", "Continuation exceeded the 45-second limit. Try a smaller point budget.",
            "La continuación superó el límite de 45 segundos. Reduce el máximo de puntos.")), 45000);
        worker.onerror = () => fail(problem("worker", "The continuation worker could not finish. Check that the engine is available and try again.",
            "No se pudo completar la continuación. Comprueba que el motor esté disponible y vuelve a intentarlo."));
        worker.onmessage = ({ data }) => {
            if (job !== active) return;
            if (data.refusal && !saved) {
                stop();
                attempt = data;
                showTrial(get, attempt, es, result);
                return;
            }
            if (data.error) { fail(data); return; }
            const completed = { ...data, settings, model };
            // Commit the form and the plotted result together. Until verification
            // succeeds, a cancellation or a corrupt file must leave both intact.
            try { if (saved) verifyReplay(saved, analysis(completed, saved.view)); }
            catch (error) { fail(error); return; }
            stop();
            if (saved) restoreSettings(settings);
            result = completed;
            showResult(previousCount, saved);
        };
        worker.postMessage(settings);
    } catch (error) {
        stop();
        report(panel, error, es);
    }
}
form.onsubmit = event => { event.preventDefault(); compute(readSettings()); };

function pointName(p) {
    const name = p.guess ? (es ? "Estimación inicial" : "Initial guess") + (p.type ? " (" + p.type + ")" : "") : p.type || (p.label ? (es ? "Guardado" : "Saved") : (es ? "Muestra" : "Sample"));
    return [name, p.label ? "#" + p.label : "", (es ? "· rama " : "· branch ") + p.branch,
        (es ? "· paso " : "· step ") + Math.abs(p.point), "· " + fmt(p.parameter)].filter(Boolean).join(" ");
}

function selectedView() {
    const variables = result.model.variables;
    return { variable: variable.value === "period" ? "period" : variables[Number(variable.value)],
        branch: branch.value ? Number(branch.value) : null, orbitVariable: variables[Number(orbitVariable.value)],
        index: Number(sample.value) };
}

function showResult(firstNew, saved) {
    results.hidden = false;
    const { points, equilibrium, settings } = result;
    const vars = result.model.variables;
    if (result.trial) {
        attempt = result;
        showTrial(get, attempt, es, result);
        get("[data-seed]").textContent = branchOrigin(result, es);
    } else {
        const approximate = equilibrium.residual > 1e-7;
        const origin = approximate ? (es ? "Punto de partida aproximado de Newton" : "Approximate Newton starting point") :
            (es ? "Equilibrio inicial" : "Starting equilibrium");
        get("[data-seed]").textContent = origin + " · " +
            vars.map((v, i) => v + " = " + fmt(equilibrium.state[i])).join(", ") +
            (es ? ". Autovalores del jacobiano · " : ". Jacobian eigenvalues · ") +
            equilibrium.real.map((re, i) => complex(re, equilibrium.imag[i])).join(", ") + "." +
            (equilibrium.residual !== undefined ? (es ? " Residuo absoluto · " : " Absolute residual · ") +
                fmt(equilibrium.residual) + "." : "") +
            (approximate ? (es ? " Examina los puntos vecinos para determinar la estabilidad." :
                " Inspect nearby samples to assess stability.") : "");
    }
    options(variable, [...vars.map((name, i) => [i, name]),
        ...(points.some(p => p.periodic) ? [["period", es ? "Periodo" : "Period"]] : [])]);
    options(branch, [["", es ? "Todas las ramas" : "All branches"],
        ...[...new Set(points.map(p => p.branch))].map(id => [id, (es ? "Rama " : "Branch ") + id])]);
    options(orbitVariable, vars.map((name, i) => [i, name]));
    const view = saved?.view;
    if (view) {
        branch.value = view.branch ?? "";
        variable.value = view.variable === "period" ? "period" : vars.indexOf(view.variable);
        orbitVariable.value = vars.indexOf(view.orbitVariable);
    } else if (result.trial) variable.value = "period";
    else if (settings.doubling) orbitVariable.value = "2";
    filterSamples();
    const next = points.findIndex((p, i) => i >= firstNew && restart(p, points, settings, result.model));
    const crossing = points.findIndex((p, i) => i >= firstNew && ["LP", "TR"].includes(p.type));
    sample.value = String(view?.index ?? (next >= 0 ? next : crossing >= 0 ? crossing : points.length - 1));
    showCrossing(get, result, es, index => {
        // A periodic view may have filtered out both measured equilibrium rows.
        if (variable.value === "period") variable.value = "0";
        if (branch.value) branch.value = String(points[index].branch);
        filterSamples();
        sample.value = String(index);
        showPoint();
        sample.focus();
    });
    status.textContent = summary(result, es, saved);
    showPoint();
}
function visible(point) {
    return (!branch.value || String(point.branch) === branch.value) && (variable.value !== "period" || point.periodic);
}
function filterSamples() {
    const current = sample.value;
    const rows = result.points.map((p, i) => [i, p]).filter(([, p]) => visible(p));
    options(sample, rows.map(([i, p]) => [i, pointName(p)]));
    options(special, [["", es ? "Elige un punto guardado" : "Choose a saved point"],
        ...rows.filter(([, p]) => p.label).map(([i, p]) => [i, pointName(p)])]);
    if (rows.some(([i]) => String(i) === current)) sample.value = current;
}
function complex(re, im) {
    if (!Number.isFinite(re) || !Number.isFinite(im)) return es ? "sin medir" : "unmeasured";
    return fmt(re) + (im < 0 ? " − " : " + ") + fmt(Math.abs(im)) + "i";
}
function spectrum(p) {
    if (p.type === "MX") return es ? "MX marca una parada sin una solución nueva. Comprueba la muestra anterior." :
        "MX marks a stop without a new solution. Check the preceding sample.";
    if (p.newtonReal) return es ? "El equilibrio inicial usa el espectro de Newton." :
        "The starting equilibrium uses the Newton spectrum.";
    const title = p.periodic ? (es ? "Multiplicadores de Floquet" : "Floquet multipliers") : "AUTO exp(λ)";
    const measured = [...p.real, ...p.imag].every(Number.isFinite);
    return title + " · " + (measured ? p.real.map((re, i) => (p.periodic ? "#" + (i + 1) + " " : "") + complex(re, p.imag[i]) +
        (es ? " (módulo " : " (modulus ") + fmt(Math.hypot(re, p.imag[i])) + ")").join(", ") :
        (es ? "sin medir en esta muestra" : "unmeasured at this sample")) + ".";
}
function showFloquet(p) {
    const section = get("[data-floquet]");
    section.hidden = !p.periodic;
    if (!p.periodic) {
        section.open = false;
        return;
    }
    get("[data-raw-sign]").textContent = (es ? "Indicador original de AUTO" : "Raw AUTO flag") +
        " · stable = " + p.stable + ". " + (es ? "Lectura del motor" : "Native reading") +
        " · " + stateText(p.nativeStability, es) + ".";
    const format = value => Number.isFinite(value) ? String(Number(value.toPrecision(12))) :
        (es ? "sin medir" : "unmeasured");
    for (const cell of section.querySelectorAll("[data-evidence]")) {
        const key = cell.dataset.evidence, value = p.floquet[key];
        // The panel numbers the spectrum from one, like the CSV header.
        cell.textContent = key === "nearest" && Number.isFinite(value) ? "#" + (value + 1) : format(value);
    }
    const independent = section.querySelector("[data-variation]");
    const v = p.floquet.variation;
    independent.hidden = !v;
    if (!v) independent.open = false;
    for (const cell of independent.querySelectorAll("[data-check]"))
        cell.textContent = format(v?.[cell.dataset.check]);
}
function showPoint() {
    const { points, settings, orbits } = result;
    const vars = result.model.variables;
    const index = Number(sample.value), p = points[index];
    const period = variable.value === "period", axis = period ? 0 : Number(variable.value), state = stability(p);
    special.value = p.label ? sample.value : "";
    get("[data-back]").disabled = sample.selectedIndex === 0;
    get("[data-forward]").disabled = sample.selectedIndex === sample.options.length - 1;
    const shown = points.filter(visible);
    diagram(get("[data-diagram]"), shown, shown.indexOf(p), axis, period, point => {
        sample.value = String(points.indexOf(point));
        showPoint();
    });
    get("[data-diagram-caption]").textContent = (period ? (es ? "Periodo" : "Period") : vars[axis]) +
        (es ? " frente a " : " versus ") + settings.parameter;
    const amplitude = p.periodic ? ", " + vars[axis] + (es ? " mínimo " : " minimum ") + fmt(p.low[axis]) +
        (es ? ", máximo " : ", maximum ") + fmt(p.high[axis]) + (es ? ", periodo " : ", period ") + fmt(p.period) :
        ", " + vars[axis] + " = " + fmt(p.high[axis]) +
        (p.type === "HB" && p.period > 0 ? (es ? ", periodo lineal " : ", linear period ") + fmt(p.period) : "");
    const kind = p.guess ? (es ? "Trayectoria sin corregir" : "Uncorrected trajectory") :
        result.trial ? (es ? "Ciclo corregido por AUTO" : "AUTO-corrected cycle") :
        p.periodic ? (es ? "Órbita periódica" : "Periodic orbit") : (es ? "Equilibrio" : "Equilibrium");
    const detail = get("[data-detail]");
    detail.toggleAttribute("data-unresolved", state === "unknown" || state === "marginal");
    detail.textContent = pointName(p) + (p.guess ? "" : description(p, es)) + ". " + (p.type === "MX" ? "" : kind + amplitude + ". ") +
        (p.periodic ? (es ? "Estabilidad comprobada · " : "Checked stability · ") :
            (es ? "Estabilidad · " : "Stability · ")) + stateText(state, es) +
        (state === "marginal" ? (es ? " (examina las muestras cercanas)." : " (inspect neighboring samples).") : ".") +
        (p.periodic ? cycleWarning(cycleIssues(p), es) : "") +
        (p.termination ? (es ? " Parada de la rama · " : " Branch stopped at ") + stopText(p.termination, es) + "." : "");
    get("[data-spectrum]").textContent = spectrum(p);
    showFloquet(p);
    const action = restart(p, points, settings, result.model);
    restartButton.hidden = !action;
    if (action) restartButton.textContent = action === "hopf" ?
        (es ? "Continuar órbitas periódicas desde HB" : "Continue periodic orbits from HB") :
        (es ? "Cambiar a la rama de periodo doble desde PD" : "Switch to doubled branch from PD");
    const mesh = !p.guess && orbits[p.label];
    get("[data-orbit-panel]").hidden = !mesh;
    if (mesh) {
        const col = Number(orbitVariable.value);
        orbit(get("[data-orbit]"), mesh, col);
        get("[data-orbit-caption]").textContent = vars[col] + (es ? " frente al tiempo en la etiqueta " : " versus time at label ") + p.label;
    }
    reproduction(p);
}
for (const [selector, direction] of [["[data-back]", -1], ["[data-forward]", 1]]) {
    get(selector).onclick = () => {
        sample.selectedIndex += direction;
        showPoint();
    };
}
function reproduction(point) {
    if (result.trial) return cycleWorkflows(get, result, point);
    const { settings: s, points } = result;
    const model = result.model;
    const values = isImported(s.model) ? importNumerics(s) : { ...model.numerics, ...(s.step ? { DS: s.step } : {}) };
    const numerics = Object.entries({ NMAX: s.limit, ...values }).map(([key, value]) => key.toLowerCase() + "=" + value);
    const desktop = ["auto set " + numerics.join(" ")];
    const python = ["import xpplab as xs", 'm = xs.load("' + s.model + '.ode")'];
    if (model.set) { desktop.push("use " + model.set); python.push('m.apply_set("' + model.set + '")'); }
    for (const [key, value] of Object.entries(model.start ?? {})) {
        desktop.push("set " + key + "=" + value);
        python.push("m.set(" + key + "=" + value + ")");
    }
    if (s.model === "saddle_node" && s.seed) { desktop.push("set x=0.4"); python.push("m.set(x=0.4)"); }
    desktop.push("auto steady " + s.parameter);
    python.push('steady = m.auto.equilibria("' + s.parameter + '", ' + numerics.join(", ") + ')');
    if (result.crossing) {
        desktop.push("auto crossing " + (result.crossing.bracket.last + 1));
        const check = "crossing = m.auto.refine_hopf(steady.hopf_brackets()[0])";
        if (result.crossing.estimate) python.push(check, "print(crossing)");
        else python.push("try:", "    " + check, "    print(crossing)", "except xs.EngineError as error:", "    print(error)");
    }
    if (s.hopf) {
        desktop.push("auto from " + s.hopf + " periodic");
        python.push('primary = m.auto.continue_from(steady.first("HB"), "periodic")');
    }
    if (s.doubling) {
        desktop.push("auto from " + s.doubling + " doubling");
        python.push('doubled = m.auto.continue_from(primary.first("PD"), "doubling")');
    }
    if (point.periodic && point.label && point.type !== "MX") {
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
    if (!result.points.some(visible)) branch.value = "";
    filterSamples();
    showPoint();
};
branch.onchange = () => {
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
    if (kind === "analysis") { suffix = "-analysis.json"; text = JSON.stringify(analysis(result, selectedView()), null, 2) + "\n"; mime = "application/json"; }
    if (kind === "python") { suffix = "-replay.py"; text = get("[data-python]").textContent + "\n"; mime = "text/plain"; }
    if (kind === "settings") {
        suffix = "-settings.json"; mime = "application/json";
        text = JSON.stringify({ format: 1, apiVersion: result.apiVersion, ...settings, parameterSet: model.set ?? null, numerics, equilibrium,
            ...(result.trial ? { initial: result.initial, parameters: result.parameters, trial: result.trial } : {}),
            ...(model.crossing ? { crossing: result.crossing } : {}),
            terminations: result.terminations }, null, 2) + "\n";
    }
    if (kind === "diagram") {
        const stage = p => p.guess ? "guess" : p.type === "MX" ? "failed" : "corrected";
        suffix = "-diagram.csv"; mime = "text/csv";
        text = asCsv([["branch", "point", "type", "label", settings.parameter, "period", "stability",
            ...vars.map(v => "min_" + v), ...vars.map(v => "max_" + v),
            ...vars.map((_, i) => "spectrum_real_" + (i + 1)), ...vars.map((_, i) => "spectrum_imag_" + (i + 1)),
            "termination", "native_stability", "stable", ...floquetColumns, ...variationColumns,
            ...(result.trial ? ["stage", "start_X", "start_Y"] : [])],
            ...points.map(p => [p.branch, p.point, p.type, p.label, p.parameter, p.period, stability(p),
                ...p.low, ...p.high, ...p.real, ...p.imag, p.termination, p.nativeStability, p.stable,
                ...floquetRow(p), ...variationRow(p), ...(result.trial ? [stage(p), ...p.start] : [])])]);
    }
    if (kind === "orbit") {
        const p = points[Number(sample.value)], cols = orbits[p.label];
        suffix = "-orbit-" + p.label + ".csv"; mime = "text/csv";
        text = asCsv([["T", ...vars], ...cols[0].map((_, i) => cols.map(col => col[i]))]);
    }
    save(settings.model + suffix, text, mime);
}
get("[data-trial-download]").onclick = () => {
    const cols = attempt.trace;
    save("vanderpol-trial.csv", asCsv([["T", "X", "Y"], ...cols[0].map((_, i) => cols.map(col => col[i]))]), "text/csv");
};
function save(filename, text, mime) {
    const a = document.createElement("a");
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    a.href = url; a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}
for (const button of panel.querySelectorAll("[data-download]")) button.onclick = () => download(button.dataset.download);

import { clearReport, problem, report } from "./diagnostics.mjs";
import { isMapModel, MAX_SOURCE_BYTES, MODELS, prepareFile, prepareSource, validateText } from "./models.mjs";
import { cobweb } from "./cobweb.mjs";
import { bindPhaseField } from "./phase-field.mjs";
import { bindSaddle } from "./saddle.mjs";
import { controls, modelSource, readSettings } from "./classroom.mjs";

const panel = document.querySelector("#xpplab-browser");
const form = panel.querySelector("form");
const picker = form.elements.model;
const status = panel.querySelector("[data-status]");
const plots = panel.querySelector("[data-plots]");
const editor = panel.querySelector("[data-model-editor]");
const information = panel.querySelector("[data-model-values]");
const equationGroup = panel.querySelector("[data-model-equations]");
const firstSeries = plots.querySelector("[data-first]");
const secondSeries = plots.querySelector("[data-second]");
const horizontal = plots.querySelector("[data-horizontal]");
const vertical = plots.querySelector("[data-vertical]");
let worker, timer, result, reading;
let plotSchema;

const es = document.documentElement.lang === "es";
const phase = bindPhaseField(panel, {
    es, refresh: render, download,
    useStart(state) {
        const inputs = Object.keys(MODELS[result.model].states).map(name => form.elements[`init_${name}`]);
        try { applySettings(inputs.map((input, i) => [input, state[i]])); }
        catch (error) { report(panel, error, es); return; }
        discardRun();
        status.textContent = es ? "Punto inicial actualizado. Pulsa Simular para trazar la nueva trayectoria." :
            "Starting point updated. Run the model to draw the new trajectory.";
        inputs[0].focus();
    },
});
const modelNames = {
    harmonic: "Oscilador armónico", logistic: "Crecimiento logístico",
    pendulum: "Péndulo no lineal", henon: "Mapa de Hénon", logistic_map: "Mapa logístico",
    clock: "Oscilador radial", lorenz: "Atractor de Lorenz",
    wilson_cowan: "Ritmos poblacionales de Wilson y Cowan",
    hoop: "Cuenta en un aro giratorio",
    budworm: "Plaga forestal (tres condiciones iniciales independientes)",
};
const title = id => (es && modelNames[id]) || MODELS[id]?.title || (es ? "Modelo local" : "Local model");
for (const id of Object.keys(MODELS)) picker.add(new Option(title(id), id));
picker.add(new Option(es ? "Archivo .ode local o código" : "Local .ode file or source", "custom"));

// Firefox can decimal-localize a numeric assignment through a 15-digit
// string. Keep the page locale unless that changes the value. In Spanish
// es-MX keeps the language and uses the model's decimal point.
function applySettings(entries) {
    const previous = entries.map(([control]) => [control, control.lang, control.value]);
    for (const [control, value] of entries) {
        control.value = value;
        if (control.type !== "number" || (control.value && Number(control.value) === Number(value))) continue;
        control.lang = es ? "es-MX" : "en";
        control.value = value;
        if (control.value && Number(control.value) === Number(value)) continue;
        for (const [input, lang, old] of previous) {
            if (lang) input.lang = lang;
            else input.removeAttribute("lang");
            input.value = old;
        }
        throw problem("precision", "The browser rounded a value. The settings were left unchanged.",
            "El navegador redondeó un valor. Se conservaron los ajustes anteriores.");
    }
}

function field(name, title, value, min, max) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "number";
    input.name = name;
    input.value = value;
    input.min = min;
    input.max = max;
    input.step = "any";
    input.required = true;
    label.append(title, input);
    return label;
}

function updateRunControls() {
    const map = isMapModel(picker.value, form.elements.source.value);
    for (const [group, active] of [[form.elements.ode_settings, !map], [form.elements.map_settings, map]]) {
        group.hidden = !active;
        group.disabled = !active;
    }
}

function selectModel() {
    const custom = picker.value === "custom";
    editor.hidden = !custom;
    equationGroup.hidden = custom;
    const model = MODELS[picker.value];
    panel.querySelector("[data-equations]").textContent = model?.equations.join("\n") ?? "";
    panel.querySelector("[data-model-inputs]").replaceChildren(
        ...Object.entries(model?.parameters ?? {}).map(([name, [value, min, max]]) =>
            field(`par_${name}`, name, value, min, max)),
        ...Object.entries(model?.states ?? {}).map(([name, value]) =>
            field(`init_${name}`, `${name} ${es ? "en" : "at"} t=0`, value, -10, 10)),
    );
    updateRunControls();
}

function finish(message) {
    worker?.terminate();
    worker = undefined;
    clearTimeout(timer);
    for (const control of form.querySelectorAll("input, select, textarea, button")) control.disabled = false;
    form.elements.cancel.disabled = true;
    form.elements.csv.disabled = !result;
    status.textContent = message;
}

const fields = () => Object.fromEntries([...new FormData(form)]
    .filter(([name]) => name !== "model_file"));

function draw(canvas, x, series, equalScale = false, overlay) {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const width = rect.width, height = rect.height;
    if (width <= 90 || height <= 90) return;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    const dark = document.body.dataset.mdColorScheme === "slate";
    const colors = dark ? ["#6dc3ff", "#ffae80"] : ["#14598d", "#aa492d"];
    const pad = 47, w = width - pad - 10, h = height - pad - 10;
    let xmin = Math.min(...x), xmax = Math.max(...x);
    let ymin = Math.min(...series.map(y => Math.min(...y)));
    let ymax = Math.max(...series.map(y => Math.max(...y)));
    const singlePoint = equalScale && xmin === xmax && ymin === ymax;
    if (overlay) {
        const [lo, hi] = overlay.bounds;
        const center = (lo + hi) / 2;
        const unit = (hi - lo) / (Math.min(w, h) - 30);
        [xmin, xmax] = [center - unit * w / 2, center + unit * w / 2];
        [ymin, ymax] = [center - unit * h / 2, center + unit * h / 2];
    } else if (equalScale) {
        const unit = Math.max((xmax - xmin) / w, (ymax - ymin) / h) || 1 / w;
        const cx = (xmin + xmax) / 2, cy = (ymin + ymax) / 2;
        [xmin, xmax] = [cx - unit * w / 2, cx + unit * w / 2];
        [ymin, ymax] = [cy - unit * h / 2, cy + unit * h / 2];
    }
    const tick = (value, span) => Math.abs(value) < 0.0005 * span ? "0" : value.toPrecision(3);
    ctx.font = "10px system-ui";
    ctx.fillStyle = dark ? "#ccd0df" : "#404751";
    for (let i = 0; i <= 4; ++i) {
        const fraction = i / 4, gx = pad + fraction * w, gy = 10 + fraction * h;
        ctx.strokeStyle = dark ? "#3f485e" : "#dadfe6";
        ctx.beginPath();
        ctx.moveTo(pad, gy); ctx.lineTo(pad + w, gy);
        ctx.moveTo(gx, 10); ctx.lineTo(gx, 10 + h);
        ctx.stroke();
        ctx.textAlign = "right";
        ctx.fillText(tick(ymax - fraction * (ymax - ymin), ymax - ymin), pad - 4, gy + 3);
        ctx.textAlign = i === 4 ? "right" : "center";
        ctx.fillText(tick(xmin + fraction * (xmax - xmin), xmax - xmin), gx, 24 + h);
    }
    const pixelX = value => pad + (value - xmin) * w / (xmax - xmin || 1);
    const pixelY = value => 10 + h - (ymax === ymin ? h / 2 : (value - ymin) * h / (ymax - ymin));
    overlay?.background(ctx, pixelX, pixelY, dark);
    for (const [index, values] of series.entries()) {
        if (singlePoint) {
            ctx.fillStyle = colors[index];
            ctx.beginPath();
            ctx.arc(pixelX(x[0]), pixelY(values[0]), 3, 0, 2 * Math.PI);
            ctx.fill();
            continue;
        }
        ctx.strokeStyle = colors[index];
        ctx.fillStyle = colors[index];
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        for (let i = 0; i < x.length; ++i) {
            const px = pixelX(x[i]), py = pixelY(values[i]);
            if (result.discrete) ctx.fillRect(px - 1.5, py - 1.5, 3, 3);
            else if (i) ctx.lineTo(px, py);
            else ctx.moveTo(px, py);
        }
        ctx.stroke();
    }
    overlay?.foreground(ctx, pixelX, pixelY, dark);
}

function configurePlots({ model, names, states }) {
    // Keep the user's view when a parameter edit produces the same output columns.
    const schema = JSON.stringify([model, names, states]);
    if (schema === plotSchema) return;
    plotSchema = schema;
    for (const select of [firstSeries, secondSeries, horizontal, vertical]) {
        select.replaceChildren();
        if (select === secondSeries) select.add(new Option(es ? "Ninguna" : "None", ""));
        for (let col = 1; col < names.length; ++col) select.add(new Option(names[col], col));
    }
    secondSeries.value = states.length >= 2 ? "2" : "";
    vertical.value = lesson === "lorenz" && model === "lorenz" ? "3" : "2";
    plots.querySelector("[data-series-controls]").hidden = names.length <= 2;
    vertical.closest("figure").hidden = names.length <= 2;
}

function render() {
    if (!result) return;
    const { names, columns } = result;
    const web = plots.querySelector("[data-cobweb]");
    web.hidden = !(result.discrete && result.states.length === 1);
    if (!web.hidden) cobweb(web, columns[1], result.mapCurve, es);
    const first = firstSeries.value, second = secondSeries.value;
    const showSecond = second !== "" && second !== first;
    panel.querySelector("[data-series]").textContent = es ? (showSecond ? `${names[first]} en azul y ${names[second]} en naranja, en función del tiempo`
                         : `${names[first]} en función del tiempo`)
        : showSecond ? `${names[first]} in blue, ${names[second]} in orange, against time` : `${names[first]} against time`;
    draw(panel.querySelector("[data-time]"), columns[0],
        showSecond ? [columns[first], columns[second]] : [columns[first]]);
    const orbit = panel.querySelector("[data-orbit]");
    if (!orbit.closest("figure").hidden) {
        const x = horizontal.value, y = vertical.value;
        panel.querySelector("[data-phase]").textContent = es
            ? `${names[x]} en horizontal, ${names[y]} en vertical`
            : `${names[x]} horizontal, ${names[y]} vertical`;
        draw(orbit, columns[x], [columns[y]], true, phase.prepare(result, x, y));
    }
}

function showValues(values) {
    if (!values) return;
    const describe = entries => entries.map(([name, value]) => `${name} = ${value}`).join(", ") || (es ? "Ninguna" : "None");
    information.replaceChildren();
    for (const [label, entries] of [
        [es ? "Condiciones iniciales" : "Initial conditions", values.initial],
        [es ? "Parámetros" : "Parameters", values.parameters],
    ]) {
        const term = document.createElement("dt"), detail = document.createElement("dd");
        term.textContent = label;
        detail.textContent = describe(entries);
        information.append(term, detail);
    }
    information.hidden = false;
}

function download(name, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function axisNotice(keys) {
    if (!keys.length) return "";
    const names = keys.join(", ");
    return es
        ? ` · Se omiten los ajustes de ejes del escritorio (${names}) en la simulación y el archivo descargado. Elige los ejes en las gráficas.`
        : ` · Desktop axis settings (${names}) are omitted from the run and its download. Choose axes in the plots.`;
}

function evaluateModel(inspect) {
    if (worker) return;
    reading = null;
    clearReport(panel);
    const settings = { ...fields(), inspect };
    try {
        const notice = axisNotice(prepareSource(settings).omittedAxes);
        phase.cancel();
        result = undefined;
        plots.hidden = true;
        information.hidden = true;
        const current = new Worker(new URL("./worker.mjs", import.meta.url), { type: "module" });
        worker = current;
        status.textContent = inspect ? (es ? "Leyendo el modelo." : "Reading the model…") : (es ? "Ejecutando XPPAUT." : "Running XPPAUT…");
        for (const control of form.querySelectorAll("input, select, textarea, button")) control.disabled = true;
        form.elements.cancel.disabled = false;
        timer = setTimeout(() => finish(es ? "Se ha alcanzado el límite de ocho segundos." : "The run reached its eight-second limit."), 8000);
        current.onerror = () => { if (worker === current) finish(es ? "No se ha podido iniciar el motor del navegador." : "The browser engine could not start."); };
        current.onmessage = ({ data }) => {
            if (worker !== current) return;
            const info = data.diagnostics;
            const coverage = !info ? "" : es
                ? ` · tiempo solicitado ${info.requested_end_time}, última muestra ${info.last_sample_time ?? "ninguna"}, tiempo del integrador ${info.solver_time ?? "sin medir"}`
                : ` · requested t=${info.requested_end_time}, last sample ${info.last_sample_time ?? "none"}, solver time ${info.solver_time ?? "unmeasured"}`;
            const modes = { corrected: "corregidas", historical: "históricas" };
            const tolerances = !info?.cvode_tolerance_mode ? "" : es
                ? ` · tolerancias CVODE ${modes[info.cvode_tolerance_mode] ?? info.cvode_tolerance_mode} (relativa ${info.effective_rtol}, absoluta ${info.effective_atol})`
                : ` · ${info.cvode_tolerance_mode} CVODE tolerances (relative ${info.effective_rtol}, absolute ${info.effective_atol})`;
            if (data.error) {
                finish("");
                report(panel, data, es);
                status.textContent += coverage + tolerances;
                return;
            }
            showValues(data.values);
            if (inspect) {
                finish((es ? "El modelo se ha cargado correctamente." : "The model loaded successfully.") + notice);
                return;
            }
            result = { settings, model: settings.model, names: data.names, states: data.states,
                columns: data.columns, mapCurve: data.mapCurve, phaseField: data.phaseField };
            plots.querySelector("[data-web-start]").value = 0;
            plots.querySelector("[data-web-count]").value = 12;
            configurePlots(result);
            plots.hidden = false;
            result.discrete = isMapModel(settings.model, settings.source);
            render();
            const stop = info?.status === "event" ? ` · ${es ? "evento global" : "global event"} ${info.event}` :
                info?.status === "section" ? (es ? " · sección alcanzada" : " · section reached") : "";
            finish(`${result.columns[0].length} ${es ? "muestras" : "samples"} · ${title(settings.model)}${stop}${coverage}${tolerances}${notice}`);
        };
        current.postMessage(settings);
    } catch (error) {
        finish("");
        report(panel, error, es);
    }
}

form.addEventListener("submit", event => {
    event.preventDefault();
    evaluateModel(false);
});
form.elements.inspect.addEventListener("click", () => evaluateModel(true));
plots.addEventListener("change", render);

form.addEventListener("input", event => {
    // A file selection is only a request. Keep the current trajectory until
    // valid text arrives. A later edit invalidates any outstanding request.
    if (event.target === form.elements.model_file) return;
    reading = null;
    if (event.target === picker) selectModel();
    if (event.target === form.elements.source) updateRunControls();
    discardRun();
    status.textContent = (es ? "Los ajustes han cambiado. Pulsa Simular para actualizar las gráficas." : "Settings changed. Run the model to update the plots.");
});

function discardRun() {
    clearReport(panel);
    phase.cancel();
    result = undefined;
    plots.hidden = true;
    information.hidden = true;
    form.elements.csv.disabled = true;
}

form.elements.restore.addEventListener("click", () => {
    reading = null;
    try {
        const { settings, omittedAxes } = prepareFile(fields());
        applySettings(Object.entries(settings).map(([name, value]) => [form.elements[name], value]));
        discardRun();
        status.textContent = (es ?
            "Ajustes del archivo aplicados. Comprueba los controles antes de simular." :
            "File settings applied. Check the controls before running.") + axisNotice(omittedAxes);
    } catch (error) { report(panel, error, es); }
});
form.elements.model_file.addEventListener("change", async () => {
    const file = form.elements.model_file.files[0];
    form.elements.model_file.value = ""; // Permit reopening this same file after editing.
    if (!file || worker || picker.value !== "custom") return;
    reading = file;
    try {
        if (file.size > MAX_SOURCE_BYTES)
            throw problem("size", "The model exceeds 16 KiB.", "El modelo supera los 16 KiB.");
        const bytes = await file.arrayBuffer();
        if (reading !== file) return;
        const source = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
        // A textarea would normalize a lone carriage return before validation.
        validateText(source);
        if (!source.trim()) throw problem("empty", "The file is empty. Choose a model with equations.",
            "El archivo está vacío. Elige un modelo con ecuaciones.");
        discardRun();
        form.elements.source.value = source;
        updateRunControls();
        status.textContent = file.name + " · " + (es ? "Archivo local abierto. Inspecciona el modelo o pulsa Simular." :
            "The file is open locally. Inspect or run it.");
    } catch (error) {
        if (reading !== file) return;
        report(panel, error.es ? error : problem("read", "Could not read the file. Choose a UTF-8 .ode file.",
            "No se pudo leer el archivo. Elige un archivo .ode en UTF-8."), es);
    } finally {
        if (reading === file) reading = null;
    }
});
form.elements.cancel.addEventListener("click", () => finish(es ? "Simulación cancelada." : "Simulation cancelled."));
form.elements.ode.addEventListener("click", () => {
    const settings = fields();
    try {
        const { source, omittedAxes } = prepareSource(settings);
        const notice = axisNotice(omittedAxes);
        if (notice && !status.textContent.endsWith(notice)) status.textContent += notice;
        download(`${settings.model}.ode`, source, "text/plain");
    } catch (error) { report(panel, error, es); }
});
form.elements.csv.addEventListener("click", () => {
    if (!result) return;
    const { names, columns, model } = result;
    const rows = [names.join(",")];
    for (let i = 0; i < columns[0].length; ++i) rows.push(columns.map(column => column[i]).join(","));
    download(`${model}.csv`, rows.join("\n") + "\n", "text/csv");
});

const query = new URLSearchParams(window.location.search);
const lesson = query.get("lesson");
const classroom = controls(lesson) && readSettings(lesson, query);
if (classroom) {
    picker.value = "custom";
    form.elements.source.value = modelSource(lesson, classroom);
    const pair = document.querySelector(".xl-language a[hreflang]");
    const back = panel.querySelector('[data-return="' + lesson + '"]');
    for (const link of [back, pair]) {
        if (!link) continue;
        const target = new URL(link.href);
        if (link === back) target.hash = "experiment";
        for (const [key, value] of Object.entries(classroom)) target.searchParams.set(key, value.toFixed(2));
        link.href = target.href;
    }
    back.hidden = false;
    const time = classroom.time.toFixed(2);
    panel.querySelector("[data-compare-time]").textContent = es ? time.replace(".", ",") : time;
    panel.querySelector("[data-classroom]").hidden = false;
} else if (controls(lesson)) {
    status.textContent = es ? "Los ajustes del enlace no son válidos. Vuelve a abrir la práctica." :
        "Invalid lesson settings. Reopen the exercise.";
}
const firstModelLesson = lesson === "first-model";
if (lesson === "direction-field") {
    picker.value = "harmonic";
    panel.querySelector("[data-field-toggle]").checked = true;
}
if (lesson === "hoop") {
    picker.value = "hoop";
    form.elements.total.value = "64";
    form.elements.dt.value = "0.015625";
    form.elements.method.value = "rungekutta";
}
if (lesson === "budworm") {
    picker.value = "budworm";
    form.elements.total.value = "160";
    form.elements.dt.value = "0.0625";
    form.elements.method.value = "rungekutta";
}
if (lesson === "wilson-nullclines") {
    panel.querySelector("[data-field-toggle]").checked = true;
    panel.querySelector("[data-null-toggle]").checked = true;
}
if (lesson === "wilson-cowan" || lesson === "wilson-nullclines") {
    picker.value = "wilson_cowan";
    form.elements.total.value = "200";
    form.elements.dt.value = "0.03125";
    form.elements.method.value = "rungekutta";
}
if (lesson === "lorenz") {
    picker.value = "lorenz";
    form.elements.total.value = "40";
    form.elements.dt.value = "0.01";
    form.elements.method.value = "rungekutta";
}
if (firstModelLesson) {
    picker.value = "logistic";
    form.elements.total.value = "2";
    form.elements.dt.value = "0.01";
    form.elements.method.value = "rungekutta";
}
if (lesson === "cobweb") {
    picker.value = "logistic_map";
    form.elements.iterations.value = "30";
}
selectModel();
if (classroom) {
    const { settings } = prepareFile(fields());
    applySettings(Object.entries(settings).map(([name, value]) => [form.elements[name], value]));
}
panel.hidden = false;
if (classroom || firstModelLesson || ["direction-field", "cobweb", "lorenz", "budworm", "hoop", "wilson-cowan", "wilson-nullclines"].includes(lesson)) evaluateModel(false);
bindSaddle(document.querySelector("#saddle-panel"), es, download);
new ResizeObserver(render).observe(plots);
new MutationObserver(render).observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });

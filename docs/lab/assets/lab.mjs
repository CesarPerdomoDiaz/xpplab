import { MODELS, sourceFor } from "./models.mjs";

const panel = document.querySelector("#xpplab-browser");
const form = panel.querySelector("form");
const picker = form.elements.model;
const status = panel.querySelector("[data-status]");
const plots = panel.querySelector("[data-plots]");
let worker, timer, result;

for (const [id, model] of Object.entries(MODELS)) picker.add(new Option(model.title, id));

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

function selectModel() {
    const model = MODELS[picker.value];
    panel.querySelector("[data-equations]").textContent = model.equations.join("\n");
    panel.querySelector("[data-model-inputs]").replaceChildren(
        ...Object.entries(model.parameters).map(([name, [value, min, max]]) =>
            field(`par_${name}`, name, value, min, max)),
        ...Object.entries(model.states).map(([name, value]) =>
            field(`init_${name}`, `${name} at t=0`, value, -10, 10)),
    );
}

function finish(message) {
    worker?.terminate();
    worker = undefined;
    clearTimeout(timer);
    for (const control of form.querySelectorAll("input, select, button")) control.disabled = false;
    form.elements.cancel.disabled = true;
    form.elements.csv.disabled = !result;
    status.textContent = message;
}

const fields = () => Object.fromEntries(new FormData(form));

function draw(canvas, x, series, equalScale = false) {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
    const width = rect.width, height = rect.height;
    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    const dark = document.body.dataset.mdColorScheme === "slate";
    const colors = dark ? ["#6dc3ff", "#ffae80"] : ["#14598d", "#aa492d"];
    const pad = 47, w = width - pad - 10, h = height - pad - 10;
    let xmin = Math.min(...x), xmax = Math.max(...x);
    let ymin = Math.min(...series.map(y => Math.min(...y)));
    let ymax = Math.max(...series.map(y => Math.max(...y)));
    if (equalScale) {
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
    for (const [index, values] of series.entries()) {
        ctx.strokeStyle = colors[index];
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        for (let i = 0; i < x.length; ++i) {
            const px = pad + (x[i] - xmin) * w / (xmax - xmin || 1);
            const py = 10 + h - (ymax === ymin ? h / 2 : (values[i] - ymin) * h / (ymax - ymin));
            if (i) ctx.lineTo(px, py);
            else ctx.moveTo(px, py);
        }
        ctx.stroke();
    }
}

function render() {
    if (!result) return;
    const { names, columns: [t, x, y] } = result;
    panel.querySelector("[data-series]").textContent = `${names[0]} in blue, ${names[1]} in orange, against time`;
    panel.querySelector("[data-phase]").textContent = `${names[0]} horizontal, ${names[1]} vertical`;
    draw(panel.querySelector("[data-time]"), t, [x, y]);
    draw(panel.querySelector("[data-orbit]"), x, [y], true);
}

function download(name, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

form.addEventListener("submit", event => {
    event.preventDefault();
    if (worker) return;
    const settings = fields();
    try {
        sourceFor(settings);
        result = undefined;
        plots.hidden = true;
        const current = new Worker(new URL("./worker.mjs", import.meta.url), { type: "module" });
        worker = current;
        status.textContent = "Running XPPAUT…";
        for (const control of form.querySelectorAll("input, select, button")) control.disabled = true;
        form.elements.cancel.disabled = false;
        timer = setTimeout(() => finish("The run reached its eight-second limit."), 8000);
        current.onerror = () => { if (worker === current) finish("The browser engine could not start."); };
        current.onmessage = ({ data }) => {
            if (worker !== current) return;
            if (data.error) {
                finish(data.error);
                return;
            }
            result = { model: settings.model, names: Object.keys(MODELS[settings.model].states), columns: data.columns };
            plots.hidden = false;
            render();
            finish(`${result.columns[0].length} samples · ${MODELS[settings.model].title}`);
        };
        current.postMessage(settings);
    } catch (error) {
        finish(error.message);
    }
});

form.addEventListener("input", event => {
    if (event.target === picker) selectModel();
    result = undefined;
    plots.hidden = true;
    form.elements.csv.disabled = true;
    status.textContent = "Settings changed. Run the model to update the plots.";
});
form.elements.cancel.addEventListener("click", () => finish("Simulation cancelled."));
form.elements.ode.addEventListener("click", () => {
    const settings = fields();
    try { download(`${settings.model}.ode`, sourceFor(settings), "text/plain"); }
    catch (error) { status.textContent = error.message; }
});
form.elements.csv.addEventListener("click", () => {
    if (!result) return;
    const { names, columns: [t, x, y], model } = result;
    const rows = [`T,${names.join(",")}`];
    for (let i = 0; i < t.length; ++i) rows.push(`${t[i]},${x[i]},${y[i]}`);
    download(`${model}.csv`, rows.join("\n") + "\n", "text/csv");
});

selectModel();
new ResizeObserver(render).observe(plots);
new MutationObserver(render).observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });

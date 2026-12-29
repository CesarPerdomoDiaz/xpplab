import { blank, examples, experiment, readSnapshot, same, snapshot, toCSV } from "./grid-study.mjs";
import { pythonReplay } from "./grid-replay.mjs";
import { gridView } from "./grid-view.mjs";
import { clearReport, problem, report } from "./diagnostics.mjs";

const panel = document.querySelector(".parameter-map");
const get = selector => panel.querySelector(selector);
const es = document.documentElement.lang === "es";
const view = gridView(panel, es);
const picker = get("#grid-example"), file = get("#grid-file"), status = get("[role=status]");
const run = get("[data-run]"), row = get("[data-row]"), cancel = get("[data-cancel]");
const completed = data => data.cells.filter(c => c.status === "measured").length;
const resumable = data => data.stop === "budget" || data.stop === "cancelled";
let current, active;

function empty(id) {
    const study = experiment(id);
    return { study, cells: blank(study), traces: [], stop: "idle", selected: id === "harmonic" ? 0 : 17 };
}

function install(next) {
    current = next;
    picker.value = current.study.id;
    view.build(current);
    const url = new URL(location.href);
    url.searchParams.set("lesson", current.study.id);
    history.replaceState(history.state, "", url);
    document.dispatchEvent(new Event("xpplab:lesson"));
}

function controls() {
    const busy = Boolean(active);
    picker.disabled = file.disabled = run.disabled = row.disabled = busy;
    cancel.disabled = !busy;
    run.textContent = resumable(current) ? (es ? "Reanudar mapa" : "Resume map") :
        (es ? "Calcular mapa" : "Run map");
    get("progress").value = completed(current);
    for (const button of panel.querySelectorAll("[data-download]")) {
        button.disabled = busy || (button.dataset.download !== "ode" && current.stop === "idle") ||
            (button.dataset.download === "py" && (!completed(current) || !["completed", "cancelled", "budget"].includes(current.stop)));
    }
}

function describe(data, replay = false) {
    const label = es ? {
        idle: "Calcula el mapa completo o avanza una fila.", completed: "Mapa completo.",
        budget: "Mapa parcial. Se alcanzó el límite de la fila.", cancelled: "Mapa parcial. Cálculo cancelado.",
        failed: "Mapa incompleto. Falló un ensayo.", unresolved: "Mapa incompleto. No se pudo verificar un ensayo.",
        running: "Calculando el mapa…",
    } : {
        idle: "Run the whole map or advance one row.", completed: "Map complete.",
        budget: "Partial map. Row limit reached.", cancelled: "Partial map. Calculation cancelled.",
        failed: "Incomplete map. A trial failed.", unresolved: "Incomplete map. A trial could not be verified.",
        running: "Computing the map…",
    };
    const prefix = replay ? (es ? "Mapa guardado verificado. " : "Saved map verified. ") : "";
    const n = completed(data);
    status.textContent = prefix + label[data.stop] + " " + n + "/" + data.cells.length +
        (es ? " celdas medidas." : " cells measured.");
    get("progress").value = n;
    const failure = data.cells[n];
    if (failure?.error || failure?.status === "unresolved") {
        const log = get("[data-engine-log]");
        log.hidden = false;
        log.querySelector("pre").textContent = failure.error || JSON.stringify(failure.diagnostics, null, 2);
    }
}

function stop() {
    clearTimeout(active?.timer);
    active?.worker?.terminate();
    active = null;
    controls();
}

function cancelled() {
    if (!active) return;
    if (active.running && !active.replay) {
        current.stop = "cancelled";
        describe(current);
    } else status.textContent = es ? "Operación cancelada. Se conserva el mapa anterior." :
        "Operation cancelled. The previous map is unchanged.";
    stop();
}
cancel.onclick = cancelled;
window.addEventListener("pagehide", cancelled);

function mismatch() {
    return problem("replay", "Replay differs from the saved engine, coordinates, measurements or diagnostics. The previous map is unchanged.",
        "El motor, las coordenadas, las mediciones o los diagnósticos difieren del mapa guardado. Se conserva el mapa anterior.");
}

function compute(oneRow, replay = null) {
    if (active) return;
    clearReport(panel);
    const data = replay ? empty(replay.study.id) : resumable(current) ? current : empty(picker.value);
    const width = data.study.axes[0].values.length;
    const end = replay ? replay.attempted : oneRow ? (Math.floor(completed(data) / width) + 1) * width : data.cells.length;
    const job = { replay, running: false };
    active = job;
    controls();
    status.textContent = replay ? (es ? "Verificando el mapa guardado…" : "Verifying saved map…") :
        (es ? "Iniciando XPPAUT…" : "Starting XPPAUT…");

    function fail(error) {
        if (active !== job) return;
        stop();
        report(panel, error, es);
    }
    function finish() {
        if (replay) {
            data.selected = replay.saved.selected;
            data.stop = replay.saved.stop;
            if (!same(snapshot(data), replay.saved)) return fail(mismatch());
            install(data);
        } else if (data.stop === "running") {
            data.stop = completed(data) === data.cells.length ? "completed" : "budget";
        }
        stop();
        describe(data, Boolean(replay));
    }
    function interrupt(message) {
        if (active !== job) return;
        if (replay || !job.running) return fail(problem("worker",
            "The map worker could not finish. Check the browser engine and try again.",
            "El cálculo no pudo terminar. Comprueba el motor del navegador e inténtalo de nuevo."));
        accept({ index: job.index, cell: { status: "failed", value: null, error: message, diagnostics: null } });
    }
    function deadline() {
        clearTimeout(job.timer);
        job.timer = setTimeout(() => interrupt("Worker timed out after eight seconds."), 8000);
    }
    function next() {
        job.index = completed(data);
        if (job.index === end) return finish();
        deadline();
        job.worker.postMessage({ index: job.index });
    }
    function accept({ index, cell, trace }) {
        if (index !== job.index || !cell || (cell.status === "measured" && !trace))
            return interrupt("Invalid trial response.");
        if (replay && !same(cell, replay.saved.cells[index])) return fail(mismatch());
        data.cells[index] = cell;
        data.traces[index] = trace;
        if (!replay) {
            view.paint(index);
            if (cell.status !== "measured") view.select(index);
            const n = completed(data);
            get("progress").value = n;
            if (n % width === 0) describe(data);
        }
        if (cell.status !== "measured") {
            data.stop = cell.status;
            return finish();
        }
        next();
    }
    try {
        const worker = new Worker(new URL("./grid-worker.mjs", import.meta.url), { type: "module" });
        job.worker = worker;
        worker.onerror = () => interrupt("Worker stopped unexpectedly.");
        worker.onmessage = ({ data: reply }) => {
            if (job !== active) return;
            if (reply.error) return interrupt(reply.error);
            if (job.running) return accept(reply);
            const expected = replay ? replay.saved.engineSha256 : data.engineSha256;
            if (!reply.engineSha256 || (expected && reply.engineSha256 !== expected)) return fail(mismatch());
            data.engineSha256 = reply.engineSha256;
            data.stop = "running";
            job.running = true;
            if (!replay && data !== current) install(data);
            next();
        };
        deadline();
        worker.postMessage({ id: data.study.id });
    } catch { interrupt("Worker creation failed."); }
}

file.onchange = async () => {
    const item = file.files[0];
    file.value = "";
    if (!item || active) return;
    const job = {};
    active = job;
    controls();
    clearReport(panel);
    try {
        if (item.size > 131072) throw problem("size", "Map files must fit within 128 KiB.",
            "El mapa no puede superar los 128 KiB.");
        const bytes = await item.arrayBuffer();
        if (job !== active) return;
        const replay = readSnapshot(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
        stop();
        compute(false, replay);
    } catch (error) {
        if (job !== active) return;
        stop();
        report(panel, error.es ? error : { code: "read", error: error.message }, es);
    }
};

for (const button of panel.querySelectorAll("[data-download]")) button.onclick = () => {
    const type = button.dataset.download;
    const text = type === "csv" ? toCSV(current) : type === "py" ? pythonReplay(current) :
        type === "ode" ? experiment(current.study.id, current.selected).source :
        JSON.stringify(snapshot(current), null, 2) + "\n";
    const mime = type === "csv" ? "text/csv" : type === "json" ? "application/json" : "text/plain";
    const a = document.createElement("a");
    const url = URL.createObjectURL(new Blob([text], { type: mime }));
    a.href = url;
    a.download = current.study.id + (type === "ode" ? "-cell-" + (current.selected + 1) : "-map") + "." + type;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
};

function choose() {
    clearReport(panel);
    install(empty(picker.value));
    controls();
    describe(current);
}
picker.onchange = choose;
run.onclick = () => compute(false);
row.onclick = () => compute(true);
const id = new URL(location.href).searchParams.get("lesson");
if (Object.hasOwn(examples, id)) picker.value = id;
choose();
panel.hidden = false;

// Each trajectory is produced by the browser's XPPAUT worker. The only
// continuous reference used here is the analytical solution x = exp(-k t).
import { sourceFor } from "../../lab/assets/models.mjs";

const exact = (k, t) => Math.exp(-k * t);
const rates = [1, 2, 3];
const steps = [1, .5, .25, .125, .0625];

export function cases(k, h) {
    if (!rates.includes(k) || !steps.includes(h)) throw Error("Invalid cooling settings");
    return [
        ...[h, h / 2, h / 4].map(dt => ({ k, dt, method: "rungekutta" })),
        ...[1e-3, 1e-8].map(tol => ({ k, dt: h, method: "cvode", tol })),
    ];
}

export function requestFor({ k, dt, method, tol }) {
    const source = ["par k=" + k, "x'=-k*x", "init x=1"];
    if (tol) source.push("@ tol=" + tol + ",atol=" + tol);
    source.push("done", "");
    return { model: "custom", source: source.join("\n"), method, total: "4", dt: String(dt) };
}

// A successful status alone does not establish that the saved rows are
// comparable. The binary steps make every requested time exactly representable.
export function measure(data, spec) {
    const { k, dt, method, tol } = spec;
    const d = data?.diagnostics;
    const n = 4 / dt + 1;
    if (data?.error || d?.status !== "completed" || d.requested_end_time !== 4 ||
        d.start_time !== 0 || d.solver_time !== 4 || d.last_sample_time !== 4 ||
        d.output_coordinate !== "time" || d.event !== 0 || d.poincare_mode !== 0 ||
        d.nout !== 1 || d.trans !== 0 || d.samples !== n || d.dt !== dt || d.method !== method ||
        (tol && (d.effective_atol !== tol || d.effective_rtol !== tol)) ||
        data.names?.join() !== "T,X" || data.columns?.length !== 2 ||
        data.columns[0]?.length !== n || data.columns[1]?.length !== n ||
        data.columns[1][0] !== 1 || data.values?.parameters?.[0]?.[0] !== "k" ||
        data.values.parameters[0][1] !== k) return null;
    const [times, x] = data.columns;
    let maximum = 0;
    for (let i = 0; i < n; ++i) {
        const t = times[i];
        if (t !== i * dt || !Number.isFinite(x[i])) return null;
        if (Number.isInteger(t)) maximum = Math.max(maximum, Math.abs(x[i] - exact(k, t)));
    }
    return { ...spec, times, x, maximum };
}

function csv(runs) {
    const rows = ["method,k,dt,rtol,atol,t,x,exact,abs_error,common_time"];
    for (const { method, k, dt, tol, times, x } of runs) {
        times.forEach((t, i) => {
            const ref = exact(k, t);
            rows.push([method, k, dt, tol, tol, t, x[i], ref, Math.abs(x[i] - ref),
                Number.isInteger(t) ? 1 : 0].join(","));
        });
    }
    return rows.join("\n") + "\n";
}

function plot(svg, { k, dt, times, x }, format) {
    svg.replaceChildren();
    function draw(tag, attrs, text) {
        const e = document.createElementNS(svg.namespaceURI, tag);
        for (const [name, value] of Object.entries(attrs)) e.setAttribute(name, value);
        if (text !== undefined) e.textContent = text;
        svg.append(e);
    }
    // Leave room for a small negative undershoot. The table and point
    // readout retain values too close to zero to distinguish on this scale.
    const bottom = Math.min(0, ...x);
    const top = Math.ceil(Math.max(1, ...x));
    const u = t => 37 + 78 * t;
    const v = y => 160 - 139 * (y - bottom) / (top - bottom);
    for (let i = 0; i <= 4; ++i) {
        draw("line", { x1: u(i), y1: 21, x2: u(i), y2: 160 });
        draw("text", { x: u(i), y: 180 }, i);
    }
    for (const y of [0, top / 2, top]) {
        draw("line", { x1: u(0), y1: v(y), x2: u(4), y2: v(y) });
        draw("text", { x: 16, y: v(y) + 5 }, format(y));
    }
    draw("text", { x: 42, y: 14 }, "x");
    draw("text", { x: 364, y: 180 }, "t");
    const observed = Array.from(times, (t, i) => [u(t), v(x[i])]);
    const reference = Array.from({ length: 161 }, (_, i) => [u(i / 40), v(exact(k, i / 40))]);
    draw("polyline", { points: observed.join(" "), class: "measured" });
    draw("polyline", { points: reference.join(" "), class: "exact" });
    for (const t of [0, 1, 2, 3, 4]) {
        draw("circle", { cx: u(t), cy: v(x[t / dt]), r: 3.8, class: "sample" });
    }
    const marker = document.createElementNS(svg.namespaceURI, "circle");
    marker.setAttribute("class", "probe");
    marker.setAttribute("r", "7");
    svg.append(marker);
    return i => {
        marker.setAttribute("cx", observed[i][0]);
        marker.setAttribute("cy", observed[i][1]);
    };
}

function bind(panel) {
    const es = panel.lang === "es";
    const say = (en, spanish) => es ? spanish : en;
    const format = value => String(value).replace(".", es ? "," : ".");
    const scientific = v => v === 0 ? "0" : format(v.toExponential(3));
    const el = selector => panel.querySelector(selector);
    const k = el("[name=k]"), h = el("[name=h]"), curve = el("[name=curve]");
    const sample = el("[name=sample]"), status = el("[role=status]");
    const run = el("button"), results = el("[data-results]"), file = el("[data-model]");
    const download = el("[data-csv]"), pair = document.querySelector(".xl-language a[hreflang]");
    const uri = (text, type) => "data:text/" + type + ";charset=utf-8," + encodeURIComponent(text);
    const params = new URLSearchParams(location.search);
    const valid = [k, h].every(field => {
        const values = params.getAll(field.name);
        return !values.length || (values.length === 1 && Array.from(field.options).some(o => o.value === values[0]));
    });
    if (valid) for (const field of [k, h]) field.value = params.get(field.name) ?? field.options[0].value;
    const specs = () => cases(Number(k.value), Number(h.value));
    const title = spec => spec.tol ? "CVODE · " + spec.tol.toExponential(0) : "RK4 · " + format(spec.dt);
    const compare = run.textContent;
    let runs, worker, timer, mark, selectedTime;
    function links(changed) {
        const query = new URLSearchParams({ k: k.value, h: h.value });
        if (pair) pair.search = query;
        if (changed) {
            const url = new URL(location.href);
            url.search = query;
            url.hash = "experiment";
            try { history.replaceState(history.state, "", url); } catch { /* Optional bookmark. */ }
            document.dispatchEvent(new Event("xpplab:lesson"));
        }
    }
    function stop(message) {
        clearTimeout(timer);
        worker?.terminate();
        worker = null;
        run.textContent = compare;
        status.textContent = message;
    }
    function reset(message) {
        stop(message);
        runs = [];
        results.hidden = true;
        file.removeAttribute("href");
        download.removeAttribute("href");
    }
    function read() {
        const row = runs[curve.selectedIndex];
        const i = sample.valueAsNumber, t = row.times[i], value = row.x[i];
        const ref = exact(row.k, t);
        mark(i);
        const point = "t = " + format(t);
        el("[data-time]").textContent = point;
        const summary = say("Computed ", "Cálculo ") + scientific(value) +
            say(" · Exact ", " · Valor exacto ") + scientific(ref) +
            say(" · Absolute error ", " · Error absoluto ") + scientific(Math.abs(value - ref));
        sample.setAttribute("aria-valuetext", point + ". " + summary);
        el("[data-readout]").textContent = summary;
    }
    function select() {
        const row = runs[curve.selectedIndex];
        mark = plot(el("svg"), row, format);
        sample.max = row.times.length - 1;
        sample.value = Math.round(selectedTime / row.dt);
        file.href = uri(sourceFor(requestFor(row)), "plain");
        read();
    }
    function show() {
        const body = el("tbody");
        body.replaceChildren();
        curve.replaceChildren();
        for (const item of runs) {
            const label = title(item);
            curve.add(new Option(label));
            const tr = body.insertRow();
            const name = document.createElement("th");
            name.scope = "row";
            name.textContent = label;
            tr.append(name);
            tr.insertCell().textContent = scientific(item.x.at(-1));
            tr.insertCell().textContent = scientific(item.maximum);
        }
        const [base, half, quarter] = runs;
        const ratio = half.maximum / quarter.maximum;
        el("[data-ratio]").textContent = half.maximum > 0 && quarter.maximum > 0 ?
            say("Error ratio (h/2 to h/4) ", "Cociente de errores (h/2 frente a h/4) ") +
            format(ratio.toFixed(2)) + " · log₂ = " + format(Math.log2(ratio).toFixed(2)) :
            say("A zero measured error prevents estimating the order.", "Con un error medido nulo no se puede estimar el orden.");
        download.href = uri(csv(runs), "csv");
        selectedTime = 4;
        select();
        results.hidden = false;
        stop(base.x[1] > 1 ?
            say("All five runs finished. The first RK4 step increases x even though the exact solution decreases. Reduce h and compare again.",
                "Las cinco simulaciones terminaron. El primer paso de RK4 aumenta x aunque la solución exacta disminuye. Reduce h y vuelve a comparar.") :
            say("All five runs finished. The first RK4 step decreases x. Check the errors before accepting the result.",
                "Las cinco simulaciones terminaron. El primer paso de RK4 reduce x. Comprueba los errores antes de aceptar el resultado."));
    }

    run.onclick = () => {
        if (worker) return reset(say("Comparison cancelled.", "Comparación cancelada."));
        reset(say("Computing five runs…", "Calculando cinco trayectorias…"));
        const series = specs();
        function next() {
            const spec = series[runs.length];
            const failed = say("Incomplete comparison. Check the model on the desktop or try again.",
                "Comparación incompleta. Comprueba el modelo en la aplicación de escritorio o vuelve a intentarlo.");
            try {
                const current = new Worker(new URL("../../lab/assets/worker.mjs", import.meta.url), { type: "module" });
                worker = current;
                const fail = () => { if (worker === current) reset(failed); };
                timer = setTimeout(fail, 30000);
                current.onerror = fail;
                current.onmessage = ({ data }) => {
                    if (worker !== current) return;
                    const row = measure(data, spec);
                    if (!row) return fail();
                    clearTimeout(timer);
                    current.terminate();
                    runs.push(row);
                    if (runs.length === series.length) show();
                    else next();
                };
                current.postMessage(requestFor(spec));
                run.textContent = say("Cancel", "Cancelar");
            } catch { reset(failed); }
        }
        next();
    };
    for (const field of [k, h]) field.onchange = () => {
        reset(say("Settings changed. Compare again.", "Los ajustes han cambiado. Vuelve a comparar."));
        links(true);
    };
    curve.onchange = select;
    sample.oninput = () => {
        selectedTime = runs[curve.selectedIndex].times[sample.valueAsNumber];
        read();
    };
    if (!valid) status.textContent = say("Invalid link. Using the defaults.", "Enlace no válido. Se usan los valores iniciales.");
    links(false);
    panel.hidden = false;
}

const panel = typeof document !== "undefined" && document.querySelector("[data-methods]");
if (panel) bind(panel);

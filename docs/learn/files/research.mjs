import { controls, modelSource, readSettings } from "../../lab/assets/classroom.mjs";
import { spring } from "./classroom.mjs";

// A complete trajectory is a precondition for offering a CSV. Compare both
// coordinates at all observation times, even when the display shows just one.
export function compareRun(data, zeta) {
    const info = data.diagnostics;
    if (data.error || info?.status !== "completed" || info.solver_time !== 12 ||
        info.dt !== 1 / 64 || info.method !== "rungekutta" ||
        data.names?.join() !== "T,X,V" || data.columns?.length !== 3 ||
        !data.columns.every(column => column.length === 769)) return null;
    const [times, x, v] = data.columns;
    const lines = ["zeta,t,x,v,x_exact,v_exact"];
    let error = 0;
    for (let i = 0; i <= 768; ++i) {
        const t = times[i];
        // A missing value at a zero crossing must not coerce to zero.
        if (t !== i / 64 || !Number.isFinite(x[i]) || !Number.isFinite(v[i])) return null;
        const [u, w] = spring(zeta, t);
        error = Math.max(error, Math.abs(x[i] - u), Math.abs(v[i] - w));
        if (!(error <= 1e-6)) return null;
        lines.push([zeta, t, x[i], v[i], u, w].join(","));
    }
    return { error, csv: lines.join("\n") + "\n" };
}

function roots(zeta) {
    const gap = Math.sqrt(Math.abs(zeta ** 2 - 1));
    return zeta < 1 ? [[-zeta, gap], [-zeta, -gap]] : [[-zeta + gap, 0], [-zeta - gap, 0]];
}

function draw(svg, zeta) {
    const group = svg.querySelector("g");
    group.replaceChildren();
    function point([x, y], selected) {
        const dot = document.createElementNS(svg.namespaceURI, "circle");
        dot.setAttribute("cx", 302 + 70 * x);
        dot.setAttribute("cy", 92 - 70 * y);
        dot.setAttribute("r", selected ? 6 : 1.8);
        if (selected) dot.setAttribute("class", "selected");
        group.append(dot);
    }
    for (let i = 0; i <= 40; ++i) for (const root of roots(i / 20)) point(root, false);
    for (const root of roots(zeta)) point(root, true);
}

// Check the extracted members only. No archive parsing, execution or uploads.
async function checkCopies(files) {
    const names = ["damping.ode", "research.py", "trajectories.csv", "sweep.csv", "spring.pdf"];
    const byName = new Map(Array.from(files, file => [file.name, file]));
    const report = byName.get("manifest.json");
    if (files.length !== 6 || !report || report.size > 65536 ||
        names.some(name => !byName.has(name) || byName.get(name).size > 8 * 1024 ** 2)) return null;
    const { sha256 } = JSON.parse(await report.text());
    if (!sha256 || Object.keys(sha256).length !== names.length ||
        names.some(name => !/^[a-f0-9]{64}$/.test(sha256[name]))) return null;
    const changed = [];
    for (const name of names) {
        const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", await byName.get(name).arrayBuffer()));
        if (Array.from(digest, b => b.toString(16).padStart(2, "0")).join("") !== sha256[name]) changed.push(name);
    }
    return changed;
}

function bindCopies(panel, es) {
    if (!globalThis.crypto?.subtle) return;
    const input = panel.querySelector("input"), result = panel.querySelector('[role="status"]');
    let revision = 0;
    input.addEventListener("change", async () => {
        const current = ++revision;
        result.textContent = es ? "Comprobando archivos…" : "Checking files…";
        const changed = await checkCopies(input.files).catch(() => null);
        if (current !== revision) return;
        if (!changed) result.textContent = es ? "No se pudo verificar el conjunto. Elige los seis archivos originales." :
            "Could not check the set. Choose all six original files.";
        else if (changed.length) result.textContent = (es ? "Archivos que difieren del registro — " :
            "Files that differ from the manifest — ") + changed.join(", ");
        else result.textContent = es ? "Las cinco sumas coinciden con el registro." : "All five checksums match the manifest.";
    });
    panel.hidden = false;
}

function bind(panel) {
    const es = document.documentElement.lang === "es";
    bindCopies(document.querySelector("[data-copies]"), es);
    const field = name => panel.querySelector('[name="' + name + '"]');
    const status = panel.querySelector('[role="status"]');
    const run = panel.querySelector("button");
    const csv = panel.querySelector("[data-csv]");
    const script = document.querySelector("[data-replay]");
    const uri = (source, type = "plain") => "data:text/" + type + ";charset=utf-8," + encodeURIComponent(source);
    const schema = controls("damping");
    const settings = readSettings("damping", new URLSearchParams(location.search));
    const format = (v, places = 4) => (v === 0 ? 0 : v).toFixed(places).replace(".", es ? "," : ".");
    const params = () => ({ zeta: field("zeta").valueAsNumber, time: field("time").valueAsNumber });
    const withSettings = url => {
        for (const [name, value] of Object.entries(params())) url.searchParams.set(name, value.toFixed(2));
        return url.href;
    };
    let worker, timer, template;
    function finish(message) {
        clearTimeout(timer);
        worker?.terminate();
        worker = null;
        run.disabled = false;
        status.textContent = message;
    }
    function updateReplay() {
        const { zeta, time } = params();
        const line = "ZETA, TIME, SPANISH = " + [zeta.toFixed(2), time.toFixed(2), es ? "True" : "False"].join(", ");
        script.href = uri(template.replace(/^ZETA, TIME, SPANISH = .*$/m, line));
        script.textContent = es ? "Descargar research.py con estos ajustes" : "Download research.py with these settings";
    }
    function update() {
        finish("");
        csv.hidden = true;
        csv.removeAttribute("href");
        for (const name of Object.keys(schema)) {
            const input = field(name), value = format(input.valueAsNumber, 2);
            input.parentElement.querySelector("span").textContent = value;
            input.setAttribute("aria-valuetext", value);
        }
        const { zeta, time } = params();
        const [x, v] = spring(zeta, time);
        const [[u, w], [r]] = roots(zeta);
        draw(panel.querySelector("svg"), zeta);
        const pair = w ? format(u) + " ± " + format(w) + "i" :
            zeta === 1 ? (es ? "−1 (doble)" : "−1 (double)") : format(u) + " / " + format(r);
        panel.querySelector("[data-roots]").textContent = pair;
        panel.querySelector("[data-state]").textContent = "x = " + format(x, 6) + " · v = " + format(v, 6);
        for (const link of document.querySelectorAll(".xl-language a[hreflang], [data-spring-link]"))
            link.href = withSettings(new URL(link.href));
        panel.querySelector("[data-model]").href = uri(modelSource("damping", { zeta }));
        if (template) updateReplay();
    }
    for (const [name, spec] of Object.entries(schema)) {
        const input = field(name);
        Object.assign(input, { min: spec.min, max: spec.max, step: spec.step, value: settings?.[name] ?? spec.initial });
        input.addEventListener("input", update);
        input.addEventListener("change", () => {
            const url = new URL(location.href);
            url.search = "";
            url.hash = "experiment";
            try { history.replaceState(history.state, "", withSettings(url)); } catch { /* Optional. */ }
        });
    }
    run.addEventListener("click", () => {
        const values = params();
        csv.hidden = true;
        csv.removeAttribute("href");
        status.textContent = es ? "Calculando…" : "Computing…";
        run.disabled = true;
        const failed = es ? "No se pudo verificar la simulación. Prueba con el programa de Python." :
            "Could not verify this run. Try the Python replay.";
        try {
            const current = new Worker(new URL("../../lab/assets/worker.mjs", import.meta.url), { type: "module" });
            worker = current;
            timer = setTimeout(() => finish(failed), 30000);
            current.onerror = () => { if (worker === current) finish(failed); };
            current.onmessage = ({ data }) => {
                if (worker !== current) return;
                const result = compareRun(data, values.zeta);
                if (!result) return finish(failed);
                const i = values.time * 64;
                const error = result.error.toExponential(2).replace(".", es ? "," : ".");
                csv.href = uri(result.csv, "csv");
                csv.hidden = false;
                finish((es ? "769 muestras verificadas. Error máximo absoluto en x y v" :
                    "769 samples checked. Maximum absolute error in x and v") + " = " + error +
                    ". XPPAUT (t = " + format(values.time, 2) + ") · x = " +
                    format(data.columns[1][i], 6) + " · v = " + format(data.columns[2][i], 6));
            };
            current.postMessage({ model: "custom", source: modelSource("damping", values),
                method: "rungekutta", total: "12", dt: "0.015625" });
        } catch { finish(failed); }
    });
    update();
    if (!settings) finish(es ? "Enlace no válido. Se muestran los valores iniciales." :
        "Invalid link. Showing the defaults.");
    panel.hidden = false;
    // Keep an ordinary, clearly labelled default download without JavaScript or fetch.
    fetch(script.href).then(async response => {
        if (!response.ok) return;
        const text = await response.text();
        if (!/^ZETA, TIME, SPANISH = 0\.25, 4\.00, False$/m.test(text)) return;
        template = text;
        updateReplay();
    }).catch(() => {});
}

if (typeof document !== "undefined") bind(document.querySelector("[data-research]"));

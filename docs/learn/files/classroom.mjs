import { controls, modelSource, readSettings } from "../../lab/assets/classroom.mjs";

// Exact solutions for independent comparison with the XPPAUT simulation.
// x'' + 2ζx' + x = 0, x(0) = 1, v(0) = 0. Limit at the repeated root is explicit.
export function spring(zeta, t) {
    const w = Math.sqrt(Math.abs(1 - zeta ** 2));
    const s = w === 0 ? t : (zeta < 1 ? Math.sin(w * t) : Math.sinh(w * t)) / w;
    const c = zeta < 1 ? Math.cos(w * t) : Math.cosh(w * t);
    const decay = Math.exp(-zeta * t);
    return [decay * (c + zeta * s), -decay * s];
}

// Solve the linear equation for 1/x² without dividing by the initial state.
export function pitchfork(a, start, t) {
    const integral = a === 0 ? 2 * t : Math.expm1(2 * a * t) / a;
    return start * Math.exp(a * t) / Math.sqrt(1 + start ** 2 * integral);
}

function axes(svg, horizontal, vertical) {
    svg.replaceChildren();
    const series = horizontal === "t";
    const x = u => series ? 32 + 20 * u : 150 + 86 * u;
    const y = v => 110 - 86 * v;
    const min = series ? 0 : -1, max = series ? 12 : 1;
    function draw(tag, attrs, text) {
        const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        if (text !== undefined) node.textContent = text;
        svg.append(node);
    }
    function line(points, style) {
        const coords = points.map(([u, v]) => x(u).toFixed(2) + "," + y(v).toFixed(2));
        draw("polyline", { points: coords.join(" "), class: style });
    }
    const label = (cx, cy, text) => draw("text", { x: cx, y: cy, "text-anchor": "middle" }, text);
    for (const v of [-1, 0, 1]) {
        line([[min, v], [max, v]], v === 0 ? "axis" : "grid");
        label(x(min) - 16, y(v) + 5, v);
    }
    for (const u of series ? [0, 3, 6, 9, 12] : [-1, 0, 1]) {
        line([[u, -1], [u, 1]], u === 0 ? "axis" : "grid");
        label(x(u), 214, u);
    }
    label(x(min), 15, vertical);
    label(x(max) + 16, 215, horizontal);
    return {
        line,
        guide: u => line([[u, -1], [u, 1]], "guide"),
        dot: ([u, v]) => draw("circle", { cx: x(u), cy: y(v), r: 5.5 }),
        start: ([u, v]) => draw("rect", { x: x(u) - 4, y: y(v) - 4, width: 8, height: 8 }),
    };
}

function drawGraphs(panel, values, es, fmt) {
    const { zeta, a, start, time } = values;
    const [left, right] = panel.querySelectorAll("svg");
    const graph = axes(right, "t", "x");
    const times = Array.from({ length: 385 }, (_, i) => i / 32);
    graph.guide(time);
    if (zeta !== undefined) {
        const plane = axes(left, "x", "v");
        const points = times.map(t => spring(zeta, t));
        for (const [plot, curve] of [[plane, points], [graph, times.map((t, i) => [t, points[i][0]])]]) {
            const index = time * 32;
            plot.line(curve.slice(index), "future");
            plot.line(curve.slice(0, index + 1), "past");
            plot.start(curve[0]);
            plot.dot(curve[index]);
        }
        const [x, v] = spring(zeta, time);
        const state = "x = " + fmt(x) + ", v = " + fmt(v) + ". ";
        if (zeta < 1) {
            const crossing = (Math.PI / 2 + Math.asin(zeta)) / Math.sqrt(1 - zeta ** 2);
            const mode = zeta === 0 ? (es ? "Sin amortiguamiento." : "Undamped.")
                : (es ? "Régimen subamortiguado." : "Underdamped.");
            return state + mode + (es ? " Primer cruce por x = 0 en t ≈ " : " First crossing of x = 0 at t ≈ ") +
                fmt(crossing, 2) + ".";
        }
        return state + (zeta === 1 ? (es ? "Amortiguamiento crítico." : "Critical damping.")
            : (es ? "Régimen sobreamortiguado." : "Overdamped.")) +
            (es ? " Se acerca a cero sin cruzarlo." : " Approaches zero without crossing.");
    }
    const branches = axes(left, "a", "x");
    branches.guide(a);
    branches.line([[-1, 0], [0, 0]], "stable");
    branches.line([[0, 0], [1, 0]], "other");
    const roots = Array.from({ length: 101 }, (_, i) => i / 100);
    branches.line(roots.map(x => [x * x, x]), "stable");
    branches.line(roots.map(x => [x * x, -x]), "stable");
    const x = pitchfork(a, start, time);
    branches.start([a, start]);
    branches.dot([a, x]);
    const path = times.map(t => [t, pitchfork(a, start, t)]);
    graph.line(path, "trajectory");
    graph.line(path.map(([t, v]) => [t, -v]), "other");
    graph.start([0, start]);
    graph.dot([time, x]);
    const state = "x = " + fmt(x) + ". ";
    if (a < 0) return state + (es ? "Las dos trayectorias tienden a cero." : "Both trajectories approach zero.");
    if (a === 0) return state + (es ? "El origen sigue atrayendo, aunque la derivada allí es cero." :
        "The origin still attracts even though the derivative there is zero.");
    if (start === 0) return state + (es ? "Ambas trayectorias permanecen en el equilibrio inestable." :
        "Both trajectories remain at the unstable equilibrium.");
    return state + (es ? "La trayectoria de trazo continuo tiende a " : "The solid trajectory tends to ") +
        fmt(Math.sign(start) * Math.sqrt(a)) + (es ? " y la otra, al valor opuesto." : " and the other to its opposite.");
}

function bind(panel) {
    const lesson = panel.dataset.activity, es = document.documentElement.lang === "es";
    const schema = controls(lesson), defaults = readSettings(lesson, new URLSearchParams());
    const initial = readSettings(lesson, new URLSearchParams(location.search));
    const pair = document.querySelector(".xl-language a[hreflang]");
    const run = panel.querySelector("[data-run]"), source = panel.querySelector("[data-source]");
    const status = panel.querySelector('[role="status"]');
    const inputs = [...panel.querySelectorAll("input")];
    const fmt = (x, places = 5) => {
        const text = x !== 0 && Math.abs(x) < 0.5 * 10 ** -places ? x.toExponential(2) : x.toFixed(places);
        return es ? text.replace(".", ",") : text;
    };
    function update(invalid = false) {
        const values = {};
        for (const input of inputs) {
            const value = input.valueAsNumber;
            values[input.name] = value;
            const label = fmt(value, 2);
            input.parentElement.querySelector("span").textContent = label;
            input.setAttribute("aria-valuetext", label);
        }
        for (const link of [pair, run]) {
            if (!link) continue;
            const url = new URL(link.href);
            if (link === run) url.searchParams.set("lesson", lesson);
            for (const [name, value] of Object.entries(values)) url.searchParams.set(name, value.toFixed(2));
            link.href = url.href;
        }
        source.href = "data:text/plain;charset=utf-8," + encodeURIComponent(modelSource(lesson, values));
        const message = invalid ? (es ? "Enlace no válido. Se muestran los valores iniciales. " :
            "Invalid link. Showing the defaults. ") : "";
        status.textContent = message + drawGraphs(panel, values, es, fmt);
    }
    // Let students share or bookmark their experiment. Only the bounded
    // controls belong in the link, never edits made in the simulation lab.
    function bookmark() {
        const url = new URL(location.href);
        url.search = "";
        for (const input of inputs) url.searchParams.set(input.name, input.valueAsNumber.toFixed(2));
        url.hash = "experiment";
        try { history.replaceState(history.state, "", url); } catch { /* History is optional. */ }
    }
    for (const input of inputs) {
        const { min, max, step } = schema[input.name];
        Object.assign(input, { min, max, step, value: (initial ?? defaults)[input.name] });
        input.addEventListener("input", () => update());
        input.addEventListener("change", bookmark);
    }
    panel.querySelector("[data-reset]").addEventListener("click", () => {
        for (const input of inputs) input.value = defaults[input.name];
        update();
        bookmark();
        inputs[0].focus();
    });
    update(!initial);
    panel.hidden = false;
}

const activity = typeof document !== "undefined" && document.querySelector("[data-activity]");
if (activity) bind(activity);

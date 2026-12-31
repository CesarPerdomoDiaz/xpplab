// The scene, plot and lab links use the same exact solutions and bounded
// parameters as the classroom. Animation changes only the observation time.
import { spring, pitchfork } from "./classroom.mjs";
import { controls, readSettings } from "../../lab/assets/classroom.mjs";

function draw(svg, tag, attrs, value) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (value !== undefined) node.textContent = value;
    svg.append(node);
    return node;
}

function guide(svg, x, top, bottom) {
    return draw(svg, "line", { x1: x, x2: x, y1: top, y2: bottom, class: "guide" });
}

function track(svg, points) {
    return draw(svg, "polyline", { points: points.join(" "), class: "motion-path" });
}

function scene(svg, a) {
    svg.replaceChildren();
    const u = x => 150 + 98 * x;
    guide(svg, u(0), 14, 143);
    for (const x of [-1, 0, 1]) {
        draw(svg, "path", { d: "M" + u(x) + " 138v6" });
        draw(svg, "text", { x: u(x), y: 162 }, x);
    }
    const bead = a !== undefined;
    let height = () => 82;
    let block, coil;
    if (bead) {
        // Gradient descent in a potential. Fit the full shape to the panel.
        const V = x => x ** 4 / 4 - a * x ** 2 / 2;
        const lower = V(Math.sqrt(Math.max(0, a))), upper = Math.max(V(1.25), 0);
        height = x => 122 - 95 * (V(x) - lower) / (upper - lower);
        track(svg, Array.from({ length: 251 }, (_, i) => {
            const x = (i - 125) / 100;
            return [u(x), height(x)];
        }));
    } else {
        draw(svg, "path", { d: "M12 43V103H286M4 62l8 -8M4 78l8 -8M4 94l8 -8" });
        coil = track(svg, []);
        block = draw(svg, "rect", { y: 62, width: 40, height: 40, rx: 5 });
    }
    const marker = draw(svg, "circle", { r: 8 });
    return x => {
        if (!bead) {
            const end = u(x) - 20;
            const points = [[12, 82], [16, 82]];
            for (let i = 0; i < 16; ++i) {
                points.push([16 + (end - 20) * (i + .5) / 16, i % 2 ? 92 : 72]);
            }
            points.push([end - 4, 82], [end, 82]);
            coil.setAttribute("points", points.join(" "));
            block.setAttribute("x", end);
        }
        marker.setAttribute("cx", u(x));
        marker.setAttribute("cy", height(x));
    };
}

function chart(svg, position) {
    svg.replaceChildren();
    const u = t => 32 + 20 * t, y = x => 76 - 60 * x;
    for (const t of [0, 3, 6, 9, 12]) {
        draw(svg, "path", { d: "M" + u(t) + " 16v120", class: "tick" });
        draw(svg, "text", { x: u(t), y: 161 }, t);
    }
    for (const x of [-1, 0, 1]) {
        draw(svg, "path", { d: "M32 " + y(x) + "h240", class: x ? "tick" : "" });
        draw(svg, "text", { x: 14, y: y(x) + 5 }, x);
    }
    track(svg, Array.from({ length: 385 }, (_, i) => [u(i / 32), y(position(i / 32))]));
    const cursor = guide(svg, u(0), 16, 136);
    const marker = draw(svg, "circle", { r: 6 });
    return (t, x) => {
        for (const key of ["x1", "x2"]) cursor.setAttribute(key, u(t));
        marker.setAttribute("cx", u(t));
        marker.setAttribute("cy", y(x));
    };
}

function explore(panel) {
    const es = panel.lang === "es";
    const field = name => panel.querySelector('[name="' + name + '"]');
    const play = panel.querySelector("[data-play]");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    const pair = document.querySelector(".xl-language a[hreflang]");
    const share = panel.querySelector('input[readonly]');
    const readout = panel.querySelector("#motion-values");
    const time = field("time");
    const [motion, graph] = panel.querySelectorAll("svg");
    const display = (x, places = 2) => {
        const s = x !== 0 && Math.abs(x) < .5 * 10 ** -places ? x.toExponential(2) : x.toFixed(places);
        return es ? s.replace(".", ",") : s;
    };
    let lesson, values, frame = null, position, move, mark;

    function links() {
        const params = new URLSearchParams({ lesson });
        for (const [key, value] of Object.entries(values)) params.set(key, value.toFixed(2));
        const set = (link, query) => {
            const url = new URL(link.href);
            url.search = query;
            link.href = url.href;
        };
        if (pair) {
            pair.hash = ["#experiment", "#questions", "#watch"].includes(location.hash) ? location.hash : "";
            set(pair, params);
        }
        const url = new URL(location.href);
        url.search = params;
        url.hash = "experiment";
        share.value = url.href;
        set(document.getElementById("motion-run"), params);
        params.delete("lesson");
        set(document.getElementById("motion-" + lesson), params);
        if (lesson === "damping") set(document.getElementById("motion-research"), params);
        const research = document.querySelector("[data-research-link]");
        if (research) set(research, lesson === "damping" ? params : "");
    }

    function bookmark() {
        try { history.replaceState(history.state, "", share.value); } catch { /* Optional. */ }
        links();
    }

    function refresh() {
        const { zeta, a, start } = values;
        position = lesson === "damping" ? t => spring(zeta, t)[0] : t => pitchfork(a, start, t);
        move = scene(motion, a);
        mark = chart(graph, position);
        for (const [key, value] of Object.entries(values)) {
            const input = field(key);
            input.value = value;
            input.previousElementSibling.textContent = display(value);
            input.setAttribute("aria-valuetext", display(value));
        }
    }

    function show(t, invalid = false) {
        const x = position(t);
        move(x);
        mark(t, x);
        const notice = invalid ? (es ? "Enlace no válido. Se muestran los valores iniciales. " :
            "Invalid link. Showing the defaults. ") : "";
        const speed = lesson === "damping" ? spring(values.zeta, t)[1] : x * (values.a - x ** 2);
        readout.textContent = notice + (es ? "Posición " : "Position ") + display(x, 4) +
            (es ? " · Velocidad " : " · Velocity ") + display(speed, 4);
        time.previousElementSibling.textContent = display(t);
        // Keep links and the slider on the classroom's quarter-unit grid.
        const selected = Math.round(t * 4) / 4;
        if (frame !== null && selected === values.time) return;
        values.time = selected;
        time.value = selected;
        time.setAttribute("aria-valuetext", display(selected));
        links();
        if (frame !== null) return;
        play.textContent = selected === 12 ? (es ? "Volver al inicio" : "Rewind") :
            reduce.matches ? (es ? "Avanzar un paso" : "Step forward") : (es ? "Reproducir" : "Play");
    }

    function stop() {
        if (frame !== null) cancelAnimationFrame(frame);
        frame = null;
        readout.setAttribute("aria-live", "polite");
        share.hidden = true;
    }

    function pause() {
        stop();
        show(values.time);
        bookmark();
    }

    function select(name, initial, invalid = false) {
        stop();
        lesson = name;
        values = initial ?? { ...readSettings(name, new URLSearchParams()), time: 0 };
        const schema = controls(name);
        for (const input of panel.querySelectorAll("input[type=range]")) {
            input.parentElement.hidden = !schema[input.name];
            if (schema[input.name]) {
                const { min, max, step } = schema[input.name];
                Object.assign(input, { min, max, step });
            }
        }
        for (const button of panel.querySelectorAll("[data-system]")) {
            const key = button.dataset.system;
            button.setAttribute("aria-pressed", String(key === name));
            panel.querySelector('[data-prompt="' + key + '"]').hidden = key !== name;
            document.getElementById("motion-" + key).hidden = key !== name;
        }
        document.getElementById("motion-research").hidden = name !== "damping";
        refresh();
        show(values.time, invalid);
    }

    panel.addEventListener("input", event => {
        const input = event.target;
        if (input.type !== "range") return;
        const value = input.valueAsNumber;
        stop();
        values[input.name] = value;
        if (input !== time) refresh();
        show(values.time);
    });
    panel.addEventListener("change", bookmark);
    for (const button of panel.querySelectorAll("[data-system], [data-reset]")) {
        button.onclick = () => {
            select(button.dataset.system || lesson);
            bookmark();
        };
    }
    panel.querySelector("[data-share]").onclick = () => {
        pause();
        share.hidden = false;
        share.focus();
        share.select();
    };
    play.onclick = () => {
        if (frame !== null) return pause();
        if (values.time === 12 || reduce.matches) {
            stop();
            if (values.time === 12) show(0);
            else show(values.time + .25);
            bookmark();
            return;
        }
        share.hidden = true;
        readout.setAttribute("aria-live", "off");
        play.textContent = es ? "Pausar" : "Pause";
        const start = performance.now(), offset = values.time;
        const tick = now => {
            const t = offset + Math.max(0, now - start) / 1000;
            if (t >= 12) {
                stop();
                show(12);
                bookmark();
            } else {
                show(t);
                frame = requestAnimationFrame(tick);
            }
        };
        frame = requestAnimationFrame(tick);
    };
    reduce.addEventListener("change", () => {
        if (frame !== null) pause();
        else show(values.time);
    });
    document.addEventListener("visibilitychange", () => {
        if (document.hidden && frame !== null) pause();
    });
    window.addEventListener("hashchange", links);
    const query = new URLSearchParams(location.search);
    if (!query.has("time")) query.set("time", "0");
    const requested = query.get("lesson") ?? "damping";
    const valid = controls(requested) && query.getAll("lesson").length < 2;
    const initial = valid && readSettings(requested, query);
    select(valid ? requested : "damping", initial || null, !initial);
    panel.hidden = false;
    document.querySelector("[data-motion-instructions]").hidden = false;
}

explore(document.querySelector(".xl-discovery"));

import { coordinates } from "./grid-study.mjs";

// Labels and keyboard selection expose the same data as the color scale.
export function gridView(panel, es) {
    const get = selector => panel.querySelector(selector);
    const buttons = [];
    const marks = { unrun: "—", failed: "×", unresolved: "?" };
    const labels = es ? { unrun: "Sin calcular", failed: "Fallo", unresolved: "Sin resolver" } :
        { unrun: "Unrun", failed: "Failed", unresolved: "Unresolved" };
    const colors = ["#733619", "#a84d24", "#f0ac75", "#f7e0cc", "#f1f3f5",
        "#cde8ed", "#7acbd0", "#166776", "#0a424c"];
    const fmt = number => String(Number(number.toPrecision(6)));
    const header = (row, scope, text) => {
        const th = document.createElement("th");
        th.scope = scope;
        th.textContent = text;
        row.append(th);
    };
    let state, harmonic;

    function build(next) {
        state = next;
        const { study } = state;
        harmonic = study.id === "harmonic";
        const [x, y] = study.axes;
        const axis = val => harmonic ? val : val * 32;
        get("[data-protocol]").textContent = harmonic ?
            (es ? "X en t = 8. En cada ensayo Y empieza en 0. RK4 con paso 1/64 y 513 muestras." :
                "X at t = 8. Each trial starts with Y = 0. RK4 with step 1/64 and 513 samples.") :
            (es ? "Máximo muestreado de U entre t = 64 y 128. Inicio en (0.27, 0.25). RK4 con paso 1/32 y 4097 muestras." :
                "Sampled maximum of U from t = 64 to 128. Start at (0.27, 0.25). RK4 with step 1/32 and 4,097 samples.");
        get("[data-axes]").textContent = harmonic ?
            (es ? "Columnas de frecuencia angular ω. Filas de posición inicial X(0)." :
                "Columns show angular frequency ω. Rows show starting position X(0).") :
            (es ? "Columnas de drive y filas de bias, en unidades de 1/32. Divide cada etiqueta entre 32." :
                "Columns show drive and rows show bias in steps of 1/32. Divide each axis label by 32.");
        const scale = get(".grid-scale");
        scale.firstElementChild.textContent = harmonic ? "−1" : "0.15";
        scale.lastElementChild.textContent = harmonic ? "1" : "0.60";
        get(".grid-scale i").style.background = "linear-gradient(to right, " + colors.join(",") + ")";
        const head = get("thead"), body = get("tbody");
        head.replaceChildren();
        body.replaceChildren();
        buttons.length = 0;
        const row = head.insertRow();
        header(row, "col", harmonic ? "X(0) ↓" : "bias ↓");
        for (const n of x.values) header(row, "col", axis(n));
        // Larger second coordinates appear above smaller ones, matching
        // the native plot. CSV and computation stay in row-major order.
        for (let j = y.values.length - 1; j >= 0; --j) {
            const row = body.insertRow();
            header(row, "row", axis(y.values[j]));
            for (let i = 0; i < x.values.length; ++i) {
                const index = j * x.values.length + i;
                const button = document.createElement("button");
                button.dataset.cell = index;
                button.onclick = () => select(index);
                button.onkeydown = event => {
                    const move = { ArrowRight: i < x.values.length - 1 ? 1 : 0, ArrowLeft: i ? -1 : 0,
                        ArrowUp: x.values.length, ArrowDown: -x.values.length,
                        Home: -i, End: x.values.length - i - 1 };
                    if (!Object.hasOwn(move, event.key)) return;
                    event.preventDefault();
                    const next = index + move[event.key];
                    if (buttons[next]) {
                        select(next);
                        buttons[next].focus();
                    }
                };
                row.insertCell().append(button);
                buttons[index] = button;
                paint(index);
            }
        }
        select(state.selected);
    }

    function location(index) {
        const { x, y } = coordinates(state.study, index);
        return harmonic ? "ω = " + x + ", X(0) = " + y : "drive = " + x + ", bias = " + y;
    }

    function paint(index) {
        const button = buttons[index];
        const { status, value } = state.cells[index];
        button.dataset.status = status;
        button.textContent = marks[status] ?? value.toFixed(2);
        button.setAttribute("aria-label", location(index) + " · " + (labels[status] ?? value));
        if (status === "measured") {
            const ratio = harmonic ? (value + 1) / 2 : (value - .15) / .45;
            const bin = Math.round(Math.max(0, Math.min(1, ratio)) * (colors.length - 1));
            button.style.backgroundColor = colors[bin];
            button.style.color = bin < 2 || bin > 6 ? "white" : "#101c25";
        }
    }

    function select(index) {
        state.selected = index;
        buttons.forEach((button, i) => {
            button.tabIndex = i === index ? 0 : -1;
            button.setAttribute("aria-pressed", String(i === index));
        });
        const cell = state.cells[index], trace = state.traces[index];
        const panel = get("[data-trajectory]");
        panel.hidden = !trace;
        let text = location(index) + " · ";
        if (trace) {
            const { variable, total, transient } = state.study;
            text += (harmonic ? "X(8)" : (es ? "Máximo de U" : "Maximum U")) + " = " + cell.value +
                (harmonic ? "" : (es ? " · Primera muestra con ese valor en t = " : " · First such sample at t = ") + cell.time);
            if (harmonic) {
                const { x, y } = coordinates(state.study, index);
                text += (es ? " · Error absoluto frente a X(0) cos(8ω) " : " · Absolute error against X(0) cos(8ω) ") +
                    fmt(Math.abs(cell.value - y * Math.cos(8 * x)));
            }
            get("figcaption").textContent = variable + (es ? " en función del tiempo" : " against time") +
                (es ? " · El círculo marca la medición." : " · Circle marks the observation.") +
                (transient ? (es ? " Se excluye la zona sombreada." : " Shading marks the excluded interval.") : "");
            const x = t => 47 + 303 * t / total;
            const low = Math.min(...trace), high = Math.max(...trace);
            const pad = Math.max((high - low) * .06, .005);
            const y = value => 101 - 93 * (value - low + pad) / (high - low + 2 * pad);
            get("svg rect").setAttribute("width", x(transient) - 47);
            get("svg polyline").setAttribute("points", Array.from(trace, (v, i) =>
                x(i * state.study.dt).toFixed(3) + "," + y(v).toFixed(3)).join(" "));
            get("svg circle").setAttribute("cx", x(cell.time));
            get("svg circle").setAttribute("cy", y(cell.value));
            const ticks = [high + pad, low - pad, 0, total/2, total];
            panel.querySelectorAll("text").forEach((el, i) => { el.textContent = Number(ticks[i].toPrecision(3)); });
        } else text += labels[cell.status];
        get("[data-selected]").textContent = text;
    }

    return { build, select, paint(index) { paint(index); if (state.selected === index) select(index); } };
}

// An exact solution of the harvested logistic equation, independent of XPPAUT.
// The two controls specify hundredths. Check equality before rounding the
// roots so that e.g. x = 0.30 at h = 0.21 stays at its unstable equilibrium.
export function forecast(stock, quota) {
    if (!Number.isInteger(stock) || stock < 1 || stock > 100 ||
        !Number.isInteger(quota) || quota < 0 || quota > 30) throw RangeError("Outside the lesson grid");
    const x = stock / 100, y = x - 0.5;
    const rate = (stock * (100 - stock) - 100 * quota) / 10000;
    const d = (25 - quota) / 100, r = Math.sqrt(Math.abs(d));
    const roots = d < 0 ? [] : d === 0 ? [0.5] : [0.5 - r, 0.5 + r];

    // y' = d - y². End the physical trajectory at its first zero in x.
    // In particular, never evaluate beyond a pole of the formal solution.
    let stop = Infinity;
    if (d < 0) stop = (Math.atan(y / r) + Math.atan(0.5 / r)) / r;
    else if (rate < 0 && y < 0) {
        const u = 2 * stock / (2 * quota - stock);
        stop = d === 0 ? u : Math.atanh(r * u) / r;
    }
    function at(t) {
        if (t > stop) return null;
        if (t === stop) return 0;
        if (!rate || !t) return x;
        if (d < 0) {
            const c = Math.cos(r * t), s = Math.sin(r * t);
            return 0.5 + (y * c - r * s) / (c + y * s / r);
        }
        const u = d === 0 ? t : Math.tanh(r * t) / r;
        return 0.5 + (y + d * u) / (1 + y * u);
    }
    return { rate, roots, stop, at };
}

function chart(svg, axis, ticks, values, format) {
    const x = v => 38 + 244 * v, y = v => 166 - 136 * v;
    svg.replaceChildren();
    function draw(tag, attrs, text) {
        const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [k, v] of Object.entries(attrs)) item.setAttribute(k, v);
        if (text) item.textContent = text;
        svg.append(item);
    }
    function path(points, style) {
        draw("polyline", { class: style, points: points.map(([u, v]) => x(u) + "," + y(v)).join(" ") });
    }
    const label = (u, v, text) => draw("text", { x: u, y: v, "text-anchor": "middle" }, text);
    label(25, 16, "x");
    for (const v of [0, 0.5, 1]) {
        path([[0, v], [1, v]], "grid");
        label(16, y(v) + 5, format(v));
    }
    for (const u of ticks) label(x(u / ticks.at(-1)), 186, format(u));
    path([[0, 1], [0, 0], [1, 0]], "axis");
    label(160, 207, axis);
    const { stock, quota, roots, stop, at } = values;
    if (svg.hasAttribute("data-branch")) {
        // Parameterize the exact fold by population, h = x(1−x).
        for (const side of [-1, 1]) {
            const arm = Array.from({ length: 51 }, (_, i) => {
                const v = 0.5 + side * i / 100;
                return [v * (1 - v) / 0.30, v];
            });
            path(arm, side > 0 ? "upper" : "lower");
        }
        const u = quota / 30;
        path([[u, 0], [u, 1]], "slice");
        for (const root of roots) draw("circle", { cx: x(u), cy: y(root), r: 5, class: "root" });
    } else {
        const end = Math.min(stop, 30);
        const points = Array.from({ length: 301 }, (_, i) => {
            const t = i === 300 ? end : end * i / 300;
            return [t / 30, at(t)];
        });
        path(points, "trace");
        draw("circle", { cx: x(end / 30), cy: y(at(end)), r: 4, class: "end" });
    }
    const start = svg.hasAttribute("data-branch") ? quota / 30 : 0;
    draw("rect", { x: x(start) - 4, y: y(stock / 100) - 4, width: 8, height: 8, class: "start" });
}

function bind(panel) {
    const es = panel.lang === "es";
    const get = selector => panel.querySelector(selector);
    const x = get("[name=stock]"), h = get("[name=quota]");
    const status = get("[role=status]");
    const answer = get("[data-answer]");
    const format = (v, n) => {
        const text = n === undefined ? String(v) : v.toFixed(n);
        return es ? text.replace(".", ",") : text;
    };
    const pair = document.querySelector(".xl-language a[hreflang]");
    const query = new URLSearchParams(location.search);
    // Only the two public slider positions travel between translations.
    function restore(input) {
        const raw = query.get(input.name);
        if (/^(?:0\.\d{2}|1\.00)$/.test(raw) && Number(raw) >= Number(input.min) &&
            Number(raw) <= Number(input.max)) input.value = raw;
    }
    restore(x);
    restore(h);

    function render(guess) {
        const stock = Math.round(Number(x.value) * 100), quota = Math.round(Number(h.value) * 100);
        for (const input of [x, h]) {
            const value = format(Number(input.value), 2);
            get("[data-" + input.name + "]").textContent = value;
            input.setAttribute("aria-valuetext", value);
        }
        if (pair) {
            const target = new URL(pair.href);
            target.searchParams.set("stock", Number(x.value).toFixed(2));
            target.searchParams.set("quota", Number(h.value).toFixed(2));
            target.hash = "experiment";
            pair.href = target.href;
        }
        if (guess !== undefined) answer.hidden = false;
        if (answer.hidden) return;
        const values = { stock, quota, ...forecast(stock, quota) };
        const { rate, roots, stop, at } = values;
        const verdict = guess === undefined ? "" : Math.sign(rate) === guess
            ? (es ? "¡Acertaste! " : "Correct! ") : (es ? "Revisa el signo. " : "Check the sign. ");
        const motion = es ? (rate > 0 ? "crece" : rate < 0 ? "disminuye" : "se mantiene constante")
            : (rate > 0 ? "grows" : rate < 0 ? "shrinks" : "stays constant");
        const growth = format(stock * (100 - stock) / 10000, 4);
        const equation = growth + " − " + format(quota / 100, 2) + " = " + format(rate, 4) + ". ";
        const first = es ? "La población " + motion + ". " : "The population " + motion + ". ";
        let equilibrium;
        if (roots.length === 2) {
            equilibrium = es
                ? "Umbral inestable en " + format(roots[0], 4) + ". Equilibrio estable en " + format(roots[1], 4) + "."
                : "Unstable threshold at " + format(roots[0], 4) + ". Stable equilibrium at " + format(roots[1], 4) + ".";
        } else if (roots.length === 1) {
            equilibrium = es ? "Pliegue en 0,5. Solo atrae desde arriba." : "Fold at 0.5. It attracts only from above.";
        } else {
            equilibrium = es ? "No hay equilibrio." : "No equilibrium remains.";
        }
        const end = [
            stop > 30 && "x(30) ≈ " + format(at(30), 4) + ".",
            Number.isFinite(stop) && (es ? "Llega a cero en t ≈ " : "Reaches zero at t ≈ ") + format(stop, 2) + ".",
        ].filter(Boolean).join(" ");
        status.textContent = verdict + first + equation + equilibrium + " " + end;
        chart(get("[data-branch]"), es ? "Cuota h" : "Quota h", [0, 0.1, 0.2, 0.25, 0.3], values, format);
        chart(get("[data-series]"), es ? "Tiempo t" : "Time t", [0, 10, 20, 30], values, format);
    }

    for (const input of [x, h]) input.addEventListener("input", () => render());
    for (const button of panel.querySelectorAll("[data-guess]")) {
        button.addEventListener("click", () => render(Number(button.dataset.guess)));
    }
    get("[data-reset]").addEventListener("click", () => {
        for (const input of [x, h]) input.value = input.defaultValue;
        answer.hidden = true;
        status.textContent = "";
        render();
        x.focus();
    });
    render();
    panel.hidden = false;
}

if (typeof document !== "undefined") {
    const panel = document.querySelector("[data-harvest]");
    if (panel) bind(panel);
}

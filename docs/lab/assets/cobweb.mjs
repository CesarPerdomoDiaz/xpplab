const ns = "http://www.w3.org/2000/svg";

function append(parent, tag, attributes, text) {
    const node = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    parent.append(node);
    return node;
}

export function cobweb(figure, trajectory, curve, es = false) {
    const startInput = figure.querySelector("[data-web-start]"), countInput = figure.querySelector("[data-web-count]");
    const start = Math.min(trajectory.length - 2, Math.max(0, Math.trunc(startInput.valueAsNumber) || 0));
    const steps = Math.min(trajectory.length - 1 - start, 64, Math.max(1, Math.trunc(countInput.valueAsNumber) || 1));
    startInput.max = trajectory.length - 2;
    countInput.max = Math.min(64, trajectory.length - 1 - start);
    startInput.value = start;
    countInput.value = steps;
    const samples = trajectory.subarray(start, start + steps + 1);
    let low = Math.min(...samples), high = Math.max(...samples);
    if (curve) { low = Math.min(low, 0); high = Math.max(high, 1); }
    const pad = (high - low || Math.max(1, Math.abs(low))) * 0.05;
    low -= pad;
    high += pad;
    const svg = figure.querySelector("svg");
    svg.replaceChildren();
    const fraction = value => (value - low) / (high - low);
    const vertex = ([x, y]) => fraction(x) + "," + fraction(y);
    const left = 44, bottom = 277;
    svg.dataset.low = low;
    svg.dataset.high = high;
    for (let i = 0; i <= 4; ++i) {
        const label = Number((low + i * (high - low) / 4).toPrecision(3));
        append(svg, "text", { x: left + i * 258 / 4, y: bottom + 16, "text-anchor": "middle" }, label);
        append(svg, "text", { x: left - 4, y: bottom - i * 258 / 4 + 3, "text-anchor": "end" }, label);
    }
    append(svg, "path", { class: "web-axis", d: "M44 19V277H302" });
    // SVG uses single-precision coordinates. Normalize in double precision
    // before plotting small windows, including around a nonzero fixed point.
    const plot = append(svg, "g", { transform: "translate(44 277) scale(258 -258)" });
    append(plot, "line", { class: "web-diagonal", x1: 0, x2: 1, y1: 0, y2: 1 });
    if (curve) append(plot, "polyline", { class: "web-map", points: curve.map(vertex).join(" ") });
    const points = [[samples[0], samples[0]]];
    for (let i = 0; i < steps; ++i)
        points.push([samples[i], samples[i + 1]], [samples[i + 1], samples[i + 1]]);
    append(plot, "polyline", { class: "web-steps", points: points.map(vertex).join(" ") });
    for (let i = 0; i < steps; ++i)
        append(plot, "circle", { class: "web-return", cx: fraction(samples[i]), cy: fraction(samples[i + 1]), r: 2 / 258 });
    const format = x => Number(x.toPrecision(7));
    figure.querySelector("[data-web-readout]").textContent = es ?
        "Iteraciones " + start + "-" + (start + steps) + ". Primer retorno: " + format(samples[0]) + " → " + format(samples[1]) +
        ". Último retorno: " + format(samples[steps - 1]) + " → " + format(samples[steps]) +
        ". Los puntos indican los retornos medidos." + (curve ? " La curva continua muestra el mapa en [0, 1]." : "") :
        "Iterations " + start + "–" + (start + steps) + ". First return: " + format(samples[0]) + " → " + format(samples[1]) +
        ". Final return: " + format(samples[steps - 1]) + " → " + format(samples[steps]) +
        ". Dots show measured returns." + (curve ? " The solid curve shows the loaded map on [0, 1]." : "");
}

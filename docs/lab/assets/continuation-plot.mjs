const ns = "http://www.w3.org/2000/svg";
export const fmt = number => Number.isFinite(number) ? Number(number.toPrecision(6)).toString() : "unmeasured";

function append(svg, name, attrs, text) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    svg.append(node);
}

export function stability(p) {
    // Equilibrium spectra already use exp(lambda), except the independent
    // Newton eigenvalues at the starting state. Missing restart measurements
    // cannot be reconstructed from the signed AUTO point number.
    if (p.newtonReal && !p.newtonReal.every(Number.isFinite)) return "unknown";
    let moduli = p.newtonReal ? p.newtonReal.map(re => Math.exp(re)) :
        p.real.map((re, i) => Math.hypot(re, p.imag[i]));
    if (!moduli.length || !moduli.every(Number.isFinite)) return "unknown";
    if (!p.periodic && !p.newtonReal && moduli.every(m => m === 0)) return "unknown";
    if (p.periodic) {
        const distances = p.real.map((re, i) => Math.hypot(re - 1, p.imag[i]));
        const phase = distances.indexOf(Math.min(...distances));
        if (distances[phase] >= 1e-4) return "unknown";
        moduli = moduli.filter((_, i) => i !== phase);
    }
    if (["HB", "LP", "PD", "TR", "BP"].includes(p.type)) return "marginal";
    if (moduli.some(m => m > 1 + 1e-5)) return "unstable";
    if (moduli.some(m => Math.abs(m - 1) <= 1e-5)) return "marginal";
    return "stable";
}

function axes(svg, xs, ys) {
    svg.replaceChildren();
    const width = Math.min(640, Math.max(300, svg.getBoundingClientRect().width || 640));
    const left = width < 450 ? 52 : 75, right = width - 25;
    svg.setAttribute("viewBox", "0 0 " + width + " 320");
    const extent = values => {
        const min = Math.min(...values), max = Math.max(...values);
        const pad = (max - min || Math.max(0.1, Math.abs(min))) * 0.08;
        return [min - pad, max + pad];
    };
    const [xmin, xmax] = extent(xs), [ymin, ymax] = extent(ys);
    const x = n => left + (n - xmin) * (right - left) / (xmax - xmin);
    const y = n => 272 - (n - ymin) * 246 / (ymax - ymin);
    append(svg, "path", { d: "M" + left + " 26V272H" + right, class: "axis" });
    const tick = (value, range) => Math.abs(value) < range * 1e-8 ? 0 : Number(value.toPrecision(3));
    for (let i = 0; i <= 4; ++i) {
        const fraction = i / 4;
        const xv = xmin + (xmax - xmin) * fraction, yv = ymin + (ymax - ymin) * fraction;
        append(svg, "text", { x: x(xv), y: 297, "text-anchor": "middle" }, tick(xv, xmax - xmin));
        append(svg, "text", { x: left - 7, y: y(yv) + 4, "text-anchor": "end" }, tick(yv, ymax - ymin));
    }
    return { x, y };
}

export function diagram(svg, points, index, variable, period = false) {
    const value = (p, field) => period ? p.period : p[field][variable];
    const { x, y } = axes(svg, points.map(p => p.parameter), points.flatMap(p => [value(p, "low"), value(p, "high")]));
    for (const field of period ? ["high"] : ["high", "low"]) {
        let path = "", lastStyle = "", previous;
        function flush() { if (path) append(svg, "path", { d: path, class: "branch " + lastStyle }); path = ""; }
        for (const p of points) {
            if (previous && previous.branch === p.branch && (field === "high" || p.periodic)) {
                const style = stability(p);
                if (style !== lastStyle || !path) {
                    flush();
                    lastStyle = style;
                    path = "M" + x(previous.parameter) + " " + y(value(previous, field));
                }
                path += "L" + x(p.parameter) + " " + y(value(p, field));
            } else flush();
            previous = p;
        }
        flush();
    }
    for (const p of points.filter(p => p.label)) {
        const cx = x(p.parameter), cy = y(value(p, "high"));
        append(svg, "circle", { cx, cy, r: 3, class: "marker" });
        append(svg, "text", { x: cx + 4, y: cy - 5 }, p.label);
    }
    const p = points[index];
    append(svg, "circle", { cx: x(p.parameter), cy: y(value(p, "high")), r: 7, class: "selection" });
}

export function orbit(svg, cols, variable) {
    const times = cols[0], values = cols[variable + 1];
    const { x, y } = axes(svg, times, values);
    const d = times.map((t, i) => (i ? "L" : "M") + x(t) + " " + y(values[i])).join("");
    append(svg, "path", { d, class: "branch" });
}

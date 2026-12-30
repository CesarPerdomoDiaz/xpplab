import { cycleIssues } from "./continuation-floquet.mjs";

const ns = "http://www.w3.org/2000/svg";
export const fmt = number => Number.isFinite(number) ? Number(number.toPrecision(6)).toString() : "unmeasured";

function append(svg, name, attrs, text) {
    const node = document.createElementNS(ns, name);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    svg.append(node);
}

export function stability(p) {
    if (p.periodic) return p.guess || cycleIssues(p).length ? "unknown" : p.nativeStability;
    // Equilibrium spectra already use exp(lambda), except the independent
    // Newton eigenvalues at the starting state. Missing restart measurements
    // cannot be reconstructed from the signed AUTO point number.
    if (p.type === "MX" || (!p.newtonReal && p.nativeStability === "unknown")) return "unknown";
    if (p.newtonReal && !p.newtonReal.every(Number.isFinite)) return "unknown";
    const moduli = p.newtonReal ? p.newtonReal.map(re => Math.exp(re)) :
        p.real.map((re, i) => Math.hypot(re, p.imag[i]));
    if (!moduli.length || !moduli.every(Number.isFinite)) return "unknown";
    if (!p.newtonReal && moduli.every(m => m === 0)) return "unknown";
    if (["HB", "LP", "PD", "TR", "BP"].includes(p.type)) return "marginal";
    const state = moduli.some(m => m > 1 + 1e-5) ? "unstable" :
        moduli.some(m => Math.abs(m - 1) <= 1e-5) ? "marginal" : "stable";
    // A conflicting native flag and spectrum need independent investigation.
    if (!p.newtonReal && p.nativeStability && state !== "marginal" && p.nativeStability !== state) return "unknown";
    return state;
}

function axes(svg, xs, ys, trial = false) {
    svg.replaceChildren();
    const width = Math.min(640, Math.max(300, svg.getBoundingClientRect().width || 640));
    const left = width < 450 ? 71 : 80, right = width - 35;
    svg.setAttribute("viewBox", "0 0 " + width + " 320");
    const extent = values => {
        const min = Math.min(...values), max = Math.max(...values);
        const scale = Math.max(Math.abs(min), Math.abs(max));
        // Numerical roundoff in a constant period must not look like a
        // physical jump. Keep adjacent three-digit ticks distinct even
        // when the samples differ by much less than a display unit.
        const pad = Math.max((max - min) * 0.08, scale * 0.025) || 0.008;
        return [min - pad, max + pad];
    };
    // The trial starts at t = 0 and ends at the measured return time.
    // Symmetric X ticks make the zero crossing easy to identify.
    const [xmin, xmax] = trial ? [xs[0], xs.at(-1)] : extent(xs);
    const amplitude = trial ? Math.max(...ys.map(Math.abs)) : 0;
    const [ymin, ymax] = trial ? extent([-amplitude, amplitude]) : extent(ys);
    const x = n => left + (n - xmin) * (right - left) / (xmax - xmin);
    const y = n => 272 - (n - ymin) * 246 / (ymax - ymin);
    append(svg, "path", { d: "M" + left + " 26V272H" + right, class: "axis" });
    const tick = (value, range) => {
        if (Math.abs(value) < range * 1e-8) return "0";
        const rounded = Number(value.toPrecision(3));
        return String(rounded).length <= 7 ? String(rounded) : rounded.toExponential().replace("e+", "e");
    };
    const intervals = width < 450 ? 2 : 4;
    for (let i = 0; i <= intervals; ++i) {
        const fraction = i / intervals;
        const xv = xmin + (xmax - xmin) * fraction, yv = ymin + (ymax - ymin) * fraction;
        append(svg, "text", { x: x(xv), y: 297, "text-anchor": "middle" }, tick(xv, xmax - xmin));
        append(svg, "text", { x: left - 7, y: y(yv) + 4, "text-anchor": "end" }, tick(yv, ymax - ymin));
    }
    return { x, y };
}

export function diagram(svg, points, index, variable, period, select) {
    const value = (p, field) => period ? p.period : p[field][variable];
    const { x, y } = axes(svg, points.map(p => p.parameter), points.flatMap(p => [value(p, "low"), value(p, "high")]));
    for (const field of period ? ["high"] : ["high", "low"]) {
        let path = "", lastStyle = "", previous;
        function flush() { if (path) append(svg, "path", { d: path, class: "branch " + lastStyle }); path = ""; }
        for (const p of points) {
            if (previous && previous.branch === p.branch && previous.type !== "MX" && p.type !== "MX" &&
                (field === "high" || p.periodic)) {
                const style = previous.guess ? "unknown" : stability(p);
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
    const fields = p => p.periodic && !period ? ["high", "low"] : ["high"];
    for (const field of fields(p))
        append(svg, "circle", { cx: x(p.parameter), cy: y(value(p, field)), r: 7, class: "selection" });

    // A touch or click selects an actual visible sample, never an interpolation
    // between different runs or two nearby arms of a fold. The native sample
    // selector and adjacent buttons provide the same choice by keyboard.
    svg.onclick = event => {
        const transform = svg.getScreenCTM();
        if (!transform) return;
        let nearest, distance = 24;
        for (const point of points) {
            for (const field of fields(point)) {
                const pixel = new DOMPoint(x(point.parameter), y(value(point, field))).matrixTransform(transform);
                const d = Math.hypot(pixel.x - event.clientX, pixel.y - event.clientY);
                if (d < distance) { nearest = point; distance = d; }
            }
        }
        if (nearest) select(nearest);
    };
}

export function orbit(svg, cols, variable, trial = false) {
    const times = cols[0], values = cols[variable + 1];
    const { x, y } = axes(svg, times, values, trial);
    const d = times.map((t, i) => (i ? "L" : "M") + x(t) + " " + y(values[i])).join("");
    append(svg, "path", { d, class: "branch" });
}

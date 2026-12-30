import { problem } from "./diagnostics.mjs";

// XPPE_AUTO_HB_WINDOW and XPPE_AUTO_HB_CHECK are read-only views of real
// equilibrium rows. Keep this annotation separate from AUTO's labels.
const WINDOW = 13, CHECK = 14;
const fields = ["value", "frequency", "rate", "band", "slope", "coarse_slope", "spacing", "scale",
    "residual", "rcond", "companion_gap", "unstable_others", "evaluations", "local_slope", "scales"];
const invalid = () => problem("crossing", "Incomplete oscillatory crossing evidence. Reload the laboratory.",
    "Faltan datos del cruce oscilatorio. Vuelve a cargar el laboratorio.");

export function firstCrossing(engine, points, variables, parameter, buffer, read, call) {
    const n = variables.length;
    const validGap = value => n === 2 ? Number.isNaN(value) : Number.isFinite(value) && value >= 0;
    for (let i = 0; i < points.length; ++i) {
        if (points[i].periodic) continue;
        const size = engine._xppe_auto_point_data(i, WINDOW, buffer, 12);
        if (!size) continue;
        if (size !== 12) throw invalid();
        const [first, last, a, b, r0, r1, p0, p1, pairs, label, native, companion] = read(buffer, size);
        if (last !== i || !Number.isInteger(first) || first < 0 || first >= last || points[first].periodic ||
            points[first].parameter !== a || points[last].parameter !== b || ![r0, r1, p0, p1].every(Number.isFinite) ||
            !(r0 * r1 < 0 && p0 > 0 && p0 < Math.PI && p1 > 0 && p1 < Math.PI) ||
            !Number.isInteger(pairs) || pairs < 1 || !validGap(companion)) throw invalid();
        const hb = points.slice(first, last + 1).find(p => p.type === "HB" && p.label === label);
        if (label === 0 ? !Number.isNaN(native) : !hb || hb.parameter !== native) throw invalid();
        const bracket = { parameter, first, last, values: [a, b], rates: [r0, r1], phases: [p0, p1], pairs,
            label: label || null, native_value: label ? native : null, companion_gap: n === 2 ? null : companion };

        const count = engine._xppe_auto_point_data(last, CHECK, buffer, fields.length + n);
        if (count < 0) {
            // The interval remains useful even when a neutral companion or
            // another failed isolation test rules out a local estimate.
            const reason = call("xppe_error", "string", [], []);
            if (!reason) throw invalid();
            return { bracket, estimate: null, reason };
        }
        if (count !== fields.length + n) throw invalid();
        const values = read(buffer, count);
        if (!values.every((x, j) => fields[j] === "companion_gap" ? validGap(x) : Number.isFinite(x))) throw invalid();
        const estimate = Object.fromEntries(fields.map((key, j) => [key, Number.isNaN(values[j]) ? null : values[j]]));
        estimate.state = Object.fromEntries(variables.map((key, j) => [key, values[fields.length + j]]));
        if (!(estimate.frequency > 0 && Math.abs(estimate.rate) < estimate.band && estimate.residual >= 0 &&
            estimate.rcond > 0 && estimate.spacing > 0 && estimate.spacing <= 4 * estimate.scale &&
            estimate.scales >= 2 && estimate.value > Math.min(a, b) && estimate.value < Math.max(a, b))) throw invalid();
        return { bracket, estimate, reason: null };
    }
    return null;
}

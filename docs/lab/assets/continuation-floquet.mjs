// XPPE_AUTO_FLOQUET in xppe.h. Slot zero is FLOWKM's phase estimate.
// Keep the original order of the stored multipliers, including at a fold.
export const FLOQUET = 10, VARIATIONAL = 11;
export const variationFields = ["difference", "repeat", "closure", "determinant", "clearance",
    "band", "radius", "outside", "phase", "evaluations"];
export const fields = ["flags", "phase_error", "band", "nearest", "gap", "radius", "outside"];
const issues = ["unsupported_cycle", "missing_spectrum", "phase_error", "near_unit_circle",
    "sign_disagreement", "critical_point", "no_excursion", "unchecked_variation", "disputed_variation"];

export function readFloquet(values, independent = []) {
    // NaN denotes a missing measurement, unlike a measured gap of zero.
    const named = (keys, data) => Object.fromEntries(keys.map((key, i) =>
        [key, Number.isFinite(data[i]) ? data[i] : null]));
    const f = named(fields, values);
    if (independent.length) f.variation = named(variationFields, independent);
    return f;
}

export function cycleIssues(point) {
    const f = point.floquet;
    if (!f || !Number.isSafeInteger(f.flags)) return ["missing_evidence"];
    if (f.flags !== 0) {
        const reasons = issues.filter((_, i) => f.flags & (1 << i));
        if (f.flags < 0 || f.flags >= 2 ** issues.length) reasons.push("unknown_flag");
        return reasons;
    }
    const n = point.real.length;
    if (point.type === "MX" || n < 2 || n !== point.imag.length ||
        !point.real.every(Number.isFinite) || !point.imag.every(Number.isFinite) ||
        !fields.every(k => Number.isFinite(f[k])) || !Number.isInteger(f.nearest) ||
        f.nearest < 1 || f.nearest >= n || !Number.isInteger(f.outside) ||
        f.outside < 0 || f.outside >= n || f.radius < 0 || f.band <= 0 ||
        f.phase_error < 0 || f.gap < 0 ||
        !["stable", "unstable"].includes(point.nativeStability)) return ["missing_evidence"];
    if (["LP", "BP", "PD", "TR"].includes(point.type)) return ["critical_point"];
    // Keep the lab's existing safeguards even where the engine's resolution
    // screen permits a sign. Apply them to the *measured* transverse modes.
    if (f.phase_error >= 1e-4) return ["browser_phase_error"];
    if (f.gap <= f.band || (f.gap <= 1e-5 && f.radius <= 1 + 1e-5)) return ["browser_near_unit_circle"];
    if (n > 2) {
        const v = f.variation;
        if (!v || !variationFields.every(k => Number.isFinite(v[k]) && v[k] >= 0) ||
            !Number.isSafeInteger(v.evaluations) || !v.evaluations || v.band <= 0)
            return ["unchecked_variation"];
        if (v.outside !== f.outside || v.clearance <= v.band || v.phase >= 1e-4)
            return ["disputed_variation"];
    }
    const expected = f.outside === 0;
    if ((point.nativeStability === "stable") !== expected || point.stable !== Number(expected))
        return ["sign_disagreement"];
    return [];
}

export const variationColumns = variationFields.map(key => "variation_" + key);
export function variationRow(point) {
    return variationFields.map(k => point.floquet?.variation?.[k] ?? "");
}

export const floquetColumns = [...fields.map(key => "floquet_" + key), "floquet_issues"];
export function floquetRow(point) {
    if (!point.periodic) return floquetColumns.map(() => "");
    return [...fields.map(k => point.floquet?.[k] ?? ""), cycleIssues(point).join("|")];
}

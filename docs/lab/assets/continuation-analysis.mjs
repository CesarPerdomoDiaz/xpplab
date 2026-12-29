import { isImported } from "./continuation-scalar.mjs";
import { validateRequest } from "./continuation-models.mjs";
import { problem } from "./diagnostics.mjs";

function invalid() {
    return problem("analysis", "Unsupported continuation analysis format. Open a saved analysis JSON file.",
        "Formato de análisis no admitido. Abre el archivo JSON de un análisis guardado.");
}

// Coordinates identify a physical solution even on a folded branch. Preserve
// missing spectra explicitly, since JSON cannot represent an IEEE NaN.
function checkpoint(p) {
    const finite = value => Number.isFinite(value) ? value : null;
    return { branch: p.branch, point: p.point, label: p.label, type: p.type, parameter: p.parameter,
        period: p.period, low: p.low, high: p.high, real: p.real.map(finite), imag: p.imag.map(finite),
        termination: p.termination || null,
        ...(p.start ? { start: p.start, guess: p.guess } : {}),
        ...(p.periodic ? { stable: p.stable, nativeStability: p.nativeStability, floquet: p.floquet } : {}) };
}

export function analysis(result, view) {
    const { source: _, ...request } = result.settings;
    const steps = result.trial ? [{ action: "integrate", options: result.trial.options },
        { action: "periodic", parameter: request.parameter }] : [{ action: "steady", parameter: request.parameter }];
    for (const [label, action] of [[request.hopf, "periodic"], [request.doubling, "doubling"]]) {
        if (!label) continue;
        const p = result.points.find(point => point.label === label);
        steps.push({ action, label, type: p.type, parameterValue: p.parameter, period: p.period });
    }
    const saved = { schema: "xpplab.continuation", version: 1, engineSha256: result.engineSha256, source: result.source,
        request, initial: result.initial, parameters: result.parameters, numerics: result.numerics,
        terminations: result.terminations, steps, ...(result.trial ? { trial: result.trial } : {}) };
    if (!view) return saved; // Recompute the original fields of a version 1 file.
    const { variable, branch, orbitVariable, index } = view;
    const p = result.points[index], variables = result.model.variables;
    if (!Number.isInteger(index) || !p || (branch !== null && branch !== p.branch) ||
        (variable === "period" ? !p.periodic : !variables.includes(variable)) ||
        !variables.includes(orbitVariable)) throw invalid();
    return { ...saved, version: 2, equilibrium: result.equilibrium, view: { variable, branch, orbitVariable, index },
        ...(result.model.crossing ? { crossing: result.crossing } : {}),
        selected: checkpoint(p), endpoints: result.points.filter(q => q.termination).map(checkpoint) };
}

export function readAnalysis(text) {
    if (text.length > 65536) throw problem("size", "Analysis files must fit within 64 KiB.",
        "El análisis debe ocupar como máximo 64 KiB.");
    let saved;
    try { saved = JSON.parse(text); } catch { throw invalid(); }
    if (saved?.schema !== "xpplab.continuation" || ![1, 2].includes(saved.version) || typeof saved.source !== "string" ||
        typeof saved.engineSha256 !== "string" || !/^[0-9a-f]{64}$/.test(saved.engineSha256) || !Array.isArray(saved.steps) ||
        !saved.request || typeof saved.request !== "object" || "source" in saved.request ||
        (saved.version === 2 ? !saved.view || typeof saved.view !== "object" : "view" in saved)) throw invalid();
    if (["vanderpol", "sheared"].includes(saved.request.model) && saved.version !== 2) throw invalid();
    const settings = { ...saved.request };
    if (isImported(settings.model)) settings.source = saved.source;
    validateRequest(settings);
    return { saved, settings };
}

// Check the model, numerics and physical restart points before exposing a replay.
// JSON object order has no meaning; small roundoff differences can occur between browsers.
export function verifyReplay(saved, actual) {
    function equal(a, b) {
        if (typeof b === "number") return Number.isFinite(a) && Math.abs(a - b) <= 1e-10 * Math.max(1, Math.abs(b));
        if (b && typeof b === "object") return a && typeof a === "object" && Array.isArray(a) === Array.isArray(b) &&
            Object.keys(a).length === Object.keys(b).length && Object.keys(b).every(key => Object.hasOwn(a, key) && equal(a[key], b[key]));
        return a === b;
    }
    if (saved.engineSha256 !== actual.engineSha256)
        throw problem("revision", "This analysis requires a different WebAssembly engine revision.",
            "Este análisis requiere otra versión del motor WebAssembly.");
    if (!equal(saved, actual))
        throw problem("mismatch", "Replay differs from the saved model, parameters, numerics, continuation steps or selected solution.",
            "El modelo, los parámetros, los ajustes, las ramas o la solución seleccionada difieren del análisis guardado.");
}

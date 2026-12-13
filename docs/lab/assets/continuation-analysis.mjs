import { isImported } from "./continuation-scalar.mjs";
import { validateRequest } from "./continuation-models.mjs";

export function analysis(result) {
    const { source: _, ...request } = result.settings;
    const steps = [{ action: "steady", parameter: request.parameter }];
    for (const [label, action] of [[request.hopf, "periodic"], [request.doubling, "doubling"]]) {
        if (!label) continue;
        const p = result.points.find(point => point.label === label);
        steps.push({ action, label, type: p.type, parameterValue: p.parameter, period: p.period });
    }
    return { schema: "xpplab.continuation", version: 1, engineSha256: result.engineSha256, source: result.source,
        request, initial: result.initial, parameters: result.parameters, numerics: result.numerics,
        terminations: result.terminations, steps };
}

export function readAnalysis(text) {
    if (text.length > 65536) throw Error("Analysis files must fit within 64 KiB.");
    const saved = JSON.parse(text);
    if (saved?.schema !== "xpplab.continuation" || saved.version !== 1 || typeof saved.source !== "string" ||
        !/^[0-9a-f]{64}$/.test(saved.engineSha256) || !Array.isArray(saved.steps) ||
        !saved.request || typeof saved.request !== "object" || "source" in saved.request)
        throw Error("Unsupported continuation analysis format.");
    const settings = { ...saved.request };
    if (isImported(settings.model)) settings.source = saved.source;
    validateRequest(settings);
    return { saved, settings };
}

// Check the model, numerics and physical restart points before exposing a replay.
// JSON object order has no meaning; small roundoff differences can occur between browsers.
export function verifyReplay(saved, actual) {
    function equal(a, b) {
        if (typeof b === "number") return typeof a === "number" && Math.abs(a - b) <= 1e-10 * Math.max(1, Math.abs(b));
        if (b && typeof b === "object") return a && typeof a === "object" && Array.isArray(a) === Array.isArray(b) &&
            Object.keys(a).length === Object.keys(b).length && Object.keys(b).every(key => Object.hasOwn(a, key) && equal(a[key], b[key]));
        return a === b;
    }
    if (saved.engineSha256 !== actual.engineSha256) throw Error("This analysis requires a different WebAssembly engine revision.");
    if (!equal(saved, actual)) throw Error("Replay differs from the saved model, parameters, numerics or continuation steps.");
}

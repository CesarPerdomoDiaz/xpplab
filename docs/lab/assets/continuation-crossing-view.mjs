// Row numbers in prose and desktop commands are one-based. The saved
// window uses zero-based full-diagram indices, matching the engine.
const fmt = x => String(Number(x.toPrecision(9)));

export function showCrossing(get, result, es, inspect) {
    const panel = get("[data-crossing]");
    panel.open = false;
    panel.hidden = !result.model.crossing;
    if (panel.hidden) return;
    const crossing = result.crossing;
    get("[data-crossing-found]").hidden = !crossing;
    if (!crossing) {
        get("[data-window]").textContent = es ?
            "No se observó un cambio de signo en los pares muestreados. Una rama corta puede omitir el cruce. Amplía el máximo de puntos." :
            "No sign change was observed in the sampled pairs. A short branch can miss a crossing. Increase the point budget.";
        return;
    }
    const { bracket: b, estimate: h, reason } = crossing;
    const range = (es ? "Filas " : "Rows ") + (b.first + 1) + "–" + (b.last + 1);
    const arrow = values => values.map(x => Number(x.toPrecision(6))).join(" → ");
    get("[data-window]").textContent = range + " · " + b.parameter + " = " + arrow(b.values) + ". " +
        (es ? "Tasa de crecimiento de un par complejo · " : "Growth rate of a complex pair · ") + arrow(b.rates) + "." +
        (b.companion_gap === null ? "" : (es ? " Menor distancia de los demás modos al eje imaginario en las muestras · " :
            " Smallest sampled distance of the other modes to the imaginary axis · ") + fmt(b.companion_gap) + ".");
    const label = result.points.find(p => p.type === "HB" && p.label === b.label);
    get("[data-crossing-label]").textContent = label ?
        (es ? "Etiqueta de AUTO · HB #" : "AUTO label · HB #") + b.label + " · " + b.parameter + " = " + fmt(b.native_value) +
        (es ? ". Indicador original en HB · " : ". Raw flag at HB · ") + "stable = " + label.stable +
        (es ? ". Compara ambas filas para interpretar este punto marginal." : ". Compare both rows to interpret this marginal point.") :
        (es ? "AUTO no marcó un HB en este intervalo. No hay etiqueta para reiniciar una rama." :
            "AUTO recorded no HB here. There is no HB label for a branch restart.");
    for (const [which, index] of [["first", b.first], ["last", b.last]]) {
        const button = get("[data-" + which + "-row]");
        button.textContent = (es ? "Examinar fila " : "Inspect row ") + (index + 1);
        button.onclick = () => inspect(index);
    }
    const log = get("[data-crossing-log]"), evidence = get("[data-crossing-evidence]");
    log.hidden = Boolean(h);
    evidence.hidden = !h;
    log.open = evidence.open = false;
    log.querySelector("pre").textContent = reason ?? "";
    const outcome = get("[data-crossing-result]");
    if (!h) {
        outcome.textContent = (es ? "Cruce sin determinar. " : "Unresolved crossing. ") +
            (reason.includes("another mode is too close") ?
                (es ? "Otro modo está demasiado cerca del eje imaginario para aislar el par." :
                    "Another mode is too close to the imaginary axis to isolate the pair.") :
                (es ? "Consulta el diagnóstico original." : "Inspect the original diagnostic."));
        return;
    }
    outcome.textContent = (es ? "Estimación local · " : "Local estimate · ") + b.parameter + " = " + fmt(h.value) +
        (es ? ", frecuencia angular " : ", angular frequency ") + fmt(h.frequency) +
        (es ? ", pendiente de la tasa " : ", growth rate slope ") + fmt(h.slope) +
        (es ? ". Otros modos inestables · " : ". Other unstable modes · ") + h.unstable_others + ".";
    get("[data-crossing-state]").textContent = (es ? "Equilibrio corregido · " : "Corrected equilibrium · ") +
        Object.entries(h.state).map(([v, x]) => v + " = " + fmt(x)).join(", ") + ".";
    for (const cell of evidence.querySelectorAll("[data-crossing-field]")) {
        const x = h[cell.dataset.crossingField];
        cell.textContent = x === null ? (es ? "sin otros modos" : "no other modes") : fmt(x);
    }
}

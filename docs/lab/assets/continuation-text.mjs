// Only present translated prose. Protocol names, CSV fields, parameter
// symbols and the numerical values needed to reproduce a result are shared.
const stops = {
    parameter_min: ["lower parameter bound", "límite inferior del parámetro"],
    parameter_max: ["upper parameter bound", "límite superior del parámetro"],
    norm_min: ["lower norm bound", "límite inferior de la norma"],
    norm_max: ["upper norm bound", "límite superior de la norma"],
    step_limit: ["point limit", "máximo de puntos"],
    user_target: ["requested target", "objetivo solicitado"],
    corrector_failure: ["corrector failed to converge", "el corrector no convergió"],
    numerical_failure: ["numerical failure", "fallo numérico"],
    cancelled: ["cancelled", "cancelación"],
    no_points: ["no points computed", "sin puntos calculados"],
    not_run: ["no run recorded", "sin ejecución registrada"],
    unknown: ["unknown reason", "motivo desconocido"],
};
const ordinaryStops = new Set(["parameter_min", "parameter_max", "norm_min", "norm_max", "step_limit", "user_target"]);

export function stopText(reason, es) {
    return (stops[reason] ?? stops.unknown)[es ? 1 : 0];
}

export function summary({ points, terminations }, es, saved) {
    const branches = new Set(points.map(p => p.branch)).size;
    const partial = terminations.some(t => !ordinaryStops.has(t.reason)) ||
        points.some(p => p.type === "MX" || (p.termination && !ordinaryStops.has(p.termination)));
    const stages = es ? { s: "equilibrios", p: "órbitas periódicas", d: "periodo doble" } :
        { s: "equilibria", p: "periodic orbits", d: "doubled period" };
    const reasons = terminations.map(t => {
        const reason = stopText(t.reason, es);
        return stages[t.action] && terminations.length > 1 ? stages[t.action] + " (" + reason + ")" : reason;
    }).join(", ");
    const count = es ? points.length + " muestras del diagrama en " + branches + (branches === 1 ? " rama." : " ramas.") :
        points.length + " diagram samples on " + branches + (branches === 1 ? " branch." : " branches.");
    const stopped = (es ? " Parada de AUTO · " : " AUTO stop reason · ") + reasons + ".";
    if (partial) return (es ? "Resultado parcial. " : "Partial result. ") + count + stopped +
        (es ? " Examina las últimas muestras. MX indica falta de convergencia." :
            " Inspect the last samples. MX marks a failure to converge.");
    return count + stopped + (es ? " Elige una muestra para inspeccionarla." : " Choose a sample to inspect.") +
        (saved ? (es ? " Análisis guardado reproducido." : " Saved analysis reproduced.") : "");
}

export function lessonGuide(model, id, budworm, es) {
    if (model) return es ? model.instructionsEs : model.instructions;
    if (budworm) return es ?
        "Plaga forestal. Continúa en r y selecciona los dos puntos LP. Multiplica V por 10 para recuperar la densidad original. Se ha cambiado la escala temporal. Usa el modelo original para simular trayectorias." :
        "Spruce budworm. Continue in r and select both LP points. Multiply V by 10 for the original density. Time is rescaled, so use the original model for trajectories.";
    if (id === "scalar") return es ?
        "Newton parte de la condición inicial. Continúa en cualquiera de los dos sentidos y observa el estado y la estabilidad a ambos lados de un pliegue." :
        "Newton starts at the initial state. Continue in either direction and inspect the state and stability across a fold.";
    return es ?
        "Continúa un modelo polinómico plano a través de pliegues y puntos de Hopf. El ejemplo radial también permite continuar órbitas periódicas al variar el crecimiento. Examina el radio y el periodo del ciclo tras el punto de Hopf." :
        "Continue a planar polynomial model through folds and Hopf points. The radial example also supports periodic restart in its growth parameter. Inspect the cycle radius and period after the Hopf point.";
}

const meanings = {
    LP: ["fold", "pliegue"], HB: ["Hopf crossing", "cruce de Hopf"], BP: ["branch point", "punto de ramificación"],
    PD: ["period doubling", "duplicación de periodo"], TR: ["torus onset", "aparición de un toro"],
    EP: ["endpoint", "extremo"], MX: ["no convergence", "sin convergencia"], UZ: ["target", "objetivo"],
};

export function description(point, es) {
    if (!meanings[point.type]) return "";
    return " · " + meanings[point.type][es ? 1 : 0];
}

export function stateText(state, es) {
    if (!es) return state;
    return { stable: "estable", unstable: "inestable", unknown: "sin determinar", marginal: "marginal" }[state];
}

const floquetWarnings = {
    unsupported_cycle: ["This sample does not meet the conditions for an autonomous cycle.",
        "La muestra no cumple las condiciones de un ciclo autónomo."],
    missing_spectrum: ["The multiplier spectrum is missing or incomplete.",
        "Falta el espectro de multiplicadores o está incompleto."],
    phase_error: ["The phase multiplier is too far from +1.",
        "El multiplicador de fase se aleja demasiado de +1."],
    near_unit_circle: ["A transverse multiplier is within the warning band around the unit circle.",
        "Hay un multiplicador transversal dentro de la banda de aviso en torno a la circunferencia unidad."],
    sign_disagreement: ["AUTO’s sign disagrees with the measured transverse multipliers.",
        "El signo de AUTO discrepa de los multiplicadores transversales medidos."],
    critical_point: ["The label marks a critical cycle. Compare the samples on either side.",
        "La etiqueta señala un ciclo crítico. Compara las muestras a ambos lados."],
    no_excursion: ["No state has a resolved oscillation.",
        "La resolución no permite distinguir una oscilación en ningún estado."],
    unchecked_variation: ["An independent integration of the variational equations is missing.",
        "Falta una integración independiente de las ecuaciones variacionales."],
    disputed_variation: ["Independent integrations of the variational equations do not resolve stability.",
        "Las integraciones independientes de las ecuaciones variacionales no permiten determinar la estabilidad."],
    browser_phase_error: ["The phase error reaches the lab’s limit of 0.0001.",
        "El error de fase alcanza el límite de 0.0001 del laboratorio."],
    browser_near_unit_circle: ["A transverse multiplier is too close to the unit circle for this lab.",
        "Un multiplicador transversal está demasiado cerca de la circunferencia unidad para este laboratorio."],
    missing_evidence: ["Incomplete cycle diagnostics.", "Faltan datos del diagnóstico del ciclo."],
    unknown_flag: ["The engine reports an additional numerical warning.",
        "El motor indica otra advertencia numérica."],
};

export function cycleWarning(issues, es) {
    return issues.map(key => " " + (floquetWarnings[key] ?? floquetWarnings.unknown_flag)[es ? 1 : 0]).join("");
}

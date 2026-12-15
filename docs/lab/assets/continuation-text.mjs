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

import { problem } from "./diagnostics.mjs";
import { importedModel, isImported } from "./continuation-scalar.mjs";

// The same catalogue bounds both the page controls and worker requests.
export const lessons = Object.freeze({
    saddle_node: {
        titleEs: "Pliegue de silla-nodo",
        instructionsEs: "Continúa el equilibrio inferior en a. Selecciona LP y lee el valor de x. Las raíces x = b ± √(−a) se unen en a = 0. La inferior es estable y la superior es una silla. Repite en b para trasladar las raíces sin cambiar su separación.",
        title: "Saddle-node fold", variables: ["X", "Y"], parameters: ["a", "b"], max: 100, steps: [0.012, 0.006],
        seedsEs: ["Equilibrio inferior (x = −0.4)", "Equilibrio superior (x = 0.4)"],
        seeds: ["Lower equilibrium (x = −0.4)", "Upper equilibrium (x = 0.4)"],
        instructions: "Continue the lower equilibrium in a. Select LP and read the value of x. The roots x = b ± √(−a) meet at a = 0. The lower root is stable and the upper root is a saddle. Repeat in b to translate the roots at fixed separation.",
    },
    hopf: {
        titleEs: "Hopf supercrítica",
        instructionsEs: "Continúa el origen en a. Cerca de a = 0, el origen pierde estabilidad en HB. Selecciona HB, continúa órbitas periódicas y elige una órbita guardada. Compara su máximo de x con √a y su periodo con 2π.",
        title: "Supercritical Hopf", variables: ["X", "Y"], parameters: ["a"], max: 100,
        instructions: "Continue the origin in a. At HB near a = 0 the origin loses stability. Select HB, start periodic continuation, then select a saved orbit. Compare its maximum x with √a and its period with 2π.",
    },
    wilson_cowan: {
        crossing: true,
        title: "Wilson–Cowan population rhythms", titleEs: "Ritmos poblacionales de Wilson y Cowan",
        variables: ["U", "V"], parameters: ["drive"], max: 100, steps: [0.002],
        start: { drive: -0.08 },
        seeds: ["Population rates at drive = −0.08"], seedsEs: ["Tasas de actividad con drive = −0.08"],
        numerics: {
            DSMAX: 0.012, PARMAX: 0.084, NTST: 60, NCOL: 7, IAD: 0, NPR: 500,
            EPSL: 1e-9, EPSU: 1e-9, EPSS: 1e-9, ITMX: 20, ITNW: 12,
        },
        instructions: "Increase drive from −0.08. At HB near zero, both populations should be near 0.25. Compare the linear period with 8π/√11. Continue periodic orbits and inspect the last saved cycle. Compare its period and transverse multiplier with the exercise below.",
        instructionsEs: "Aumenta drive desde −0.08. En HB, cerca de cero, ambas poblaciones deberían estar cerca de 0.25. Compara el periodo lineal con 8π/√11. Continúa las órbitas periódicas y examina el último ciclo guardado. Compara su periodo y su multiplicador transversal con el ejercicio de abajo.",
    },
    sheared: {
        title: "Two oscillators and a missing HB", titleEs: "Dos osciladores y un HB ausente",
        crossing: true, variables: ["X", "Y", "U", "V"], parameters: ["a"], max: 17,
        seeds: ["Origin · sense = −0.03", "Origin · sense = 0"],
        seedsEs: ["Origen · sense = −0.03", "Origen · sense = 0"],
        numerics: { DS: .013, DSMAX: .013, IADS: 0, NPR: 6, PARMIN: -.3, PARMAX: .3,
            EPSL: 1e-9, EPSU: 1e-9, EPSS: 1e-9, ITMX: 20, ITNW: 12 },
        instructions: "Follow the origin for 17 samples with a fixed step of 0.013. Open the crossing check and compare the two rows. Can a pair start growing when the equilibrium is already unstable? Repeat with sense = 0.",
        instructionsEs: "Sigue el origen durante 17 muestras con paso fijo de 0.013. Abre la comprobación del cruce y compara las dos filas. ¿Puede un par empezar a crecer cuando el equilibrio ya es inestable? Repite con sense = 0.",
    },
    lecar: {
        titleEs: "Membrana de Morris–Lecar",
        instructionsEs: "Varía la corriente aplicada con el conjunto de parámetros hopf. Selecciona el HB de menor corriente, cerca de 0.26246, y continúa órbitas periódicas. Localiza el primer LP cerca de 0.2484. A ambos lados de este pliegue, los ciclos interior y exterior tienen distintas amplitudes de voltaje y distinta estabilidad.",
        title: "Morris–Lecar membrane", variables: ["V", "W"], parameters: ["iapp"], max: 50, set: "hopf",
        instructions: "Continue membrane equilibria in applied current with the hopf parameter set. Select the lower-current HB near 0.26246 and continue periodic orbits. Inspect the first LP near 0.2484. The inner and outer cycles on either side of this fold have different voltage excursions and stability.",
    },
    period_doubling: {
        titleEs: "Duplicación de periodo",
        instructionsEs: "Parte del origen, continúa desde HB y busca PD cerca de a = 0.16. Un multiplicador transversal real de Floquet cruza −1. Selecciona PD y cambia a la rama de periodo doble. En su extremo, observa U en función del tiempo. Una vuelta del ciclo original invierte U y V. El nuevo ciclo se cierra al dar dos vueltas.",
        title: "Period doubling", variables: ["X", "Y", "U", "V"], parameters: ["a"], max: 100,
        instructions: "Start at the origin, continue from HB, then find PD near a = 0.16. A real transverse Floquet multiplier passes through −1. Select PD and switch to the doubled branch. Inspect its endpoint in U versus time. One primary revolution reverses U and V; the new cycle closes after two revolutions.",
    },
    vanderpol: {
        title: "Van der Pol from one cycle", titleEs: "Van der Pol a partir de un ciclo",
        instructions: "Start at μ = 1 and y = 0. Integrate a trial trajectory with RK4 and step 0.01301425. If it nearly closes, AUTO takes the guess and computes nine more samples. Does the period grow with μ? Compare with half a turn or the stationary origin.",
        instructionsEs: "Empieza con μ = 1, y = 0. Integra una trayectoria de prueba con RK4 y paso 0.01301425. Si casi se cierra, AUTO usa la estimación y calcula nueve muestras más. ¿Crece el periodo con μ? Compara con media vuelta o con el origen en reposo.",
        variables: ["X", "Y"], parameters: ["mu"], max: 10,
        seeds: ["One turn · x = 2.00862", "Half turn · x = 2.00862", "Stationary · x = 0"],
        seedsEs: ["Una vuelta · x = 2.00862", "Media vuelta · x = 2.00862", "En reposo · x = 0"],
    },
    torus: {
        titleEs: "Aparición de un toro",
        instructionsEs: "Continúa el origen hasta HB y sigue el ciclo primario. En TR, cerca de a = 0.20, un par de multiplicadores complejos conjugados cruza la circunferencia unidad. Compara sus módulos en las muestras ordinarias de ambos lados. Esta práctica detecta el cruce en la órbita primaria.",
        title: "Torus onset", variables: ["X", "Y", "U", "V"], parameters: ["a"], max: 160,
        instructions: "Continue from the origin through HB, then follow the primary cycle. At TR near a = 0.20 a complex conjugate pair crosses the unit circle. Inspect the ordinary samples on each side and compare their multiplier magnitudes. This lesson detects onset on the primary orbit.",
    },
});

function canStartPeriodic(settings, model) {
    if (!isImported(settings.model)) return !["saddle_node", "vanderpol", "sheared"].includes(settings.model);
    return Boolean(model.periodicParameter && settings.parameter === model.periodicParameter &&
        model.values[settings.parameter] < 0 && settings.step > 0 &&
        settings.lower >= -1 && settings.upper > 0 && settings.upper <= 1);
}

export function validateRequest(input) {
    if (!input || typeof input.model !== "string" || (!Object.hasOwn(lessons, input.model) && !isImported(input.model))) throw problem("lesson", "Choose a supported lesson.",
            "Elige una práctica admitida.");
    const imported = isImported(input.model);
    const keys = ["model", "parameter", "seed", "limit", "step", "hopf", "doubling"];
    if (imported) keys.push("source", "lower", "upper");
    if (input.model === "vanderpol") keys.push("ntst");
    if (!Object.keys(input).every(key => keys.includes(key))) throw problem("unsupported_option", "Unsupported continuation option.",
            "La opción de continuación no está disponible en este laboratorio.");
    const lesson = imported ? importedModel(input.source, input.model) : lessons[input.model];
    if (!lesson.parameters.includes(input.parameter) || !Number.isInteger(input.seed) ||
        input.seed < 0 || input.seed >= (lesson.seeds?.length ?? 1)) throw problem("seed", "Invalid starting point or parameter.",
            "Elige un punto inicial y un parámetro de la práctica.");
    if (!Number.isInteger(input.limit) || input.limit < 8 || input.limit > lesson.max) throw problem("point_limit", "Point limit is outside the lesson range.",
            "El máximo de puntos está fuera del intervalo de la práctica.");
    if (!(lesson.steps ?? [null]).includes(input.step)) throw problem("step", "Unqualified initial step.",
            "Elige un paso inicial de la lista.");
    for (const label of [input.hopf, input.doubling]) {
        if (!Number.isInteger(label) || label < 0 || label > 3 * lesson.max) throw problem("label", "Invalid restart label.",
            "La etiqueta de reinicio no es válida.");
    }
    if (imported && !(Number.isFinite(input.lower) && Number.isFinite(input.upper) &&
        -1000 <= input.lower && input.lower < input.upper && input.upper <= 1000 &&
        input.lower <= lesson.values[input.parameter] && lesson.values[input.parameter] <= input.upper))
        throw problem("bounds", "Use increasing bounds within ±1000 that contain the starting parameter.",
            "Usa límites crecientes entre −1000 y 1000 que contengan el valor inicial del parámetro.");
    if (input.hopf && !canStartPeriodic(input, lesson) ||
        input.doubling && (!input.hopf || input.model !== "period_doubling")) throw problem("restart", "Unsupported restart for this lesson.",
            "Este reinicio no está disponible para la práctica elegida.");
    if (input.model === "sheared") {
        if (input.limit !== lesson.max) throw problem("point_limit", "This comparison requires 17 samples.",
            "Esta comparación requiere 17 muestras.");
        return { ...lesson, start: { sense: input.seed ? 0 : -.03 } };
    }
    if (input.model === "vanderpol") {
        if (input.limit !== lesson.max || ![16, 32, 64].includes(input.ntst))
            throw problem("mesh", "Choose 16, 32 or 64 intervals and ten diagram samples.",
                "Elige 16, 32 o 64 intervalos y diez muestras del diagrama.");
        return { ...lesson, start: { X: input.seed === 2 ? 0 : 2.00862, Y: 0, mu: 1 },
            integration: { t0: 0, trans: 0, total: input.seed === 1 ? 3.331648 : 6.663296, dt: .01301425, nout: 1 },
            numerics: { DS: .02, DSMAX: .02, PARMIN: .5, PARMAX: 3, NPR: 3, NTST: input.ntst,
                NCOL: 4, EPSL: 1e-9, EPSU: 1e-9, EPSS: 1e-9, ITNW: 12, ITMX: 20 } };
    }
    return lesson;
}

export function restart(point, points, settings, model) {
    if (!point?.label) return null;
    if (point.type === "HB" && !point.periodic && !settings.hopf && canStartPeriodic(settings, model) &&
        (settings.model !== "planar" || (Math.abs(point.parameter) < 1e-5 && point.high.every(v => Math.abs(v) < 1e-5))) &&
        points.find(p => p.type === "HB" && !p.periodic)?.label === point.label) return "hopf";
    if (point.type === "PD" && point.periodic && settings.model === "period_doubling" &&
        settings.hopf && !settings.doubling && points.find(p => p.type === "PD" && p.periodic)?.label === point.label) return "doubling";
    return null;
}

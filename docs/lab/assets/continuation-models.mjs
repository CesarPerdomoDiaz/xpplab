import { scalarModel } from "./continuation-scalar.mjs";

// The same catalogue bounds both the page controls and worker requests.
export const lessons = Object.freeze({
    saddle_node: {
        title: "Saddle-node fold", variables: ["X", "Y"], parameters: ["a", "b"], max: 100, steps: [0.012, 0.006],
        seeds: ["Lower equilibrium (x = −0.4)", "Upper equilibrium (x = 0.4)"],
        instructions: "Continue the lower equilibrium in a. Select LP and read the value of x. The roots x = b ± √(−a) meet at a = 0. The lower root is stable and the upper root is a saddle. Repeat in b to translate the roots at fixed separation.",
    },
    hopf: {
        title: "Supercritical Hopf", variables: ["X", "Y"], parameters: ["a"], max: 100,
        instructions: "Continue the origin in a. At HB near a = 0 the origin loses stability. Select HB, start periodic continuation, then select a saved orbit. Compare its maximum x with √a and its period with 2π.",
    },
    lecar: {
        title: "Morris–Lecar membrane", variables: ["V", "W"], parameters: ["iapp"], max: 50, set: "hopf",
        instructions: "Continue membrane equilibria in applied current with the hopf parameter set. Select the lower-current HB near 0.26246 and continue periodic orbits. Inspect the first LP near 0.2484. The inner and outer cycles on either side of this fold have different voltage excursions and stability.",
    },
    period_doubling: {
        title: "Period doubling", variables: ["X", "Y", "U", "V"], parameters: ["a"], max: 100,
        instructions: "Start at the origin, continue from HB, then find PD near a = 0.16. A real transverse Floquet multiplier passes through −1. Select PD and switch to the doubled branch. Inspect its endpoint in U versus time. One primary revolution reverses U and V; the new cycle closes after two revolutions.",
    },
    torus: {
        title: "Torus onset", variables: ["X", "Y", "U", "V"], parameters: ["a"], max: 160,
        instructions: "Continue from the origin through HB, then follow the primary cycle. At TR near a = 0.20 a complex conjugate pair crosses the unit circle. Inspect the ordinary samples on each side and compare their multiplier magnitudes. This lesson detects onset on the primary orbit.",
    },
});

export function validateRequest(input) {
    if (!input || (!Object.hasOwn(lessons, input.model) && input.model !== "scalar")) throw Error("Choose a supported lesson.");
    const scalar = input.model === "scalar";
    const keys = ["model", "parameter", "seed", "limit", "step", "hopf", "doubling"];
    if (scalar) keys.push("source", "lower", "upper");
    if (!Object.keys(input).every(key => keys.includes(key))) throw Error("Unsupported continuation option.");
    const lesson = scalar ? scalarModel(input.source) : lessons[input.model];
    if (!lesson.parameters.includes(input.parameter) || !Number.isInteger(input.seed) ||
        input.seed < 0 || input.seed >= (lesson.seeds?.length ?? 1)) throw Error("Invalid starting equilibrium or parameter.");
    if (!Number.isInteger(input.limit) || input.limit < 8 || input.limit > lesson.max) throw Error("Point limit is outside the lesson range.");
    if (!(lesson.steps ?? [null]).includes(input.step)) throw Error("Unqualified initial step.");
    for (const label of [input.hopf, input.doubling]) {
        if (!Number.isInteger(label) || label < 0 || label > 3 * lesson.max) throw Error("Invalid restart label.");
    }
    if (scalar && !(Number.isFinite(input.lower) && Number.isFinite(input.upper) &&
        -1000 <= input.lower && input.lower < input.upper && input.upper <= 1000 &&
        input.lower <= lesson.values[input.parameter] && lesson.values[input.parameter] <= input.upper))
        throw Error("Use increasing bounds within ±1000 that contain the starting parameter.");
    if (input.hopf && (input.model === "saddle_node" || scalar) ||
        input.doubling && (!input.hopf || input.model !== "period_doubling")) throw Error("Unsupported restart for this lesson.");
    return lesson;
}

export function restart(point, points, settings) {
    if (!point?.label) return null;
    if (point.type === "HB" && !point.periodic && !settings.hopf && !["saddle_node", "scalar"].includes(settings.model) &&
        points.find(p => p.type === "HB" && !p.periodic)?.label === point.label) return "hopf";
    if (point.type === "PD" && point.periodic && settings.model === "period_doubling" &&
        settings.hopf && !settings.doubling && points.find(p => p.type === "PD" && p.periodic)?.label === point.label) return "doubling";
    return null;
}

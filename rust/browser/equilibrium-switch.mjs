// Shared branch-switch controls and numerical evidence tables.
// An equilibrium branch ID need not identify a single continuous path.
// Use the separate, signed arms emitted by the corrector for all rendering.
const element = id => document.getElementById(id);
const local = (en, es) => element("switch-language").value === "es" ? es : en;
const sign = value => value < 0 ? "−" : "+";
const format = value => Number(value.toPrecision(7)).toString();

export const switchFields = {
    vary: ["Parameter", "Parámetro", "a"],
    candidate: ["Candidate value", "Valor candidato", "0"],
    radius: ["Search radius", "Radio de búsqueda", "0.01"],
    "parent-slope": ["Parent slope (optional)", "Pendiente de la rama inicial (opcional)", ""],
    amplitude: ["State displacement", "Desplazamiento del estado", "0.04"],
    ds: ["Arclength step", "Paso de longitud de arco", "0.025"],
    steps: ["Points per arm", "Puntos por lado", "10"],
    tol: ["Residual tolerance", "Tolerancia del residuo", "1e-10"]
};

export const doublingFields = {
    period: ["Parent period", "Periodo inicial", "6.28"],
    grid: ["Doubled orbit grid", "Pasos en la órbita doble", "256"],
    vary: ["Parameter", "Parámetro", "mu"],
    amplitude: ["Projected amplitude", "Amplitud proyectada", "0.05"],
    tol: ["Residual tolerance", "Tolerancia del residuo", "1e-9"],
    "verify-radius": ["Verification radius (optional)", "Radio de verificación (opcional)", ""]
};

const doubling = () => element("analysis").value === "periodic-double";

export function describeSwitch() {
    const lang = element("switch-language").value;
    for (const id of ["scientific-controls", "switch-description", "switch-details", "switch-title", "doubling-title",
                      "status", "measurement", "endpoint", "plot"]) element(id).lang = lang;
    element("switch-title").textContent = local("Switch equilibrium branches", "Cambio de rama de equilibrios");
    element("doubling-title").textContent = local("Period-doubling branch switch", "Cambio de rama por duplicación de periodo");
    element("switch-description").textContent = doubling() ? local(
        "Start at an isolated crossing of −1 on a periodic orbit. A positive parameter radius checks two grids and three amplitudes. Leave it blank for a single correction. In the example, try sat=-1 for a subcritical flip or sat=0 for a neutral family.",
        "Empieza en un cruce aislado de −1 en una órbita periódica. Un radio positivo del parámetro activa pruebas en dos mallas y tres amplitudes. Déjalo vacío para una sola corrección. En el ejemplo, prueba sat=-1 para un caso subcrítico o sat=0 para una familia neutra."
    ) : local(
        "Use an equilibrium at the initial parameter. For a moving parent, enter dx/dp in state order, separated by commas. A blank slope means zero. Start near a simple real crossing. Each arm includes its corrected first point and can contain up to 12 points.",
        "Usa un equilibrio en el parámetro inicial. Si la rama inicial varía, escribe las componentes de dx/dp en orden, separadas por comas. Una pendiente vacía equivale a cero. Empieza cerca de un cruce real simple. Cada lado admite hasta 12 puntos, incluido el primer punto corregido."
    );
    for (const [key, [en, es]] of Object.entries(doubling() ? doublingFields : switchFields)) {
        const input = element("science-" + key);
        input.parentElement.firstChild.textContent = local(en, es);
        input.setAttribute("aria-describedby", "switch-description");
        input.required = !["parent-slope", "verify-radius"].includes(key);
    }
}

export function resetSwitch() {
    element("prepare-restart").removeAttribute("lang");
    element("download").textContent = "Trajectory CSV";
    element("download").download = "trajectory.csv";
    element("switch-details").hidden = true;
    element("switch-details").open = false;
    element("switch-rows").replaceChildren();
    for (const id of ["scientific-controls", "status", "measurement", "endpoint", "plot", "trajectory"]) {
        if (doubling() || element("analysis").value === "switch-equilibrium") element(id).lang = element("switch-language").value;
        else element(id).removeAttribute("lang");
    }
}

function status(value) {
    const names = {
        completed: ["complete", "completo"],
        unresolved: ["unresolved", "sin resolver"],
        partial: ["partial", "parcial"],
        correction_failure: ["correction stopped", "corrección interrumpida"],
        work_limit: ["work limit", "límite de cálculo"],
        cancelled: ["cancelled", "cancelado"],
        stable: ["stable", "estable"],
        unstable: ["unstable", "inestable"],
        saddle: ["saddle", "silla"]
    };
    return local(...(names[value] ?? names.unresolved));
}

export function switchStatus(record) {
    if (doubling()) return local("Period doubling", "Duplicación de periodo") + " · " +
        status(record.termination) + " · " + record.samples.length + local(" samples.", " muestras.");
    const count = record.arms.reduce((n, arm) => n + arm.points.length, 0);
    return local("Switch", "Cambio de rama") + " · " + status(record.termination)
        + " · " + count + local(" corrected points.", " puntos corregidos.");
}

export function switchReady() {
    return local("Ready.", "Listo.");
}

export function switchComputing() {
    if (doubling()) return local("Correcting doubled orbits…", "Corrigiendo órbitas de periodo doble…");
    return local("Checking both daughter arms…", "Comprobando los dos lados de la rama nueva…");
}

export function switchProblem(message) {
    if (doubling()) return local(message,
        /radius|verified doubling/.test(message)
            ? "Para verificar, indica un radio positivo, de 128 a 1024 pasos en múltiplos de cuatro y una amplitud mayor que 256 veces la tolerancia."
            : "Revisa el modelo, la órbita inicial, el parámetro y la amplitud.");
    const help = [
        [/slope/, "Indica una pendiente finita por cada variable, separadas por comas."],
        [/unknown switch parameter/, "El parámetro indicado no está en el modelo."],
        [/smooth autonomous/, "Se necesita una EDO autónoma y suave con entre uno y ocho estados."],
        [/points per arm|candidate/, "Revisa el candidato, el radio, el paso y la amplitud. Usa de 1 a 12 puntos por lado."],
        [/finite|number/, "Introduce valores numéricos finitos."]
    ];
    const reason = help.find(([pattern]) => pattern.test(message))?.[1];
    return local(message, reason ?? "No se pudo calcular el cambio de rama. Revisa el modelo y los parámetros.");
}

function unresolved(record) {
    const help = {
        parent: ["Check the initial equilibrium, parent slope and isolated eigenvalue crossing.",
            "Revisa el equilibrio inicial, la pendiente y el cruce de un valor propio aislado."],
        kernel: ["Check the bracket and the strength of the crossing.",
            "Revisa el intervalo de búsqueda y la transversalidad del cruce."],
        reduction: ["The nonlinear terms did not resolve across three displacement scales.",
            "Los términos no lineales no se resolvieron en las tres escalas de desplazamiento."],
        daughter_correction: ["The corrected probes could not verify both sides.",
            "Los puntos de prueba corregidos no verificaron ambos lados."]
    };
    if (record.termination !== "unresolved") return switchStatus(record);
    return local(...help[record.stage]);
}

function prepareTable(summary, caption, labels) {
    const head = element("switch-head"), body = element("switch-rows");
    element("switch-details").hidden = false;
    element("switch-summary").textContent = summary;
    element("switch-caption").textContent = caption;
    element("switch-region").setAttribute("aria-label", caption);
    head.replaceChildren();
    body.replaceChildren();
    for (const label of labels) {
        const th = document.createElement("th");
        th.scope = "col";
        th.textContent = label;
        head.append(th);
    }
    return body;
}

export function showSwitch(record) {
    if (doubling()) return showDoubling(record);
    const lang = element("switch-language").value;
    element("download").textContent = local("Arm data CSV", "Ramas CSV");
    element("download").download = "equilibrium-arms.csv";
    element("trajectory").lang = lang;
    element("trajectory").textContent = element("switch-title").textContent;
    if (!record.arms.length) {
        element("endpoint").textContent = local("No daughter points published.", "No se publicaron puntos de las ramas nuevas.");
        return unresolved(record) + " " + local(record.message, "El informe JSON contiene el diagnóstico completo.");
    }
    const kind = record.family === "pitchfork_like"
        ? local("Pitchfork-like crossing", "Cruce de tipo horquilla")
        : local("Transcritical-like crossing", "Cruce de tipo transcrítico");
    const messages = [kind + " · " + record.parameter + " ≈ " + format(record.critical.point.parameter) + ".",
        local("Numerical evidence at three scales. Arm sign measures departure from the parent.",
              "Evidencia numérica en tres escalas. El signo indica la separación respecto a la rama inicial.")];
    const body = prepareTable(local("Inspect the corrected points", "Ver los puntos corregidos"),
        local("Signed arms, parameter tangent and local stability",
            "Lados, componente paramétrica de la tangente y estabilidad local"),
        [local("Arm", "Lado"), local("Point", "Punto"), record.parameter, ...record.states,
         "d" + record.parameter + "/ds", local("Stability", "Estabilidad"), local("Residual", "Residuo")]);
    for (const arm of record.arms) {
        messages.push(local("Arm ", "Lado ") + sign(arm.sign) + " · " +
            local("initial parameter change ", "variación inicial del parámetro ") + sign(arm.parameter_direction)
            + " · " + status(arm.termination) + ".");
        if (arm.message) messages.push(local(arm.message,
            arm.message.includes("unstable dimension")
                ? "Cambió la dimensión inestable. Se conservan los puntos válidos."
                : "Se conservan los puntos válidos. Consulta el diagnóstico en el informe JSON."));
        for (const [i, p] of arm.points.entries()) {
            const row = body.insertRow();
            for (const value of [sign(arm.sign), i + 1, format(p.parameter), ...p.state.map(format),
                format(p.tangent.at(-1)), status(p.stability), p.residual.toExponential(2)]) row.insertCell().textContent = value;
        }
    }
    return messages.join(" ");
}

export function switchGeometry(record, points, horizontal, vertical) {
    const physical = Math.max(horizontal, vertical) <= record.states.length;
    const project = p => [horizontal, vertical].map(i => i ? p.state[i-1] : p.parameter);
    const parent = physical ? record.parent.samples.map(project) : [];
    const critical = physical ? [project(record.critical.point)] : [];
    let offset = 0;
    const arms = record.arms.map(arm => {
        const start = offset;
        offset += arm.points.length;
        return {sign:arm.sign, samples:points.slice(start, offset)};
    });
    return {parent, critical, arms, extent:[...points, ...parent, ...critical]};
}

export function drawSwitch(ctx, px, py, geometry) {
    ctx.save();
    const line = (samples, color, dash) => {
        ctx.strokeStyle = ctx.fillStyle = color;
        ctx.setLineDash(dash);
        ctx.beginPath();
        samples.forEach(([x, y], i) => i ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y)));
        ctx.stroke();
        ctx.setLineDash([]);
    };
    line(geometry.parent, "#526964", [2, 4]);
    for (const [x, y] of geometry.critical) {
        ctx.beginPath();
        ctx.arc(px(x), py(y), 4, 0, 2*Math.PI);
        ctx.stroke();
    }
    for (const {sign, samples} of geometry.arms) {
        line(samples, sign < 0 ? "#934512" : "#086f63", sign < 0 ? [6, 4] : []);
        for (const [x, y] of samples) {
            if (sign < 0) ctx.fillRect(px(x)-2.5, py(y)-2.5, 5, 5);
            else {
                ctx.beginPath();
                ctx.arc(px(x), py(y), 2.8, 0, 2*Math.PI);
                ctx.fill();
            }
        }
    }
    ctx.restore();
    const caption = local("Squares mark arm − and filled circles arm +.",
        "Los cuadrados indican el lado − y los círculos llenos el lado +.");
    return caption + (geometry.parent.length ? local(" The dotted line shows the sampled parent. The open circle marks the crossing.",
        " La línea de puntos muestra la rama inicial muestreada. El círculo vacío señala el cruce.") : "");
}


function doublingTable(record) {
    const grids = record.verification?.grids;
    if (!grids?.some(g => g.parent.length)) return;
    const body = prepareTable(
        local("Inspect the corrected orbits", "Ver las órbitas corregidas"),
        local("Trial orbits and the candidate critical multiplier. Gaps are minimum distances half a period apart.",
            "Órbitas de prueba y multiplicador crítico candidato. La separación mínima se mide a medio periodo."),
        [local("Orbit", "Órbita"), local("Grid", "Pasos"), local("Amplitude", "Amplitud"), record.parameter,
         local("Period", "Periodo"), local("Multiplier", "Multiplicador"), local("Minimum gap", "Separación mínima"),
         "Δ" + record.parameter + "/A²", local("Residual", "Residuo")]);
    const add = (n, p, d) => {
        const [real, imaginary] = p.multipliers[p.critical_index];
        const mode = format(real) + (imaginary ? " " + sign(imaginary) + " " + format(Math.abs(imaginary)) + "i" : "");
        const row = body.insertRow();
        for (const cell of [d ? local("Doubled", "Doble") : local("Parent", "Inicial"), n,
            d ? format(d.amplitude) : "—", format(p.parameter), format(p.period), mode,
            d ? format(d.minimum_separation) : "—", d ? format(d.parameter_ratio) : "—", p.residual.toExponential(2)])
            row.insertCell().textContent = cell;
    };
    for (const g of grids) {
        for (const p of g.parent) add(g.parent_grid, p);
        for (const d of g.daughters) add(g.daughter_grid, d.point, d);
    }
}

export function doublingReady(parameter, n) {
    return local("Set " + parameter + " and copied " + n + " nodes. Check the original phase section, step and minimum gap before running.",
        "Se ajustó " + parameter + " y se copiaron " + n + " nodos. Revisa la sección de fase original, el paso y la separación mínima antes de continuar.");
}

function showDoubling(record) {
    const button = element("prepare-restart");
    button.lang = element("switch-language").value;
    button.textContent = local("Use the doubled orbit as a mesh guess", "Usar la órbita doble como aproximación en malla");
    element("trajectory").lang = element("switch-language").value;
    element("trajectory").textContent = element("doubling-title").textContent;
    doublingTable(record);
    if (record.termination !== "completed") {
        element("endpoint").textContent = local("No doubled orbit published.", "No se publicó ninguna órbita de periodo doble.");
        const reason = {
            parent: "Revisa la órbita inicial, su periodo y el aislamiento del multiplicador.",
            crossing: "El cruce de −1 no se resolvió en las dos mallas. Revisa el parámetro y el radio.",
            daughter: "No se pudo confirmar la órbita doble en las dos mallas.",
            scaling: "Los cambios de parámetro no confirman una ley cuadrática en las tres amplitudes.",
            stability: "Los multiplicadores no confirman la estabilidad esperada del modo crítico."
        };
        return local(record.message, (record.termination === "unresolved" ? reason[record.stage] : status(record.termination))
            + " Consulta el diagnóstico completo en el informe JSON.");
    }
    const kind = record.family === "supercritical_like"
        ? local("Supercritical-like scaling", "Comportamiento de tipo supercrítico")
        : local("Subcritical-like scaling", "Comportamiento de tipo subcrítico");
    const evidence = record.verification
        ? kind + local(" at three amplitudes on two grids.", " en tres amplitudes y dos mallas.")
        : local("Single correction. Crossing and scaling unchecked.", "Una corrección. Sin verificar el cruce ni la ley de escala.");
    return evidence + " " + record.parameter + " ≈ " + format(record.orbit_parameter)
        + local(" · period ", " · periodo ") + format(record.period)
        + local(" · half-period gap ", " · separación a medio periodo ") + format(record.half_period_separation)
        + local(" · orbit ", " · órbita ") + status(record.stability) + ".";
}

export function doublingCaption(x, y, period, first, half, last) {
    return y + local(" versus ", " frente a ") + x + ". " + y
        + local(" at start, half-period and end", " al inicio, a medio periodo y al final")
        + " (T ≈ " + format(period) + ") = " + [first, half, last].map(format).join(", ") + ".";
}

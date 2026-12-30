import { sourceFor } from "./models.mjs";

// xppe_equilibrium_check returns the verdict in flags and two measured
// counts. Do not infer stability from Newton's raw eigenvalues.
const metrics = [
    "flags", "residualInf", "scaledResidual", "scaledCorrection", "rcond", "spectralDifference",
    "replicateDifference", "neutralBand", "minimumMargin", "stableCount", "unstableCount", "typeSeparation",
];

const distance = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])));
const pair = values => Array.isArray(values) && values.length === 2 && values.every(Number.isFinite);

export function recordCheck(result, guess, sample, first, discrete = false) {
    const { state, native, checked, evidence, apiVersion } = result;
    if (!Number.isInteger(apiVersion) || apiVersion < 33 || !pair(state) ||
        !pair(native.real) || !pair(native.imag) || evidence.length !== metrics.length)
        throw Error("Incomplete Newton output.");
    const checks = Object.fromEntries(metrics.map((key, i) => [key, evidence[i]]));
    const { flags, stableCount, unstableCount } = checks;
    if (!Number.isInteger(flags) || flags < 0 || flags > 255) throw Error("Missing check flags.");
    // For a fixed point of a map, compare multiplier moduli with one.
    // Keep both original spectra in the archive, including negative signs.
    const margins = spectrum => discrete ? spectrum.real.map((v, i) =>
        Math.hypot(v, spectrum.imag[i]) - 1) : spectrum.real;
    const raw = margins(native), verified = margins(checked);
    const complete = pair(checked.real) && pair(checked.imag) &&
        evidence.slice(1).every(v => Number.isFinite(v) && v >= 0) &&
        checks.minimumMargin > checks.neutralBand &&
        verified.every((v, i) => Math.abs(v) > checks.neutralBand &&
            Math.sign(v) === Math.sign(raw[i])) &&
        [stableCount, unstableCount].every(Number.isInteger) && stableCount + unstableCount === 2 &&
        stableCount === verified.filter(v => v < 0).length && unstableCount === verified.filter(v => v > 0).length;
    let stability = "unresolved", type = "unresolved";
    if ((flags === 0 || flags === 64) && complete) {
        stability = stableCount === 2 ? "stable" : unstableCount === 2 ? "unstable" : "saddle";
        if (!flags && checks.typeSeparation > 2 * checks.neutralBand)
            type = checked.imag.every(v => v === 0) ? "real" : "complex";
    }
    return {
        apiVersion, guess, state, native, checked, checks, stability, type,
        driftFromFirst: first ? distance(state, first) : 0,
        displacementFromSample: distance(state, sample),
    };
}

function notes(attempt, outside, transferable, es) {
    const messages = [], flags = attempt.checks.flags;
    const descriptions = [
        ["The native check is unavailable.", "La comprobación nativa no está disponible."],
        ["The residual is too large.", "El residuo es demasiado grande."],
        ["The correction is too large.", "La corrección es demasiado grande."],
        ["The root equations or the spectrum near the stability boundary are poorly conditioned.", "Las ecuaciones del equilibrio o el espectro cerca del límite de estabilidad están mal condicionados."],
        ["A real part is too close to zero to assign stability.", "Una parte real está demasiado cerca de cero para determinar la estabilidad."],
        ["The spectra disagree.", "Los espectros discrepan."],
        ["Repeated or poorly separated eigenvalues leave the type unresolved.", "Los autovalores repetidos o muy próximos impiden distinguir el tipo."],
        ["The numerical check failed.", "Falló la comprobación numérica."],
    ];
    descriptions.forEach((text, i) => { if (flags & (1 << i)) messages.push(text[Number(es)]); });
    if (attempt.stability === "unresolved" && !(flags & ~64))
        messages.push(es ? "La evidencia está incompleta." : "The evidence is incomplete.");
    if (outside) messages.push(es ? "El candidato queda fuera del campo visible." : "The candidate lies outside the visible field.");
    else if (attempt.stability !== "unresolved")
        messages.push(es ? "El signo + marca el candidato." : "The + marks the candidate.");
    if (!transferable) messages.push(es ? "El candidato supera el intervalo inicial de −10 a 10." :
        "The candidate lies beyond the initial range of −10 to 10.");
    return messages.join(" ");
}

function marker(state, ctx, px, py, left, dark) {
    const x = px(state[left]), y = py(state[1 - left]);
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(x - 6, y); ctx.lineTo(x + 6, y);
    ctx.moveTo(x, y - 6); ctx.lineTo(x, y + 6);
    ctx.lineWidth = 5;
    ctx.strokeStyle = dark ? "#161a29" : "#ffffff";
    ctx.stroke();
    ctx.lineWidth = 2.4;
    ctx.strokeStyle = dark ? "#ffffff" : "#111a3b";
    ctx.stroke();
    ctx.restore();
}

export function bindEquilibrium(root, { es, refresh, download, useStart }) {
    const panel = root.querySelector("#equilibrium-result");
    const solve = root.querySelector("[data-root-check]");
    const refine = root.querySelector("[data-root-refine]");
    const use = root.querySelector("[data-root-use]");
    const json = root.querySelector("[data-root-json]");
    const verdict = panel.querySelector("[data-root-verdict]");
    const point = panel.querySelector("[data-root-point]");
    const note = panel.querySelector("[data-root-note]");
    const details = panel.querySelector("[data-root-details]");
    const evidence = panel.querySelector("[data-root-evidence]");
    const history = panel.querySelector("[data-root-history]");
    const log = panel.querySelector("[data-root-log]");
    const label = solve.textContent;
    let data, sample, worker, timer, attempts = [], failure, engineSha256;
    const fmt = value => Number.isFinite(value) ? String(Number(value.toPrecision(7))) : (es ? "sin medir" : "unmeasured");
    const coords = state => state.map((v, i) => `${data.names[i + 1]} = ${fmt(v)}`).join(" · ");
    const spectrum = values => values.real.map((a, i) => {
        const b = values.imag[i];
        if (!Number.isFinite(a) || !Number.isFinite(b)) return fmt(null);
        return fmt(a) + (b ? ` ${b < 0 ? "−" : "+"} ${fmt(Math.abs(b))}i` : "");
    }).join("\n");

    function stop() {
        clearTimeout(timer);
        worker?.terminate();
        worker = undefined;
        solve.textContent = label;
    }

    function hideResult() {
        point.textContent = note.textContent = "";
        details.hidden = log.hidden = refine.hidden = use.hidden = json.hidden = true;
    }

    function cancel() {
        stop();
        attempts = [];
        failure = engineSha256 = undefined;
        panel.hidden = true;
        details.open = log.open = false;
        hideResult();
    }

    function outside(state) {
        const x = data.phaseField.coordinates;
        return state.some(v => v < x[0] || v > x.at(-1));
    }

    function show(attempt) {
        const { state, checks, stability, type } = attempt;
        const names = es ? { stable: "Linealmente estable", unstable: "Linealmente inestable", saddle: "Punto de silla",
            unresolved: "Estabilidad sin determinar" } :
            { stable: "Linearly stable", unstable: "Linearly unstable", saddle: "Saddle",
            unresolved: "Stability unresolved" };
        const transferable = state.every(v => Math.abs(v) <= 10);
        solve.textContent = es ? "Recalcular desde la muestra" : "Recheck from sample";
        verdict.textContent = names[stability];
        const count = es ? `Cálculo ${attempts.length} de 3` : `Solve ${attempts.length} of 3`;
        point.textContent = `${coords(state)}\n${es ? "Residuo" : "Residual"} ${fmt(checks.residualInf)} · ${count}`;
        note.textContent = notes(attempt, outside(state), transferable, es);
        details.hidden = json.hidden = false;
        refine.hidden = attempts.length >= 3 || Boolean(checks.flags & (1 | 128));
        use.hidden = stability === "unresolved" || !transferable;
        evidence.replaceChildren();
        const types = es ? { real: "Par real", complex: "Par complejo", unresolved: "Sin determinar" } :
            { real: "Real pair", complex: "Complex pair", unresolved: "Unresolved" };
        for (const [title, body] of [
            [es ? "Muestra de partida" : "Selected sample", coords(sample)],
            [es ? "Autovalores de Newton" : "Newton eigenvalues", spectrum(attempt.native)],
            [es ? "Autovalores comprobados" : "Checked eigenvalues", spectrum(attempt.checked)],
            [es ? "Tipo de par" : "Eigenvalue pair", types[type]],
            [es ? "Diferencia entre espectros" : "Spectral difference", fmt(checks.spectralDifference)],
            [es ? "Banda de neutralidad" : "Neutral band", fmt(checks.neutralBand)],
            [es ? "Condición recíproca" : "Reciprocal condition estimate", fmt(checks.rcond)],
            [es ? "Corrección escalada" : "Scaled correction", fmt(checks.scaledCorrection)],
            [es ? "Distancia máxima a la muestra" : "Maximum coordinate change from sample", fmt(attempt.displacementFromSample)],
        ]) {
            const dt = document.createElement("dt"), dd = document.createElement("dd");
            dt.textContent = title;
            dd.textContent = body;
            evidence.append(dt, dd);
        }
        history.replaceChildren(...attempts.map(item => {
            const li = document.createElement("li");
            li.textContent = `${coords(item.state)} · ${es ? "cambio desde el primer cálculo" : "shift from first solve"} ${fmt(item.driftFromFirst)}`;
            return li;
        }));
    }

    function failed(code, diagnostic = "") {
        stop();
        failure = { code, diagnostic };
        verdict.textContent = code === "timeout" ?
            (es ? "Se alcanzó el límite de ocho segundos." : "The eight-second check limit was reached.") :
            (es ? "No se pudo verificar el candidato de Newton." : "The Newton candidate could not be verified.");
        note.textContent = es ? "Prueba otro punto de la malla. La trayectoria no ha cambiado." :
            "Try a different mesh point. The trajectory is unchanged.";
        log.hidden = !diagnostic;
        log.querySelector("pre").textContent = diagnostic;
        json.hidden = false;
        refresh();
    }

    function request(again) {
        if (worker) {
            stop();
            if (attempts.length) show(attempts.at(-1));
            else cancel();
            refresh();
            return;
        }
        if (!again) cancel();
        if (attempts.length >= 3) return;
        const guess = attempts.at(-1)?.state ?? sample;
        panel.hidden = false;
        hideResult();
        verdict.textContent = es ? "Comprobando el equilibrio…" : "Checking the equilibrium…";
        solve.textContent = es ? "Cancelar comprobación" : "Cancel check";
        try {
            const current = new Worker(new URL("./worker.mjs", import.meta.url), { type: "module" });
            worker = current;
            timer = setTimeout(() => { if (worker === current) failed("timeout"); }, 8000);
            current.onerror = () => { if (worker === current) failed("worker"); };
            current.onmessage = ({ data: response }) => {
                if (worker !== current) return;
                if (attempts.length && engineSha256 !== response.engineSha256)
                    return failed("engine", "The engine changed between Newton solves.");
                engineSha256 = response.engineSha256;
                if (response.error) return failed(response.code, response.error);
                stop();
                try {
                    const item = recordCheck(response.equilibrium, guess, sample, attempts[0]?.state);
                    attempts.push(item);
                    show(item);
                    refresh();
                } catch (error) { failed("evidence", error.message); }
            };
            current.postMessage({ ...data.settings, equilibrium: guess });
            refresh();
        } catch { failed("worker"); }
    }

    solve.addEventListener("click", () => request(false));
    refine.addEventListener("click", () => request(true));
    use.addEventListener("click", () => useStart(attempts.at(-1).state));
    json.addEventListener("click", () => {
        const { model, names, settings } = data;
        const file = {
            schema: "xpplab.browser-equilibrium", version: 1, model, engineSha256: engineSha256 ?? null,
            verification: { api: "xppe_equilibrium_check", evidenceLength: metrics.length, refinement: "manual", maxSolves: 3 },
            source: sourceFor(settings), states: names.slice(1), sample, attempts, failure: failure ?? null,
        };
        download(`${model}-equilibrium.json`, JSON.stringify(file, null, 2) + "\n", "application/json");
    });

    function prepare(result, state) {
        // Axis swaps preserve the current canonical sample and its evidence.
        if (result !== data || distance(state, sample)) {
            cancel();
            data = result;
            sample = state;
        }
        const item = attempts.at(-1);
        if (!worker && !failure && item && item.stability !== "unresolved" && !outside(item.state))
            return { draw: (...args) => marker(item.state, ...args) };
    }
    return { prepare, cancel };
}

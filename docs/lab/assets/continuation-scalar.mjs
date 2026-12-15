import { problem } from "./diagnostics.mjs";

// The worker accepts this small autonomous polynomial grammar. Only reconstructed,
// validated declarations reach XPPAUT's general-purpose model reader.
export const scalarExample = "par a=-.16,b=.1\nx'=a+(x-b)^2\ninit x=-.25\ndone\n";
// Positive rescaling preserves equilibria and their stability, not elapsed time.
export const budwormExample = [
    "# Spruce budworm, k=10. Equilibria only. Physical density u=10*v.",
    "# Time has been rescaled. Use budworm.ode for trajectories.",
    "par r=.5", "v'=r*v*(1-v)*(1+100*v^2)-10*v^2", "init v=.07", "done", "",
].join("\n");
export const planarExample = "par mu=-.12,k=2\nx'=(mu-(x^2+y^2))*x-k*y\ny'=k*x+(mu-(x^2+y^2))*y\ninit x=.05,y=.03\ndone\n";
export function isImported(id) { return id === "scalar" || id === "planar"; }
const literal = /^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?/;
const allowedParameters = ["a", "b", "c", "k", "r", "mu", "alpha", "beta", "gain", "bias"];
const allowedStates = ["x", "y", "z", "u", "v", "w", "q"];

function number(text, line) {
    const value = Number(text);
    if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/.test(text) || Math.abs(value) > 1000 ||
        (value === 0 && /[1-9]/.test(text.split("e")[0])))
        throw problem("constant", "Use representable decimal constants between −1000 and 1000.",
            "Usa constantes decimales representables entre −1000 y 1000.", line);
    return value;
}

function polynomial({ expression, line }, names) {
    let remaining = expression.trim(), count = 0;
    function take(pattern) {
        const match = pattern.exec(remaining);
        if (!match) return null;
        if (++count > 64) throw problem("tokens", "Use at most 64 expression tokens.",
            "Usa como máximo 64 elementos por expresión.", line);
        remaining = remaining.slice(match[0].length).trimStart();
        return match[0];
    }
    function sum(depth) {
        term(depth);
        while (take(/^[+-]/)) term(depth);
    }
    function term(depth) {
        factor(depth);
        while (take(/^\*/)) factor(depth);
    }
    function factor(depth) {
        take(/^[+-]/);
        if (take(/^\(/)) {
            if (depth >= 8) throw problem("depth", "Use at most eight nested parentheses.",
                "Usa como máximo ocho niveles de paréntesis.", line);
            sum(depth + 1);
            if (!take(/^\)/)) throw problem("parentheses", "Close each parenthesis.", "Cierra cada paréntesis.", line);
        } else {
            const constant = take(literal);
            if (constant !== null) number(constant, line);
            else if (!names.includes(take(/^[a-z][a-z0-9]*/)))
                throw problem("expression", "Use the declared state and parameters in the polynomial.",
                    "Usa los estados y parámetros declarados en el polinomio.", line);
        }
        if (take(/^\^/) && !take(/^[1-4](?![.\da-z])/))
            throw problem("power", "Use integer powers from 1 through 4.", "Usa potencias enteras de 1 a 4.", line);
    }
    sum(0);
    if (remaining) throw problem("polynomial", "Use polynomial sums, differences, products and powers 1–4.",
        "Usa sumas, restas, productos y potencias de 1 a 4.", line);
    return expression.replace(/\s/g, "");
}

// Only this two-parameter radial cubic family has a qualified imported
// periodic restart. Other polynomials can still be followed at equilibrium.
function radialGrowth(states, rhs, parameters) {
    const [x, y] = states;
    for (const growth of Object.keys(parameters)) {
        for (const [frequency, value] of Object.entries(parameters)) {
            if (frequency === growth || value < .5 || value > 3) continue;
            const envelope = "(" + growth + "-(" + x + "^2+" + y + "^2))";
            if (rhs[0] === envelope + "*" + x + "-" + frequency + "*" + y &&
                rhs[1] === frequency + "*" + x + "+" + envelope + "*" + y) return growth;
        }
    }
    return null;
}

export function importedModel(source, id) {
    const dimension = id === "planar" ? 2 : 1;
    if (typeof source !== "string" || source.length > 4096 || /[^\t\r\n\x20-\x7e]|\r(?!\n)/.test(source))
        throw problem("source", "Use an ASCII .ode model of at most 4 KiB with Windows or Unix line endings.",
            "Usa un modelo .ode en ASCII de hasta 4 KiB con saltos de línea de Windows o Unix.");
    const lines = source.split(/\r?\n/);
    if (lines.length > 40 || lines.some(line => line.length > 200))
        throw problem("lines", "Use at most 40 lines of up to 200 characters.",
            "Usa como máximo 40 líneas de hasta 200 caracteres.");
    const parameters = {}, initials = {};
    const equations = new Map();
    let done = false;
    for (const [index, raw] of lines.entries()) {
        const text = raw.trim().toLowerCase(), line = index + 1;
        // The workflow also exports the original source for native replay.
        // Do not discard includes or continuations as harmless comments.
        if (/^#\s*include\b/.test(text) || text.includes("\\"))
            throw problem("external", "Includes, paths and line continuations are unavailable.",
                "No se admiten inclusiones de archivos, rutas ni líneas continuadas.", line);
        if (!text || text.startsWith("#")) continue;
        if (done) throw problem("after_done", "Only comments and blank lines can follow done.",
            "Después de done solo se admiten comentarios y líneas en blanco.", line);
        if (text === "done") { done = true; continue; }
        const decl = /^(par|init)\s+(.+)$/.exec(text);
        if (decl) {
            const parameter = decl[1] === "par", table = parameter ? parameters : initials;
            for (const entry of decl[2].split(",")) {
                const match = /^\s*([a-z]+)\s*=\s*(\S+)\s*$/.exec(entry);
                if (!match || !(parameter ? allowedParameters : allowedStates).includes(match[1]) || Object.hasOwn(table, match[1]))
                    throw problem("declaration", "Check declaration names, numeric values and duplicates.",
                        "Revisa los nombres declarados, los valores numéricos y las declaraciones repetidas.", line);
                table[match[1]] = number(match[2], line);
            }
        } else {
            const ode = /^([a-z]+)'\s*=\s*(.+)$/.exec(text);
            if (!ode || equations.size >= dimension || !allowedStates.includes(ode[1]) || equations.has(ode[1]))
                throw problem("equations", "Use " + dimension + " distinct differential equation(s), with par and init declarations.",
                    "Usa " + (dimension === 1 ? "una ecuación diferencial" : "dos ecuaciones diferenciales distintas") +
                    " y declaraciones par e init.", line);
            equations.set(ode[1], { expression: ode[2], line });
        }
    }
    if (!done) throw problem("done", "End the model with done.", "Termina el modelo con done.");
    const names = Object.keys(parameters);
    const states = [...equations.keys()];
    if (states.length !== dimension || Object.keys(initials).length !== dimension ||
        !states.every(state => Object.hasOwn(initials, state)) || !names.length || names.length > 4)
        throw problem("dimension", "Declare " + dimension + " state(s), one initial value per state and one to four parameters.",
            "Declara " + (dimension === 1 ? "un estado" : "dos estados") +
            ", un valor inicial por estado y entre uno y cuatro parámetros.");
    const checked = states.map(state => polynomial(equations.get(state), [...states, ...names]));
    const engineSource = ["par " + names.map(key => key + "=" + parameters[key]).join(","),
        ...states.map((state, i) => state + "'=" + checked[i]),
        "init " + states.map(state => state + "=" + initials[state]).join(","), "done", ""].join("\n");
    return { variables: states.map(state => state.toUpperCase()), parameters: names, initials, values: parameters, engineSource,
        periodicParameter: dimension === 2 ? radialGrowth(states, checked, parameters) : null,
        max: 100, steps: [0.012, -0.012, 0.006, -0.006] };
}

export function importNumerics(settings) {
    return { ...(settings.model === "planar" ? { NTST: 40, NCOL: 4 } : {}),
        PARMIN: settings.lower, PARMAX: settings.upper, DS: settings.step, DSMIN: 0.00001,
        DSMAX: 0.025, EPSL: 1e-8, EPSU: 1e-8, EPSS: 1e-7, NPR: settings.limit, MXBF: 0 };
}

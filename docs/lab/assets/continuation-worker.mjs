import { problem, failure } from "./diagnostics.mjs";
import createAuto from "./lab_auto.mjs";
import { firstCrossing } from "./continuation-crossing.mjs";
import { integrateTrial } from "./continuation-seed.mjs";
import { FLOQUET, VARIATIONAL, fields, variationFields, readFloquet } from "./continuation-floquet.mjs";
import { restart, validateRequest } from "./continuation-models.mjs";
import { isImported, importNumerics } from "./continuation-scalar.mjs";

self.onmessage = async ({ data }) => {
    try {
        const lesson = validateRequest(data);
        const response = await fetch(new URL("./lab_auto.wasm", import.meta.url));
        if (!response.ok) throw problem("engine_load", "Could not load the continuation engine.",
                "No se pudo cargar el motor de continuación.");
        const wasmBinary = await response.arrayBuffer();
        const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", wasmBinary));
        const engineSha256 = Array.from(digest, n => n.toString(16).padStart(2, "0")).join("");
        const engine = await createAuto({ wasmBinary, print() {}, printErr() {} });
        const apiVersion = engine._xppe_api_version?.();
        if (!Number.isInteger(apiVersion) || apiVersion < 36)
            throw problem("engine_version", "This laboratory requires continuation engine API 36 or newer. Reload the page.",
                "Este laboratorio necesita la API 36 o posterior del motor de continuación. Vuelve a cargar la página.");
        if (lesson.crossing && apiVersion < 37)
            throw problem("engine_version", "This crossing check requires API 37 or newer. Reload the page.",
                "Esta comprobación del cruce necesita la API 37 o posterior. Vuelve a cargar la página.");
        if (lesson.integration && apiVersion < 37)
            throw problem("engine_version", "This cycle lesson requires API 37 or newer. Reload the page.",
                "Esta práctica de ciclos necesita la API 37 o posterior. Vuelve a cargar la página.");
        const call = (name, type, types, args) => engine.ccall(name, type, types, args);
        const checked = (name, types, args) => {
            if (call(name, "number", types, args) !== 0) {
                const code = name === "xppe_equilibrium" ? "equilibrium" : name === "xppe_load" ? "load" : "continuation";
                const error = Error(call("xppe_error", "string", [], []) || name + " failed.");
                throw Object.assign(error, { code });
            }
        };
        const dimension = lesson.variables.length;
        // The largest qualified collocation mesh is 60 x 7, plus its closing row.
        // Leave room for Morris-Lecar's default mesh, and reject larger responses.
        const rowLimit = 1024;
        const buffer = engine._malloc(rowLimit * 8);
        if (!buffer) throw problem("memory", "Could not allocate the continuation buffer.",
                "No hay memoria para el cálculo de continuación.");
        const read = (address, count) => Array.from(engine.HEAPF64.subarray(address / 8, address / 8 + count));
        const file = "/" + data.model + ".ode";
        const imported = isImported(data.model);
        if (imported) engine.FS.writeFile(file, lesson.engineSource);
        const source = imported ? data.source : engine.FS.readFile(file, { encoding: "utf8" });
        engine.FS.mkdir("/run");
        engine.FS.chdir("/run");
        checked("xppe_load", ["string", "number", "number"], [file, 0, 0]);
        checked("xppe_auto_set_workdir", ["string"], ["/run"]);
        if (lesson.set) checked("xppe_apply_set", ["string"], [lesson.set]);
        for (const [name, value] of Object.entries(lesson.start ?? {}))
            checked("xppe_set_number", ["string", "number"], [name, value]);
        if (data.model === "saddle_node" && data.seed) checked("xppe_set_number", ["string", "number"], ["X", 0.4]);
        if (engine._xppe_count(0) !== dimension) throw problem("dimension", "Unexpected model dimension.",
                "La dimensión del modelo difiere de lo esperado.");
        const getValues = names => Object.fromEntries(names.map(name => {
            checked("xppe_get", ["string", "number"], [name, buffer]);
            return [name, read(buffer, 1)[0]];
        }));
        const parameterNames = Array.from({ length: engine._xppe_count(1) }, (_, i) =>
            call("xppe_name", "string", ["number", "number"], [1, i]));
        const parameters = getValues(parameterNames), initial = getValues(lesson.variables);
        let equilibrium = null, candidate;
        if (lesson.integration) {
            candidate = integrateTrial(engine, lesson, buffer, read, call, checked);
            if (candidate.refusal) {
                engine._free(buffer);
                self.postMessage({ ...candidate, apiVersion, engineSha256 });
                return;
            }
        } else {
            lesson.variables.forEach((name, i) => { engine.HEAPF64[buffer / 8 + i] = initial[name]; });
            const real = buffer + 8 * dimension, imaginary = real + 8 * dimension;
            checked("xppe_equilibrium", ["number", "number", "number"], [buffer, real, imaginary]);
            equilibrium = { state: read(buffer, dimension), real: read(real, dimension), imag: read(imaginary, dimension) };
            if (!Object.values(equilibrium).flat().every(Number.isFinite)) throw problem("newton", "Newton returned a nonfinite equilibrium or spectrum.",
                    "El equilibrio o el espectro de Newton contiene valores no finitos. Revisa las condiciones iniciales.");
            if (imported || lesson.start) {
                checked("xppe_rhs", ["number", "number", "number"], [0, buffer, real]);
                equilibrium.residual = Math.max(...read(real, dimension).map(Math.abs));
                if (imported && !(equilibrium.residual <= 1e-7)) throw problem("residual", "Newton residual exceeds 1e-7. Change the initial state.",
                    "El residuo de Newton supera 1e-7. Cambia el estado inicial.");
            }
        }
        const overrides = imported ? importNumerics(data) : lesson.numerics ?? {};
        for (const [key, value] of Object.entries(overrides))
            checked("xppe_auto_set", ["string", "number"], [key, value]);
        if (equilibrium) lesson.variables.forEach((name, i) =>
            checked("xppe_set_number", ["string", "number"], [name, equilibrium.state[i]]));
        checked("xppe_auto_parameters", ["string", "number"], [data.parameter, 0]);
        checked("xppe_auto_set", ["string", "number"], ["NMAX", data.limit]);
        if (data.step !== null) checked("xppe_auto_set", ["string", "number"], ["DS", data.step]);
        const numerics = {};
        const keys = ["NMAX", "NPR", "DS", "DSMIN", "DSMAX", "PARMIN", "PARMAX", "NTST", "NCOL", "EPSL", "EPSU", "EPSS", "MXBF"];
        for (const key of new Set([...keys, ...Object.keys(lesson.numerics ?? {})])) {
            checked("xppe_auto_get", ["string", "number"], [key, buffer]);
            numerics[key] = read(buffer, 1)[0];
        }
        const points = [];
        const terminations = [];
        function run(action) {
            const start = points.length;
            checked("xppe_auto_run", ["string"], [action]);
            const total = engine._xppe_auto_count();
            terminations.push({ action, reason: call("xppe_auto_termination", "string", [], []),
                points: total - start });
            if (total <= start || total - start > data.limit) throw problem("count", "AUTO returned an unexpected number of points.",
                "AUTO devolvió un número de puntos inesperado.");
            for (let i = start; i < total; ++i) {
                const p = JSON.parse(call("lab_auto_point", "string", ["number"], [i]));
                if (!p) throw problem("point", "Incomplete diagram point.", "Faltan datos de un punto del diagrama.");
                p.termination = call("xppe_auto_point_termination", "string", ["number"], [i]);
                p.nativeStability = call("xppe_auto_point_stability", "string", ["number"], [i]);
                for (const [field, kind] of [["high", 1], ["low", 2], ["real", 4], ["imag", 5]]) {
                    if (engine._xppe_auto_point_data(i, kind, buffer, dimension) !== dimension) throw problem("point", "Incomplete diagram point.",
                "Faltan datos de un punto del diagrama.");
                    p[field] = read(buffer, dimension);
                }
                if (p.periodic) {
                    const count = engine._xppe_auto_point_data(i, FLOQUET, buffer, fields.length);
                    if (count !== fields.length) throw problem("floquet", "Incomplete Floquet diagnostics.",
                        "Faltan datos del diagnóstico de Floquet.");
                    const measures = read(buffer, count);
                    const independent = engine._xppe_auto_point_data(i, VARIATIONAL, buffer, variationFields.length);
                    if (independent !== 0 && independent !== variationFields.length)
                        throw problem("variation", "Incomplete variational diagnostics.",
                            "Faltan datos de la comprobación variacional.");
                    p.floquet = readFloquet(measures, read(buffer, independent));
                }
                if (![p.parameter, p.period, ...p.high, ...p.low].every(Number.isFinite))
                    throw problem("coordinate", "AUTO returned a nonfinite diagram coordinate. Try a smaller continuation interval.",
                "AUTO devolvió una coordenada no finita. Reduce el intervalo de continuación.");
                // The initial steady sample has no AUTO spectral measurement.
                // Its independent Newton spectrum is included in equilibrium.
                if (candidate) {
                    // U0 is the corrected state used to check a complete return at this row's own parameter.
                    if (engine._xppe_auto_point_data(i, 0, buffer, dimension) !== dimension)
                        throw problem("point", "Missing orbit start.", "Falta el estado inicial de la órbita.");
                    p.start = read(buffer, dimension);
                    if (!p.start.every(Number.isFinite))
                        throw problem("point", "Nonfinite orbit start.", "La órbita empieza con valores no finitos.");
                    p.guess = i === 0;
                } else if (i === 0) {
                    p.real.fill(NaN);
                    p.imag.fill(NaN);
                    if ((equilibrium.residual ?? 0) <= 1e-7 &&
                        p.high.every((value, j) => Math.abs(value - equilibrium.state[j]) <= 1e-7))
                        p.newtonReal = equilibrium.real;
                }
                points.push(p);
            }
        }
        run(candidate ? "p" : "s");
        const replay = { ...data, hopf: 0, doubling: 0 };
        for (const [stage, action] of [["hopf", "p"], ["doubling", "d"]]) {
            if (!data[stage]) continue;
            const source = points.find(point => point.label === data[stage]);
            if (restart(source, points, replay, lesson) !== stage) throw problem("restart_label", "Selected restart is unavailable on this branch.",
                "El reinicio elegido no está disponible en esta rama.");
            checked("xppe_auto_grab", ["number"], [source.label]);
            run(action);
            replay[stage] = source.label;
        }
        const evidence = lesson.crossing ? {
            crossing: firstCrossing(engine, points, lesson.variables, data.parameter, buffer, read, call),
        } : {};
        const orbits = {};
        for (const point of points.filter(p => p.periodic && p.label && p.type !== "MX")) {
            checked("xppe_auto_orbit", ["number"], [point.label]);
            const rows = engine._xppe_rows();
            if (rows < 2 || rows > rowLimit) throw problem("mesh", "Orbit mesh is outside the lesson limits.",
                "La malla de la órbita excede los límites de la práctica.");
            const columns = [];
            for (let i = 0; i <= dimension; ++i) {
                if (engine._xppe_column(i, buffer, rows) !== rows) throw problem("mesh_data", "Incomplete orbit mesh.",
                "Faltan datos en la malla de la órbita.");
                const column = read(buffer, rows);
                if (!column.every(Number.isFinite)) throw problem("mesh_data", "Orbit mesh contains nonfinite values.",
                    "La malla de la órbita contiene valores no finitos.");
                columns.push(column);
            }
            orbits[point.label] = columns;
        }
        engine._free(buffer);
        self.postMessage({ points, orbits, source, equilibrium, numerics, initial, parameters, engineSha256,
            apiVersion, terminations, ...candidate, ...evidence });
    } catch (error) {
        self.postMessage(failure(error));
    }
};

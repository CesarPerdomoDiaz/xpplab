import createAuto from "./lab_auto.mjs";
import { restart, validateRequest } from "./continuation-models.mjs";

self.onmessage = async ({ data }) => {
    try {
        const lesson = validateRequest(data);
        const engine = await createAuto({ print() {}, printErr() {} });
        const call = (name, type, types, args) => engine.ccall(name, type, types, args);
        const checked = (name, types, args) => {
            if (call(name, "number", types, args) !== 0) throw Error(call("xppe_error", "string", [], []) || name + " failed.");
        };
        const dimension = lesson.variables.length;
        // The largest qualified collocation mesh is 40 x 4, plus its closing row.
        // Leave room for Morris-Lecar's default mesh, and reject larger responses.
        const rowLimit = 1024;
        const buffer = engine._malloc(rowLimit * 8);
        if (!buffer) throw Error("Could not allocate the continuation buffer.");
        const read = (address, count) => Array.from(engine.HEAPF64.subarray(address / 8, address / 8 + count));
        const source = engine.FS.readFile("/" + data.model + ".ode", { encoding: "utf8" });
        engine.FS.mkdir("/run");
        engine.FS.chdir("/run");
        checked("xppe_load", ["string", "number", "number"], ["/" + data.model + ".ode", 0, 0]);
        checked("xppe_auto_set_workdir", ["string"], ["/run"]);
        if (lesson.set) checked("xppe_apply_set", ["string"], [lesson.set]);
        if (data.seed) checked("xppe_set_number", ["string", "number"], ["X", 0.4]);
        if (engine._xppe_count(0) !== dimension) throw Error("Unexpected model dimension.");
        lesson.variables.forEach((name, i) => checked("xppe_get", ["string", "number"], [name, buffer + 8 * i]));
        const real = buffer + 8 * dimension, imaginary = real + 8 * dimension;
        checked("xppe_equilibrium", ["number", "number", "number"], [buffer, real, imaginary]);
        const equilibrium = { state: read(buffer, dimension), real: read(real, dimension), imag: read(imaginary, dimension) };
        lesson.variables.forEach((name, i) => checked("xppe_set_number", ["string", "number"], [name, equilibrium.state[i]]));
        checked("xppe_auto_parameters", ["string", "number"], [data.parameter, 0]);
        checked("xppe_auto_set", ["string", "number"], ["NMAX", data.limit]);
        if (data.step !== null) checked("xppe_auto_set", ["string", "number"], ["DS", data.step]);
        const numerics = {};
        for (const key of ["NMAX", "NPR", "DS", "DSMIN", "DSMAX", "PARMIN", "PARMAX", "NTST", "NCOL", "EPSL", "EPSU", "EPSS"]) {
            checked("xppe_auto_get", ["string", "number"], [key, buffer]);
            numerics[key] = read(buffer, 1)[0];
        }
        const points = [];
        function run(action) {
            const start = points.length;
            checked("xppe_auto_run", ["string"], [action]);
            const total = engine._xppe_auto_count();
            if (total <= start || total - start > data.limit) throw Error("AUTO returned an unexpected number of points.");
            for (let i = start; i < total; ++i) {
                const p = JSON.parse(call("lab_auto_point", "string", ["number"], [i]));
                for (const [field, kind] of [["high", 1], ["low", 2], ["real", 4], ["imag", 5]]) {
                    if (engine._xppe_auto_point_data(i, kind, buffer, dimension) !== dimension) throw Error("Incomplete diagram point.");
                    p[field] = read(buffer, dimension);
                }
                // The initial steady sample has no AUTO spectral measurement.
                // Its independent Newton spectrum is included in equilibrium.
                if (i === 0) {
                    p.real.fill(NaN);
                    p.imag.fill(NaN);
                    p.stable = equilibrium.real.every(re => re < 0) ? 1 : 0;
                }
                points.push(p);
            }
        }
        run("s");
        const replay = { ...data, hopf: 0, doubling: 0 };
        for (const [stage, action] of [["hopf", "p"], ["doubling", "d"]]) {
            if (!data[stage]) continue;
            const source = points.find(point => point.label === data[stage]);
            if (restart(source, points, replay) !== stage) throw Error("Selected restart is unavailable on this branch.");
            checked("xppe_auto_grab", ["number"], [source.label]);
            run(action);
            replay[stage] = source.label;
        }
        const orbits = {};
        for (const point of points.filter(p => p.periodic && p.label)) {
            checked("xppe_auto_orbit", ["number"], [point.label]);
            const rows = engine._xppe_rows();
            if (rows < 2 || rows > rowLimit) throw Error("Orbit mesh is outside the lesson limits.");
            const columns = [];
            for (let i = 0; i <= dimension; ++i) {
                if (engine._xppe_column(i, buffer, rows) !== rows) throw Error("Incomplete orbit mesh.");
                columns.push(read(buffer, rows));
            }
            orbits[point.label] = columns;
        }
        engine._free(buffer);
        self.postMessage({ points, orbits, source, equilibrium, numerics });
    } catch (error) {
        self.postMessage({ error: error.message || "Continuation failed." });
    }
};

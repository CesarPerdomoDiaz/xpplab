// Test-only client of the same WASM module and embedded torus model as
// the lesson. The coarse mesh is deliberately unavailable in the public UI.
self.onmessage = async ({ data: assets }) => {
    try {
        const { default: createAuto } = await import(new URL("lab_auto.mjs", assets));
        const { FLOQUET, VARIATIONAL, fields, variationFields, readFloquet, cycleIssues } =
            await import(new URL("continuation-floquet.mjs", assets));
        const { stability } = await import(new URL("continuation-plot.mjs", assets));
        const engine = await createAuto({ print() {}, printErr() {} });
        const call = (name, type, types, args) => engine.ccall(name, type, types, args);
        const checked = (name, types, args) => {
            if (call(name, "number", types, args) !== 0)
                throw Error(name + ": " + call("xppe_error", "string", [], []));
        };
        engine.FS.mkdir("/run");
        engine.FS.chdir("/run");
        checked("xppe_load", ["string", "number", "number"], ["/torus.ode", 0, 0]);
        checked("xppe_auto_set_workdir", ["string"], ["/run"]);
        checked("xppe_auto_parameters", ["string", "number"], ["a", 0]);
        const mesh = { NTST: 16, NCOL: 2 };
        const buffer = engine._malloc(8 * Math.max(fields.length, variationFields.length, 4));
        if (!buffer) throw Error("No diagnostic buffer");
        for (const [option, value] of Object.entries(mesh)) {
            checked("xppe_auto_set", ["string", "number"], [option, value]);
            checked("xppe_auto_get", ["string", "number"], [option, buffer]);
            if (engine.HEAPF64[buffer / 8] !== value) throw Error("Missed " + option);
        }
        const sample = i => JSON.parse(call("lab_auto_point", "string", ["number"], [i]));
        checked("xppe_auto_run", ["string"], ["s"]);
        const n = engine._xppe_auto_count();
        const hb = Array.from({ length: n }, (_, i) => sample(i)).find(p => p.type === "HB");
        if (!hb) throw Error("No Hopf crossing");
        checked("xppe_auto_grab", ["number"], [hb.label]);
        checked("xppe_auto_run", ["string"], ["p"]);
        const matches = [];
        for (let i = n; i < engine._xppe_auto_count(); ++i) {
            const p = sample(i);
            if (!p.periodic || Math.abs(p.parameter - .09189) >= .0001) continue;
            const read = (field, size) => {
                if (engine._xppe_auto_point_data(i, field, buffer, size) !== size)
                    throw Error("Missing torus measurement " + field);
                return Array.from(engine.HEAPF64.subarray(buffer / 8, buffer / 8 + size));
            };
            p.nativeStability = call("xppe_auto_point_stability", "string", ["number"], [i]);
            p.real = read(4, 4);
            p.imag = read(5, 4);
            p.floquet = readFloquet(read(FLOQUET, fields.length), read(VARIATIONAL, variationFields.length));
            matches.push({ ...p, checked: stability(p), issues: cycleIssues(p) });
        }
        engine._free(buffer);
        self.postMessage({ mesh, matches });
    } catch (error) {
        self.postMessage({ error: error.message });
    }
};

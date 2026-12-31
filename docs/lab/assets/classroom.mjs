// The lesson and the simulation editor share a small, bounded parameter grid.
// Neither a model expression nor a solver setting comes from the URL.
const zeta = { min: 0, max: 2, step: 0.05, initial: 0.25 };
const a = { min: -1, max: 1, step: 0.05, initial: 1 };
const start = { ...a, initial: 0.10 };
const time = { min: 0, max: 12, step: 0.25, initial: 4 };

export function controls(lesson) {
    if (lesson === "damping") return { zeta, time };
    if (lesson === "pitchfork") return { a, start, time };
    return null;
}

export function readSettings(lesson, query) {
    const values = {};
    for (const [name, field] of Object.entries(controls(lesson))) {
        const entries = query.getAll(name);
        if (!entries.length) {
            values[name] = field.initial;
            continue;
        }
        const raw = entries[0], number = Number(raw);
        if (entries.length !== 1 || !/^-?\d{1,2}(\.\d{1,2})?$/.test(raw) ||
            number < field.min || number > field.max ||
            Math.round(number * 100) % Math.round(field.step * 100)) return null;
        values[name] = number;
    }
    return values;
}

export function modelSource(lesson, values) {
    const lines = lesson === "damping"
        ? ["par zeta=" + values.zeta.toFixed(2), "x'=v", "v'=-x-2*zeta*v", "init x=1,v=0"]
        : ["par a=" + values.a.toFixed(2), "x'=a*x-x^3", "init x=" + values.start.toFixed(2)];
    return [...lines, "@ total=12,dt=0.015625,meth=rungekutta", "done", ""].join("\n");
}

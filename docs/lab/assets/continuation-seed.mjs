import { problem } from "./diagnostics.mjs";

// A fixed model, three trial trajectories and three collocation meshes.
// XPPAUT integrates and screens the very table that AUTO will read.
export function integrateTrial(engine, lesson, buffer, read, call, checked) {
    const options = lesson.integration;
    for (const [key, value] of Object.entries(options))
        checked("xppe_set_option", ["string", "string"], [key, String(value)]);
    const status = engine._xppe_run();
    const run = JSON.parse(call("xppe_run_diagnostics", "string", ["number"], [0]));
    const count = engine._xppe_rows();
    const expected = Math.round(options.total / options.dt) + 1;
    const complete = t => Number.isFinite(t) && Math.abs(t - options.total) <= 8 * 2 ** -23 * options.total;
    if (status !== 0 || run?.status !== "completed" || run.output_coordinate !== "time" ||
        run.method !== "rungekutta" || run.start_time !== 0 || run.trans !== 0 || run.dt !== options.dt || run.nout !== 1 ||
        count !== expected || count !== run.samples || count > 513 || !complete(run.requested_end_time) ||
        !complete(run.solver_time) || !complete(run.last_sample_time))
        throw problem("integration", "The integration did not cover the full trial. AUTO did not start.",
            "La integración no cubrió toda la trayectoria de prueba. AUTO no se inició.");
    const trace = [0, 1, 2].map(col => {
        if (engine._xppe_column(col, buffer, count) !== count)
            throw problem("trace", "Incomplete trajectory column.", "Falta una columna de la trayectoria.");
        const values = read(buffer, count);
        if (!values.every(Number.isFinite))
            throw problem("trace", "Nonfinite trial samples.", "Hay muestras no finitas en la prueba.");
        return values;
    });
    const trial = { options, run, start: trace.map(column => column[0]), end: trace.map(column => column.at(-1)) };
    if (trial.start[0] !== 0 || trial.start[1] !== Math.fround(lesson.start.X) || trial.start[2] !== lesson.start.Y ||
        trial.end[0] !== run.last_sample_time || !trace[0].every((t, i) => !i || t > trace[0][i - 1]))
        throw problem("trace", "The stored trial does not match the requested integration.",
            "La trayectoria guardada no coincide con la integración solicitada.");
    // A refusal leaves the whole trace available. Do not start AUTO and
    // do not manufacture a closure report from an unwritten output buffer.
    if (engine._xppe_auto_seed(buffer, 7) !== 0) {
        const message = call("xppe_error", "string", [], []);
        const refusal = message.includes("trajectory is stationary") ? "stationary" :
            message.includes("supply one nearly closed period") ? "open" : "other";
        return { trial, trace, refusal, error: message };
    }
    const [samples, period, time_error, closure, column, moving, imported] = read(buffer, 7);
    if (samples !== count || period !== trial.end[0] || !complete(period) ||
        !(closure >= 0 && closure <= .1) || !(time_error >= 0 && time_error <= 8 * 2 ** -23) ||
        ![1, 2].includes(column) || moving !== 2 || imported !== 0)
        throw problem("seed_report", "Inconsistent cycle measurements. AUTO did not start.",
            "Las medidas del ciclo son incoherentes. AUTO no se inició.");
    trial.seed = { samples, period, time_error, closure, variable: lesson.variables[column - 1],
        moving, imported: false };
    return { trial, trace };
}

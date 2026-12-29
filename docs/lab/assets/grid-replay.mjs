// Generate a self-contained, readable script only from reviewed experiments
// and measurements produced in this page. No uploaded code is interpolated.
export function pythonReplay({ study, cells }) {
    const n = cells.filter(c => c.status === "measured").length;
    if (!n || cells.slice(n).some(c => c.status !== "unrun")) throw Error("No replayable prefix.");
    const spec = axis => "(" + JSON.stringify(axis.name) + ", " + axis.values[0] + ", " +
        axis.values.at(-1) + ", " + axis.values.length + ")";
    const [x, y] = study.axes;
    return [
        "# XPP Lab browser map. Install a development version with xpplab.studies.run_grid.",
        "# This replays exactly the measured prefix. The JSON archive keeps every unrun cell.",
        "from xpplab.studies import read_grid, run_grid",
        "",
        "source = " + JSON.stringify(study.source),
        "values = " + JSON.stringify(cells.slice(0, n).map(c => c.value)),
        "x = " + spec(x),
        "y = " + spec(y),
        "total = " + study.total,
        "dt = " + study.dt,
        "run = run_grid(source, x, y, " + JSON.stringify(study.variable) + ", measure=" +
            JSON.stringify(study.measure) + ", transient=" + study.transient + ",",
        "               max_trials=len(values), workdir='xpplab-out')",
        "study = read_grid(run.path)",
        "expected_stop = 'completed' if len(values) == x[3] * y[3] else 'budget'",
        "if study.stop != expected_stop or study.completed != len(values):",
        "    raise RuntimeError(f'Unexpected coverage in {study.path}')",
        "for i, status in enumerate(study.status.flat):",
        "    if i >= len(values):",
        "        if status != 'unrun':",
        "            raise RuntimeError(f'Unexpected result at trial {i + 1}')",
        "        continue",
        "    info = study.record['diagnostics'][i]",
        "    if (status != 'measured' or study.values.flat[i] != values[i]",
        "            or info['status'] != 'completed' or info['method'] != 'rungekutta'",
        "            or info['start_time'] != 0 or info['dt'] != dt or info['nout'] != 1",
        "            or info['samples'] != total / dt + 1 or info['solver_time'] != total",
        "            or info['last_sample_time'] != total or info['requested_end_time'] != total):",
        "        raise RuntimeError(f'Native replay disagrees at trial {i + 1} in {study.path}')",
        "print(f'{study.stop} · {study.completed}/{study.values.size} measured')",
        "print(study.path)",
        "",
    ].join("\n");
}

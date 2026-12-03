// Trusted fixtures for the experimental native and WebAssembly AUTO probe.
const fixtures = {
    lecar: {parameter: "iapp", set: "hopf", dimension: 2},
    period_doubling: {parameter: "a", set: "-", dimension: 4, specialType: 7},
    torus: {parameter: "a", set: "-", dimension: 4, specialType: 8},
};

export function autoCase(name = "lecar") {
    if (!Object.hasOwn(fixtures, name)) throw new Error(`Unknown AUTO fixture: ${name}`);
    const fixture = fixtures[name];
    const args = [`${name}.ode`, fixture.parameter, fixture.set, "branch.dat", "branch.spectra"];
    const files = {diagram: "dat", spectra: "spectra"};
    if (name === "period_doubling") {
        args.push("--doubling", "branch.cycle");
        files.cycle = "cycle";
    }
    return {...fixture, name, args, files};
}

export function readDiagram(text) {
    const rows = text.trim().split("\n").map(line => line.trim().split(/\s+/).map(Number));
    if (!rows.every(row => row.length === 9 && row.every(Number.isFinite))) {
        throw new Error("A diagram contains an incomplete or nonfinite row");
    }
    return rows;
}

export function readSpectra(text, diagram, fixture) {
    const rows = text.trim().split("\n");
    if (rows.length !== diagram.length) throw new Error("Spectrum and diagram lengths differ");
    return rows.map((line, i) => {
        const [branch, point, ...components] = line.trim().split(/\s+/);
        if (+branch !== diagram[i][0] || +point !== diagram[i][1] || components.length !== 2 * fixture.dimension) {
            throw new Error(`Invalid spectrum for ${fixture.name} diagram row ${i + 1}`);
        }
        // AUTO stores each start before it computes a spectrum for that point.
        if (Math.abs(+point) === 1 && components.every(x => /^[-+]?nan$/i.test(x))) return null;
        const values = components.map(Number);
        if (Math.abs(+point) === 1 || !values.every(Number.isFinite)) {
            throw new Error(`Unexpected spectrum at branch ${branch}, point ${point}`);
        }
        return Array.from({length: fixture.dimension}, (_, j) => values.slice(2 * j, 2 * j + 2));
    });
}

export function checkContinuation(rows, fixture) {
    const periodic = rows.filter(([branch]) => branch < 0);
    if (fixture.name === "lecar") {
        if (periodic.length !== 2000 || rows.length !== 2049) throw new Error("Incomplete Morris–Lecar continuation");
    } else if (!periodic.some(([, , type, label]) => type % 10 === fixture.specialType && label > 0)) {
        throw new Error(`${fixture.name}: missing labelled bifurcation on the periodic branch`);
    }
    return {periodicRows: periodic.length, steadyRows: rows.length - periodic.length};
}

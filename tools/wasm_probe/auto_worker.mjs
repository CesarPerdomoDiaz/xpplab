import makeEngine from "./auto_probe.mjs";

self.onmessage = async () => {
    try {
        const model = await fetch("./lecar.ode");
        if (!model.ok) throw new Error(`Loading the model returned HTTP ${model.status}`);
        const log = [];
        const engine = await makeEngine({
            noInitialRun: true,
            print: line => log.push(line),
            printErr: line => log.push(line),
        });
        engine.FS.writeFile("/lecar.ode", new Uint8Array(await model.arrayBuffer()));
        const code = engine.callMain(["lecar.ode", "iapp", "hopf", "branch.dat", "branch.spectra"]);
        if (code) throw new Error(`AUTO exited with ${code}: ${log.slice(-5).join("\n")}`);
        self.postMessage({
            diagram: engine.FS.readFile("/branch.dat", {encoding: "utf8"}),
            spectra: engine.FS.readFile("/branch.spectra", {encoding: "utf8"}),
        });
    } catch (error) {
        self.postMessage({error: String(error.stack || error)});
    }
};

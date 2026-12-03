import makeEngine from "./auto_probe.mjs";

self.onmessage = async ({data: {args, files}}) => {
    try {
        const model = await fetch("./model.ode");
        if (!model.ok) throw new Error(`Loading the model returned HTTP ${model.status}`);
        const log = [];
        const engine = await makeEngine({
            noInitialRun: true,
            print: line => log.push(line),
            printErr: line => log.push(line),
        });
        engine.FS.writeFile(args[0], new Uint8Array(await model.arrayBuffer()));
        const code = engine.callMain(args);
        if (code) throw new Error(`AUTO exited with ${code}: ${log.slice(-5).join("\n")}`);
        const output = {};
        for (const [field, extension] of Object.entries(files)) {
            output[field] = engine.FS.readFile(`branch.${extension}`, {encoding: "utf8"});
        }
        self.postMessage(output);
    } catch (error) {
        self.postMessage({error: String(error.stack || error)});
    }
};

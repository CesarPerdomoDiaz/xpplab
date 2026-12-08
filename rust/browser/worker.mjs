import { simulate } from "./engine.mjs";

self.onmessage = async ({ data }) => {
    try {
        const reply = await fetch("./xpplab_web.wasm");
        if (!reply.ok) throw Error(`Could not load the Rust module (HTTP ${reply.status}).`);
        const { instance } = await WebAssembly.instantiate(await reply.arrayBuffer(), {});
        const start = performance.now();
        const result = simulate(instance.exports, data.source, data.dt, data.steps, data);
        self.postMessage({ ...result, computationMs: performance.now() - start });
    } catch (error) {
        self.postMessage({ error: error.message || String(error) });
    }
};

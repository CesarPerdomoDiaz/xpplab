import { simulate } from "./engine.mjs";

self.onmessage = async ({ data }) => {
    try {
        const reply = await fetch("./xpplab_web.wasm");
        if (!reply.ok) throw Error(`Could not load the Rust module (HTTP ${reply.status}).`);
        const { instance } = await WebAssembly.instantiate(await reply.arrayBuffer(), {});
        self.postMessage(simulate(instance.exports, data.source, data.dt, data.steps));
    } catch (error) {
        self.postMessage({ error: error.message || String(error) });
    }
};

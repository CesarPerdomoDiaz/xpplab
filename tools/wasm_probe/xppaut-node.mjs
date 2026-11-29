import fs from "node:fs";
import path from "node:path";
import makeEngine from "./xppaut_node.mjs";

const args = process.argv.slice(2);
const [model, silent, outfile, output] = args;
const localName = value => value && value === path.basename(value) && value !== "." && value !== "..";
if (args.length !== 4 || !localName(model) || silent !== "-silent" ||
    outfile !== "-outfile" || !localName(output) || model === output) {
    console.error("Usage: xppaut-node MODEL -silent -outfile OUTPUT (local names)");
    process.exit(2);
}

const engine = await makeEngine({ noInitialRun: true });
const vfs = engine.FS;
vfs.mkdir("/fixture");
vfs.chdir("/fixture");

function copyFixture(directory, destination) {
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
        if (entry.name === ".xpprc") continue;
        const source = path.join(directory, entry.name);
        const target = `${destination}/${entry.name}`;
        if (entry.isDirectory()) {
            vfs.mkdir(target);
            copyFixture(source, target);
        } else if (entry.isFile() && target !== `./${output}`) {
            vfs.writeFile(target, fs.readFileSync(source));
        }
    }
}

copyFixture(process.cwd(), ".");
const status = engine.callMain(args);
if (vfs.analyzePath(output).exists) {
    fs.writeFileSync(output, vfs.readFile(output), { flag: "wx" });
}
process.exitCode = status ?? 0;

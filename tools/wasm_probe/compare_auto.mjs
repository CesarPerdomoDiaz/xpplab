import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [native, moduleFile, model, report] = process.argv.slice(2).map(path => resolve(path));
if (!report) throw Error('usage: compare_auto.mjs NATIVE MODULE MODEL REPORT');
const work = await mkdtemp(join(tmpdir(), 'xpplab-wasm-auto-'));

function readDiagram(text) {
  return text.trim().split('\n').map(line => line.trim().split(/\s+/).map(Number));
}

try {
  const lecar = await readFile(model);
  await writeFile(join(work, 'lecar.ode'), lecar);
  const startNative = performance.now();
  const nativeLog = execFileSync(native, ['lecar.ode', 'iapp', 'hopf', 'native.dat'], {
    cwd: work, encoding: 'utf8', timeout: 15000,
  });
  const nativeMs = performance.now() - startNative;
  const { default: makeEngine } = await import(pathToFileURL(moduleFile));
  const wasmFile = join(dirname(moduleFile), 'auto_probe.wasm');
  const messages = [];
  const engine = await makeEngine({
    wasmBinary: await readFile(wasmFile),
    noInitialRun: true,
    print: text => messages.push(text),
    printErr: text => messages.push(text),
  });
  engine.FS.writeFile('/lecar.ode', lecar);
  const startWasm = performance.now();
  const code = engine.callMain(['lecar.ode', 'iapp', 'hopf', 'wasm.dat']);
  const wasmMs = performance.now() - startWasm;

  const a = readDiagram(await readFile(join(work, 'native.dat'), 'utf8'));
  const b = readDiagram(engine.FS.readFile('/wasm.dat', { encoding: 'utf8' }));
  const fields = a.length === b.length && a.every((row, n) =>
    row.length === 9 && b[n].length === row.length &&
    row.slice(0, 4).every((value, k) => value === b[n][k]));
  const finite = [a, b].every(diagram => diagram.every(row => row.every(Number.isFinite)));
  const periodic = [a, b].map(diagram => diagram.filter(row => row[0] < 0).length);
  const maxScaledDelta = fields && finite ? Math.max(...a.map((row, n) =>
    Math.max(...row.slice(4).map((value, k) => {
      const other = b[n][k + 4];
      return Math.abs(value - other) / Math.max(1, Math.abs(value), Math.abs(other));
    })))) : null;
  const result = {
    nativeRows: a.length,
    wasmRows: b.length,
    nativePeriodicRows: periodic[0],
    wasmPeriodicRows: periodic[1],
    pointTypesAndLabelsAgree: fields,
    finite,
    maxScaledDelta,
    nativeMs,
    wasmMs,
    wasmBytes: (await stat(wasmFile)).size,
    wasmLinearMemoryBytes: engine.HEAPU8.buffer.byteLength,
    nativeLog,
    wasmLog: messages.join('\n'),
  };
  await writeFile(report, JSON.stringify(result, null, 2) + '\n');
  const { nativeLog: _nativeLog, wasmLog: _wasmLog, ...summary } = result;
  console.log(JSON.stringify(summary, null, 2));
  if ((code ?? 0) !== 0 || !finite || !periodic.every(count => count > 0)) process.exitCode = 1;
} finally {
  await rm(work, { recursive: true, force: true });
}

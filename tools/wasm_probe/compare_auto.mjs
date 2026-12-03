import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { autoCase, checkContinuation, readDiagram, readSpectra } from './auto_cases.mjs';

const [native, moduleFile, model, report] = process.argv.slice(2, 6).map(path => resolve(path));
if (!report) throw Error('usage: compare_auto.mjs NATIVE MODULE MODEL REPORT [lecar|period_doubling|torus]');
const fixture = autoCase(process.argv[6]);
await mkdir(dirname(report), {recursive: true});
const work = await mkdtemp(join(tmpdir(), 'xpplab-wasm-auto-'));

// Compare the native and WebAssembly paths in continuation order. A different
// label number, a different stability flag, and a different orbit are distinct.
function compareBranch(native, wasm) {
  const disagreements = {};
  const maxScaledDelta = { parameter: 0, norm: 0, maximum: 0, minimum: 0, period: 0 };
  const samples = Math.min(native.length, wasm.length);
  for (let i = 0; i < samples; i++) {
    const a = native[i], b = wasm[i];
    const differences = { branch: a[0] !== b[0], point: Math.abs(a[1]) !== Math.abs(b[1]),
      stable: (a[1] < 0) !== (b[1] < 0), type: a[2] !== b[2], label: a[3] !== b[3] };
    for (const [field, different] of Object.entries(differences)) {
      if (!different) continue;
      const item = disagreements[field] ??= { count: 0, firstOrdinal: i + 1, native: a, wasm: b };
      item.count++;
    }
    for (const [j, field] of Object.keys(maxScaledDelta).entries()) {
      const x = a[j + 4], y = b[j + 4];
      maxScaledDelta[field] = Math.max(maxScaledDelta[field], Math.abs(x - y) / Math.max(1, Math.abs(x), Math.abs(y)));
    }
  }
  return { nativeRows: native.length, wasmRows: wasm.length, comparedRows: samples,
    disagreements, maxScaledDelta };
}

try {
  const source = await readFile(model);
  await writeFile(join(work, fixture.args[0]), source);
  const startNative = performance.now();
  const nativeLog = execFileSync(native, fixture.args, {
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
  engine.FS.writeFile(fixture.args[0], source);
  const startWasm = performance.now();
  const code = engine.callMain(fixture.args);
  const wasmMs = performance.now() - startWasm;
  if (code) throw Error(`AUTO WebAssembly exited with ${code}: ${messages.slice(-5).join('\n')}`);

  const nativeOutput = {}, wasmOutput = {};
  for (const [field, extension] of Object.entries(fixture.files)) {
    const file = `branch.${extension}`;
    nativeOutput[field] = await readFile(join(work, file), 'utf8');
    wasmOutput[field] = engine.FS.readFile(file, {encoding: 'utf8'});
    await writeFile(join(dirname(report), `auto-native.${extension}`), nativeOutput[field]);
    await writeFile(join(dirname(report), `auto-wasm.${extension}`), wasmOutput[field]);
  }
  const a = readDiagram(nativeOutput.diagram), b = readDiagram(wasmOutput.diagram);
  const branch = (rows, periodic) => rows.filter(row => (row[0] < 0) === periodic);
  const periodicComparison = compareBranch(branch(a, true), branch(b, true));
  const nativeModes = readSpectra(nativeOutput.spectra, a, fixture);
  const wasmModes = readSpectra(wasmOutput.spectra, b, fixture);
  const difference = periodicComparison.disagreements.stable;
  if (difference) {
    difference.nativeMultipliers = nativeModes[a.indexOf(difference.native)];
    difference.wasmMultipliers = wasmModes[b.indexOf(difference.wasm)];
  }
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
    fixture: fixture.name,
    modelSha256: createHash('sha256').update(source).digest('hex'),
    nativeRows: a.length,
    wasmRows: b.length,
    nativePeriodicRows: periodic[0],
    wasmPeriodicRows: periodic[1],
    pointTypesAndLabelsAgree: fields,
    finite,
    maxScaledDelta,
    nativeMs,
    equilibriumComparison: compareBranch(branch(a, false), branch(b, false)),
    periodicComparison,
    wasmMs,
    wasmBytes: (await stat(wasmFile)).size,
    wasmLinearMemoryBytes: engine.HEAPU8.buffer.byteLength,
    nativeLog,
    wasmLog: messages.join('\n'),
  };
  await writeFile(report, JSON.stringify(result, null, 2) + '\n');
  const { nativeLog: _nativeLog, wasmLog: _wasmLog, ...summary } = result;
  console.log(JSON.stringify(summary, null, 2));
  checkContinuation(a, fixture);
  checkContinuation(b, fixture);
} finally {
  await rm(work, { recursive: true, force: true });
}

import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [native, moduleFile, model, report] = process.argv.slice(2).map(path => resolve(path));
if (!report) throw Error('usage: compare_auto.mjs NATIVE MODULE MODEL REPORT');
const work = await mkdtemp(join(tmpdir(), 'xpplab-wasm-auto-'));

function readDiagram(text) {
  const rows = text.trim().split('\n').map(line => line.trim().split(/\s+/).map(Number));
  if (!rows.every(row => row.length === 9 && row.every(Number.isFinite))) {
    throw Error('A diagram contains an incomplete or nonfinite row');
  }
  return rows;
}

function readSpectra(text, diagram) {
  const rows = text.trim().split('\n');
  if (rows.length !== diagram.length) throw Error('Spectrum and diagram lengths differ');
  return rows.map((line, i) => {
    const [branch, point, ...components] = line.trim().split(/\s+/);
    if (+branch !== diagram[i][0] || +point !== diagram[i][1] || components.length !== 4) {
      throw Error(`Invalid spectrum for Morris–Lecar diagram row ${i + 1}`);
    }
    // AUTO stores each start before it computes a spectrum for that point.
    if (Math.abs(+point) === 1 && components.every(x => /^[-+]?nan$/i.test(x))) return null;
    const values = components.map(Number);
    if (Math.abs(+point) === 1 || !values.every(Number.isFinite)) {
      throw Error(`Unexpected spectrum at branch ${branch}, point ${point}`);
    }
    return [[values[0], values[1]], [values[2], values[3]]];
  });
}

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
  const lecar = await readFile(model);
  await writeFile(join(work, 'lecar.ode'), lecar);
  const startNative = performance.now();
  const nativeLog = execFileSync(native, ['lecar.ode', 'iapp', 'hopf', 'native.dat', 'native.spectra'], {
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
  const code = engine.callMain(['lecar.ode', 'iapp', 'hopf', 'wasm.dat', 'wasm.spectra']);
  const wasmMs = performance.now() - startWasm;

  const nativeText = await readFile(join(work, 'native.dat'), 'utf8');
  const wasmText = engine.FS.readFile('/wasm.dat', { encoding: 'utf8' });
  await writeFile(join(dirname(report), 'auto-native.dat'), nativeText);
  await writeFile(join(dirname(report), 'auto-wasm.dat'), wasmText);
  const a = readDiagram(nativeText), b = readDiagram(wasmText);
  const branch = (rows, periodic) => rows.filter(row => (row[0] < 0) === periodic);
  const periodicComparison = compareBranch(branch(a, true), branch(b, true));
  const nativeSpectra = await readFile(join(work, 'native.spectra'), 'utf8');
  const wasmSpectra = engine.FS.readFile('/wasm.spectra', { encoding: 'utf8' });
  await writeFile(join(dirname(report), 'auto-native.spectra'), nativeSpectra);
  await writeFile(join(dirname(report), 'auto-wasm.spectra'), wasmSpectra);
  const nativeModes = readSpectra(nativeSpectra, a);
  const wasmModes = readSpectra(wasmSpectra, b);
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
  if ((code ?? 0) !== 0 || !finite || !periodic.every(count => count === 2000) ||
      a.length !== 2049 || b.length !== 2049) throw Error('Incomplete Morris–Lecar continuation');
} finally {
  await rm(work, { recursive: true, force: true });
}

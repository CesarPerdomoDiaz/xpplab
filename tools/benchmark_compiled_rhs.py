"""Qualify the optional, process-local compiled RHS experiment on generated models."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmark_engine import generate


FLAGS = ("-std=c99", "-dynamiclib" if platform.system() == "Darwin" else "-shared",
         "-fPIC", "-O2", "-fno-fast-math", "-ffp-contract=off", "-fno-builtin")
CASES = [(workload, n) for workload in ("diffusion", "rational") for n in (10, 100, 1000)]
CASES += [("forced-oscillators", 100), ("forced-oscillators", 1000),
          ("reaction-diffusion", 100), ("advection", 100), ("user-function", 100)]


def fixture(workload, count):
    if workload == "zero-denominator":
        return "par gain=8\nu0'=gain*2.23e-15/(u0-u0)\ninit u0=0\n@ total=1,dt=.01,meth=rungekutta\ndone\n"
    if workload == "unsupported-tanh":
        return "par gain=8\nu0'=sin(t)-gain*tanh(u0)\ninit u0=.1\n@ total=1,dt=.01,meth=rungekutta\ndone\n"
    if workload == "forced-oscillators":
        ring = generate("ring-rk4", count).replace("+0.6*(", "+.075*gain*(")
        lines = [line + "+.02*cos(t)" if "'=" in line else line for line in ring.splitlines()]
        return "par gain=8\n" + "\n".join(lines) + "\n"
    if workload in {"advection", "reaction-diffusion"}:
        lines = ["par gain=8"]
        sites = count if workload == "advection" else count // 2
        for i in range(sites):
            left, right = (i-1) % sites, (i+1) % sites
            if workload == "advection":
                lines.extend((f"u{i}'=-.1*gain*(u{i}-u{left})", f"init u{i}={int(i < sites//3)}"))
            else:
                # Gray-Scott reaction with centered periodic diffusion at unit grid spacing.
                lines += [f"u{i}'=.02*gain*(u{left}-2*u{i}+u{right})-u{i}*v{i}*v{i}+.035*(1-u{i})",
                          f"v{i}'=.01*gain*(v{left}-2*v{i}+v{right})+u{i}*v{i}*v{i}-.097*v{i}",
                          f"init u{i}={.8 if i < sites//3 else 1},v{i}={.2 if i < sites//3 else 0}"]
        return "\n".join([*lines, "@ total=6,dt=.02,meth=rungekutta", "done", ""])
    if workload not in {"diffusion", "rational", "user-function"}:
        raise ValueError(f"unknown benchmark workload {workload}")
    source = generate("chain-rk4", count).replace("=8*(", "=gain*(")
    if workload == "user-function":
        source = "decay(q)=q/(1+q*q)+.01*exp(-q*q)\n" + source
    for i in range(count):
        term = f"-0.3*u{i}\n"
        if workload == "rational":
            source = source.replace(term, f"-0.3*u{i}/(1+u{i}*u{i})+0.05*t/(1+t)\n")
        elif workload == "user-function":
            source = source.replace(term, f"-.3*decay(u{i})+.02*sin(t)\n")
    return "par gain=8\n" + source


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_json(args, work):
    return json.loads(subprocess.check_output(args, cwd=work, text=True))


@dataclass
class Build:
    key: str
    library: Path | None = None
    reason: str = ""
    reused: bool = False
    emit_s: float = 0
    compiler_s: float = 0


class KernelCache:
    """Only reuse binaries built in this session's private temporary directory."""

    def __init__(self, work, probe, compiler, flags=FLAGS):
        self.work = work
        self.probe = probe
        self.requested_compiler = compiler
        self.flags = flags
        self.entries = {}
        self.identity = {}

    def prepare(self, model):
        tool = shutil.which(self.requested_compiler)
        current = {"probe_sha256": digest(self.probe), "platform": platform.system(),
                   "machine": platform.machine(), "flags": self.flags, "compiler": tool}
        if tool:
            try:
                current["compiler_sha256"] = digest(Path(tool))
                for field, argument in (("version", "--version"), ("target", "-dumpmachine")):
                    if (current["compiler_sha256"] == self.identity.get("compiler_sha256")
                            and tool == self.identity.get("compiler") and field in self.identity):
                        current[field] = self.identity[field]
                    else:
                        answer = subprocess.run([tool, argument], check=True, capture_output=True,
                                                text=True, timeout=15).stdout.splitlines()
                        if not answer:
                            raise ValueError("compiler did not identify itself")
                        current[field] = answer[0]
            except (OSError, ValueError, subprocess.SubprocessError):
                tool = None
        self.compiler = tool
        self.identity = current
        payload = json.dumps(current, sort_keys=True).encode() + b"\0" + model.read_bytes()
        result = Build(sha256(payload).hexdigest())
        if not self.compiler:
            result.reason = "system compiler unavailable"
            return result
        if result.key in self.entries:
            path, expected = self.entries[result.key]
            if not path.is_file() or digest(path) != expected:
                result.reason = "locally generated artifact digest mismatch"
                return result
            result.library, result.reused = path, True
            return result
        start = perf_counter()
        emitted = subprocess.run([self.probe, "emit", model], cwd=self.work, capture_output=True)
        result.emit_s = perf_counter() - start
        if emitted.returncode:
            result.reason = emitted.stderr.decode(errors="replace").strip()
            return result
        source = self.work / (result.key + ".c")
        source.write_bytes(emitted.stdout)
        suffix = {"Windows": ".dll", "Darwin": ".dylib"}.get(platform.system(), ".so")
        output = self.work / (result.key + suffix)
        start = perf_counter()
        try:
            built = subprocess.run([self.compiler, *self.flags, source, "-o", output, "-lm"],
                                   cwd=self.work, capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            built = None
        result.compiler_s = perf_counter() - start
        if built is None or built.returncode:
            result.reason = "system compiler rejected the generated kernel"
            return result
        self.entries[result.key] = output, digest(output)
        result.library = output
        return result


def fallback(cache, model, build, label):
    reference, selected = (cache.work / (label + suffix) for suffix in ("-reference.bin", "-selected.bin"))
    expected = read_json([cache.probe, "reference", model, reference], cache.work)
    observed = read_json([cache.probe, "reference", model, selected], cache.work)
    if observed != expected or observed["compiled_calls"] or selected.read_bytes() != reference.read_bytes():
        raise RuntimeError(f"{label} fallback changed the reference trajectory")
    return {**observed, "backend": "interpreter", "reason": build.reason,
            "trace_sha256": digest(reference), "key": build.key}


def measure(cache, count, workload):
    model = cache.work / f"{workload}-{count}.ode"
    model.write_text(fixture(workload, count), encoding="ascii")
    build = cache.prepare(model)
    if not build.library:
        return {"workload": workload, **fallback(cache, model, build, f"{workload}-{count}")}
    try:
        runs = [read_json([cache.probe, "measure", model, build.library], cache.work) for _ in range(3)]
    except subprocess.CalledProcessError:
        build.reason = "kernel failed numerical qualification"
        return {"workload": workload, **fallback(cache, model, build, f"{workload}-{count}")}
    metrics = {name: median(run[name] for run in runs) for name in runs[0]}
    saved = metrics["interpreter_run_s"] - metrics["compiled_run_s"]
    setup = build.emit_s + build.compiler_s + metrics["kernel_load_s"]
    for mode, extra in (("interpreter", []), ("compiled", [build.library])):
        samples = [read_json([cache.probe, "memory", model, *extra], cache.work) for _ in range(3)]
        if any(sample["rows"] != metrics["rows"] for sample in samples):
            raise RuntimeError(f"{mode} memory run stored a different number of rows")
        metrics[f"{mode}_peak_kib"] = median(sample["peak_kib"] for sample in samples)
    return {**metrics, "workload": workload, "backend": "compiled", "key": build.key,
            "emit_s": build.emit_s, "compiler_s": build.compiler_s, "setup_s": setup,
            "kernel_bytes": build.library.stat().st_size, "kernel_sha256": digest(build.library),
            "break_even_runs": setup / saved if saved > 0 else None,
            "break_even_complete_runs": ceil(setup / saved) if saved > 0 else None}


def qualify_cache_and_fallback(cache):
    model = cache.work / "selection.ode"
    model.write_text(fixture("diffusion", 12), encoding="ascii")
    cold, warm = cache.prepare(model), cache.prepare(model)
    if not cold.library:
        return {"available": False, "reason": cold.reason}
    if not warm.reused or warm.library != cold.library:
        raise RuntimeError("unchanged model did not reuse the session kernel")
    fits = [read_json([cache.probe, "identify", model, warm.library], cache.work) for _ in range(3)]
    if not all(run["mean_squared_errors"] == fits[0]["mean_squared_errors"] for run in fits):
        raise RuntimeError("the identification objective was not repeatable")
    fit = {**fits[0], **{name: median(run[name] for run in fits)
                         for name in ("interpreter_s", "compiled_s")}}
    original = model.read_text(encoding="ascii")
    model.write_text(original.replace("par gain=8", "par gain=6"), encoding="ascii")
    changed = cache.prepare(model)
    if changed.key == cold.key or changed.reused or not changed.library:
        raise RuntimeError("a changed declaration reused an old artifact")
    model.write_text(original.replace("-0.3*u0", "-0.2*u0"), encoding="ascii")
    edited = cache.prepare(model)
    if edited.key in (cold.key, changed.key) or edited.reused or not edited.library:
        raise RuntimeError("a changed equation reused an old artifact")
    model.write_text(original, encoding="ascii")
    less_optimized = KernelCache(cache.work, cache.probe, cache.compiler,
                                 tuple("-O1" if flag == "-O2" else flag for flag in FLAGS))
    alternate = less_optimized.prepare(model)
    if not alternate.library or alternate.key == cold.key:
        raise RuntimeError("a changed compiler option reused an old artifact")
    missing = KernelCache(cache.work, cache.probe, str(cache.work / "absent-compiler"))
    failed = KernelCache(cache.work, cache.probe, cache.compiler, (*FLAGS, "-funknown-xpplab-flag"))
    refusals = {}
    for label, selection in (("compiler-missing", missing), ("compile-failed", failed)):
        build = selection.prepare(model)
        if build.library or not build.reason:
            raise RuntimeError(f"{label} was not refused")
        refusals[label] = fallback(selection, model, build, label)
    warm.library.write_bytes(b"invalidated local benchmark output")
    damaged = cache.prepare(model)
    if damaged.library or "digest" not in damaged.reason:
        raise RuntimeError("damaged session artifact was accepted")
    refusals["cache-damage"] = fallback(cache, model, damaged, "cache-damage")
    model.write_text(fixture("unsupported-tanh", 1), encoding="ascii")
    unsupported = cache.prepare(model)
    if unsupported.library or "subset" not in unsupported.reason:
        raise RuntimeError("unsupported operation entered the compiler")
    refusals["unsupported-opcode"] = fallback(cache, model, unsupported, "unsupported-opcode")
    model.write_text("par gain=8\npair(q,r)=q-r\nu0'=pair(sin(t),u0)\ninit u0=.1\n"
                     "@ total=1,dt=.01,meth=rungekutta\ndone\n", encoding="ascii")
    multiarg = cache.prepare(model)
    if multiarg.library or "single-argument" not in multiarg.reason:
        raise RuntimeError("an unsupported user-function signature entered the compiler")
    refusals["multiargument-function"] = fallback(cache, model, multiarg, "multiargument-function")
    model.write_text(original.replace("done", "aux hidden=u0\ndone"), encoding="ascii")
    if subprocess.run([cache.probe, "emit", model], cwd=cache.work, capture_output=True).returncode == 0:
        raise RuntimeError("model with additional RHS work entered the compiled path")
    return {"available": True, "cold_key": cold.key, "warm_key": warm.key,
            "changed_parameter_source_key": changed.key, "changed_equation_key": edited.key,
            "changed_compiler_flags_key": alternate.key, "identification": fit, "fallbacks": refusals}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--require-compiled", action="store_true", help="fail if an expected fixture falls back")
    options = parser.parse_args()
    with TemporaryDirectory(prefix="xpplab-rhs-") as work:
        cache = KernelCache(Path(work), options.probe.resolve(), options.compiler)
        rows = [measure(cache, count, workload) for workload, count in CASES]
        zero = measure(cache, 1, "zero-denominator")
        result = {"compiler": cache.identity.get("version"), "platform": platform.system(),
                  "build_identity": cache.identity, "measurements": rows, "division_by_zero": zero,
                  "numerical_check": "bit-identical 202 sampled RHS vectors, RHS at saved states, all stored columns",
                  "selection": qualify_cache_and_fallback(cache),
                  "10000_states": "outside the bundled XPPAUT build's 5000-state limit"}
        report = json.dumps(result, indent=2) + "\n"
        if options.report:
            options.report.write_text(report, encoding="utf-8")
        print(report, end="")
        if options.require_compiled and (not result["selection"]["available"] or
                                         any(row["backend"] != "compiled" for row in [*rows, zero])):
            raise SystemExit("Expected compiled qualification is incomplete; see the report.")


if __name__ == "__main__":
    main()

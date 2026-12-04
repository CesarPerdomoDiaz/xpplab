"""Experimental checked parameter sweeps with the native compiled-RHS probe."""
import argparse
from array import array
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from benchmark_compiled_rhs import KernelCache, digest


NAME = r"[a-z][a-z0-9_]{0,7}"
NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
TOKEN = re.compile(rf"{NUMBER}|{NAME}|[()+*/^-]")
FUNCTIONS = {"sin", "cos", "exp", "tanh"}


def check_expression(expression, symbols):
    """Check operand and operator positions without changing XPPAUT's evaluation order."""
    operand_needed, function_pending, depth = True, False, 0
    tokens = re.compile(rf"\s+|{TOKEN.pattern}|.")
    for token in tokens.findall(expression):
        if token.isspace():
            continue
        if function_pending and token != "(":
            raise ValueError("a function name needs a parenthesized argument")
        if operand_needed and token in {"+", "-"}:
            continue
        if operand_needed and token == "(":
            depth += 1
            function_pending = False
        elif operand_needed and token in FUNCTIONS:
            function_pending = True
        elif operand_needed and (token in symbols or re.fullmatch(NUMBER, token)):
            if token not in symbols and not math.isfinite(float(token)):
                raise ValueError("nonfinite numeric literal in expression")
            operand_needed = False
        elif not operand_needed and token == ")" and depth:
            depth -= 1
        elif not operand_needed and token in {"+", "-", "*", "/", "^"}:
            operand_needed = True
        else:
            raise ValueError(f"unexpected expression token {token!r}")
    if operand_needed or depth or function_pending:
        raise ValueError("incomplete or unbalanced expression")


def checked_model(raw, parameter):
    """Admit scalar arithmetic expressions and literal controls before engine loading."""
    if len(raw) > 32768:
        raise ValueError("model exceeds 32 KiB")
    states, equations, parameters, initial, options = [], [], {}, {}, {}
    numerical_source = []
    ended = False
    for line in raw.decode("ascii").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if len(line) > 200 or ended:
            raise ValueError("oversized declaration or content after done")
        if line.startswith("@") and all(re.fullmatch(
            rf"\s*(?:(?:xp|yp)\s*=\s*{NAME}|(?:xlo|xhi|ylo|yhi)\s*=\s*[+-]?{NUMBER})\s*",
            field) for field in line[1:].split(",")):
            continue
        numerical_source.append(line)
        if line == "done":
            ended = True
            continue
        derivative = re.fullmatch(rf"({NAME})'\s*=\s*(.+)", line)
        if derivative:
            states.append(derivative[1])
            equations.append(derivative[2])
            continue
        declaration = re.fullmatch(r"(par\s+|init\s+|@\s*)(.+)", line)
        if not declaration:
            raise ValueError("expected par, init, derivative, RK4 settings or done")
        kind = declaration[1].strip()
        fields = {"par": parameters, "init": initial, "@": options}[kind]
        for field in declaration[2].split(","):
            item = re.fullmatch(rf"\s*({NAME})\s*=\s*([+-]?{NUMBER}|rungekutta)\s*", field)
            if not item or item[1] in fields:
                raise ValueError("expected a unique field with a literal value")
            name, literal = item.groups()
            if literal == "rungekutta":
                if kind != "@" or name != "meth":
                    raise ValueError("the method literal belongs in @ meth")
                fields[name] = literal
            else:
                fields[name] = float(literal)
                if not math.isfinite(fields[name]):
                    raise ValueError("nonfinite model constant")
    symbols = states + list(parameters)
    if (not ended or not 1 <= len(states) <= 32 or len(parameters) > 32
            or len(set(symbols)) != len(symbols) or set(symbols) & (FUNCTIONS | {"t"})
            or set(initial) != set(states) or parameter not in parameters):
        raise ValueError("expected distinct states and parameters, an IC per state and a declared sweep parameter")
    if (set(options) != {"meth", "dt", "total"} or options["meth"] != "rungekutta"
            or options["dt"] <= 0 or options["total"] <= 0):
        raise ValueError("give positive total and dt, and meth=rungekutta")
    steps = options["total"] / options["dt"]
    if not 1 <= steps <= 8000 or abs(steps - round(steps)) > 1e-8:
        raise ValueError("expected an integral 1–8000 RK4 steps")
    for expression in equations:
        check_expression(expression, set(symbols) | {"t"})
    return states, options, "\n".join(numerical_source) + "\n"


def sweep(model, parameter, values, probe, compiler, output):
    with model.open("rb") as stream:
        raw = stream.read(32769)
    states, settings, numerical_source = checked_model(raw, parameter)
    if not 1 <= len(values) <= 64 or not all(math.isfinite(value) for value in values):
        raise ValueError("provide between 1 and 64 finite parameter values")
    output.mkdir(parents=True, exist_ok=True)
    records = []
    with TemporaryDirectory(prefix="xpplab-sweep-") as tmp:
        work = Path(tmp)
        source = work / "model.ode"
        source.write_bytes(numerical_source.encode("ascii"))
        cache = KernelCache(work, probe.resolve(), compiler)
        build = cache.prepare(source)
        traces = []
        for value in values:
            def trial(path, library):
                start = perf_counter()
                proc = subprocess.run([cache.probe, "trial", source, path, parameter,
                                       repr(value), library], cwd=work, capture_output=True,
                                      check=True, text=True, timeout=30)
                return json.loads(proc.stdout), perf_counter() - start

            reference = work / "reference.bin"
            metadata, reference_s = trial(reference, "-")
            rows = metadata["rows"]
            trace = array("d")
            trace.frombytes(reference.read_bytes())
            expected_rows = round(settings["total"] / settings["dt"]) + 1
            if (metadata["states"] != len(states) or rows != expected_rows
                    or len(trace) != rows * (len(states) + 1) or trace[0] != 0
                    or not math.isclose(trace[rows-1], settings["total"], rel_tol=1e-6)
                    or not all(math.isfinite(x) for x in trace)):
                raise RuntimeError("interpreter returned an incomplete or nonfinite trajectory")
            entry = {"value": value, "reference_process_s": reference_s,
                     "backend": "interpreter", "reason": build.reason}
            if build.library:
                candidate = work / "candidate.bin"
                try:
                    result, elapsed = trial(candidate, build.library)
                    if not result["compiled_calls"] or reference.read_bytes() != candidate.read_bytes():
                        raise ValueError("stored compiled trajectory differs from interpreter")
                    trace = array("d")
                    trace.frombytes(candidate.read_bytes())
                    entry.update(backend="compiled", compiled_process_s=elapsed, **result)
                except (OSError, ValueError, subprocess.SubprocessError) as error:
                    entry["reason"] = str(error)
            entry["trace_sha256"] = digest(reference)
            records.append(entry)
            traces.append((value, trace, rows))
        with (output / "sweep.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(["parameter_value", "t", *states])
            for value, trace, rows in traces:
                for i in range(rows):
                    writer.writerow([value, *(trace[j*rows+i] for j in range(len(states)+1))])
        report = {"model_sha256": sha256(raw).hexdigest(), "numerical_source_sha256": digest(source),
                  "parameter": parameter, "settings": settings,
                  "toolchain": cache.identity, "kernel_key": build.key, "emit_s": build.emit_s,
                  "compile_s": build.compiler_s, "trials": records}
        (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                            encoding="utf-8")
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--compiler", default="cc")
    parser.add_argument("--parameter", required=True)
    parser.add_argument("--values", type=float, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sweep(args.model, args.parameter, args.values, args.probe, args.compiler, args.output)

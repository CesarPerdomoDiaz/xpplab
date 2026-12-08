"""Reproduce the two native parsers' first refusals on unmodified shipped sources.

The qualification report is required: successfully parsing a source by itself
does not qualify its numerical behavior. No baseline is updated automatically.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
from original_sources import original_sources


ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ["examples/classics", "engine/xppaut/ode", "engine/xppaut/tstauto"]


def source_features(lines):
    """Observed lexical constructs with their first source line, independently of parser exit."""
    features = {}
    for i, original in enumerate(lines, start=1):
        s = original.strip().lower()
        if not s or s.startswith("#") and not s.startswith("#include"):
            continue
        lhs = s.partition("=")[0].strip()
        tags = []
        if s.startswith("@"):
            for key, value in re.findall(r"([a-z0-9_]+)\s*=\s*([^,\s]+)", s):
                if key == "meth":
                    tags.append("method/"+value)
                elif key in {"njmp","nout","trans","transient","t0","delay","poimap"}:
                    tags.append("setting/"+key)
                elif key.startswith("auto"):
                    tags.append("setting/continuation")
        elif "(t+1)" in lhs:
            tags.append("declaration/discrete-map")
        elif re.fullmatch(r"[a-z]\w*\(.*\)",lhs) and "(0)" not in lhs:
            tags.append("declaration/user-function-or-integral-equation")
        elif "=" in s and re.fullmatch(r"[a-z]\w*", lhs):
            tags.append("declaration/fixed-expression")
        keyword = s.split()[0]
        if keyword in {"aux","number","global","wiener","markov","table","tabular","export","special",
                       "vector","set","bdry","bndry","b","only","solve","solv","#include"}:
            tags.append("declaration/"+keyword)
        if "[" in s:
            tags.append("syntax/index-or-bracket-expression")
        if "\\" in s:
            tags.append("syntax/continuation-or-backslash")
        if s.startswith("!") or s.startswith("0="):
            tags.append("declaration/derived-parameter-or-algebraic-constraint")
        if not s.startswith("@"):
            for func in re.findall(r"\b(if|mod|delay|sum|shift|ran|normal|int)\s*[({\[]", s):
                tags.append("operator/"+func)
            if re.search(r">|<|==|!=|&|\|", s):
                tags.append("operator/comparison-or-logic")
        for tag in tags:
            features.setdefault(tag,i)
    return features


def classification(statement, diagnostic):
    """Classify the source statement which actually caused the first refusal."""
    s = statement.strip().lower()
    message = diagnostic.lower()
    if "recursive" in message or "later fixed" in message:
        return "execution-semantics/dependency-order-or-recursion"
    if s.startswith("@"):
        field = re.search(r"'([^']+)'", diagnostic)
        key = field[1].split("=")[0].lower() if field else ""
        if "numerical method" in message or key == "meth":
            return "numerical-method/solver-selection"
        if key in {"trans", "transient", "nout", "njmp", "maxstor", "bounds", "dt"}:
            return "execution-semantics/step-storage-or-sampling"
        if key.startswith("delay"):
            return "special-construct/delay"
        if key.startswith("poi"):
            return "special-construct/poincare-section"
        return "execution-semantics/option-" + (key or "syntax")
    if s.startswith(("global ", "markov ", "wiener ", "table ", "tabular ", "export ", "vector ", "special ", "network ", "gill ", "int{")):
        return "special-construct/" + s.split()[0].rstrip("{")
    if s.startswith(("bdry ", "bndry ", "b ")):
        return "special-construct/boundary-condition"
    if "int{" in s or "int[" in s:
        return "special-construct/volterra-integral"
    if s.startswith(("set ", "only ", "solv ", "solve ", "number ", "aux ", "#include")):
        return "declaration/" + s.split()[0]
    if s.startswith("!") or s.startswith("0="):
        return "declaration/derived-parameter-or-algebraic-constraint"
    if s.startswith(("init ", "par ", "param ")) and "[" not in s:
        return "declaration/initial-or-parameter-assignment"
    if "array" in message or "[" in s or s.startswith("%"):
        return "syntax/index-expansion"
    if "line" in message and ("continu" in message or "overlong" in message):
        return "syntax/physical-or-logical-line"
    lhs = s.partition("=")[0].strip()
    if "(t+1)" in lhs:
        return "execution-semantics/discrete-map"
    if "unknown" in message or "expression" in message and "expected a differential" not in message:
        return "mathematical-operator/expression-or-symbol"
    if re.fullmatch(r"[a-z]\w*\([^()]*\)", lhs):
        return "declaration/user-function"
    if "=" in s and re.fullmatch(r"[a-z]\w*", lhs):
        return "declaration/fixed-expression"
    if "done" in message or "terminator" in message:
        return "syntax/terminator-or-legacy-file-format"
    if "identifier" in message:
        return "declaration/identifier"
    return "syntax/other-statement"


def examine(cli, path, lines):
    job = subprocess.run([cli, "inspect", path], capture_output=True, timeout=30)
    if job.returncode == 0:
        return {"accepted": True}
    if job.returncode != 1:
        raise RuntimeError(f"unexpected parser exit for {path.name}: {job.returncode}")
    diagnostic = json.loads(job.stderr)["error"]
    m = re.match(r"line (\d+): ", diagnostic)
    line = int(m[1]) if m else None
    statement = lines[line-1] if line else ""
    return dict(accepted=False, line=line, statement=statement, diagnostic=diagnostic,
                category=classification(statement, diagnostic))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ["previous-cli", "current-cli", "qualification", "output"]:
        parser.add_argument("--"+opt, type=Path, required=True)
    args = parser.parse_args()
    previous, current = args.previous_cli.resolve(), args.current_cli.resolve()
    evidence = json.loads(args.qualification.read_text(encoding="utf-8-sig"))
    if evidence["binary_sha256"]["rust"] != hashlib.sha256(current.read_bytes()).hexdigest():
        raise ValueError("qualification report has a different native executable")
    rows = []
    counts = {key: Counter() for key in ["previous", "current"]}
    transitions = Counter()
    original = original_sources()
    for folder in FOLDERS:
        qualified = evidence["shipped_short_runs"][folder]["qualified"]
        for path in sorted(p for p in original if p.parent == ROOT/folder):
            source = path.read_bytes()
            lines = source.decode("utf-8", errors="replace").splitlines()
            before, after = [examine(cli,path,lines) for cli in (previous,current)]
            for name, result in [("previous",before),("current",after)]:
                counts[name][result.get("category", "accepted")] += 1
            checked = qualified.get(path.stem, {})
            if bool(checked) != after["accepted"] or checked and checked["source_sha256"] != hashlib.sha256(source).hexdigest():
                raise ValueError(f"{path.name}: source or accepted set differs from differential report")
            status = "retained" if before["accepted"] and after["accepted"] else "newly-qualified" if after["accepted"] else "refused"
            if before["accepted"] and not after["accepted"]:
                raise ValueError(f"{path.name}: previously qualified source is now refused")
            transitions[status] += 1
            rows.append(dict(path=path.relative_to(ROOT).as_posix(), status=status,
                             previous=before, current=after, observed_features=source_features(lines)))
    data = dict(previous_revision="4c70add0335d9042521cd9f13c22791fa59a21b5",
                previous_cli_sha256=hashlib.sha256(previous.read_bytes()).hexdigest(),
                current_cli_sha256=hashlib.sha256(current.read_bytes()).hexdigest(),
                scope="First diagnosed refusal per parser and file. observed_features lists coexisting lexical constructs and their first source line, not additional confirmed failures.",
                transitions=transitions, first_refusal_counts=counts, models=rows)
    args.output.write_text(json.dumps(data, indent=2, ensure_ascii=True)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()

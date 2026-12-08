"""Compare every eligible frozen-source stack and register trajectory, including effective row times and signed zeros."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

from original_sources import ROOT, original_sources


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def run(cli, path, options):
    return subprocess.run([cli, "run", path, *options], capture_output=True, timeout=60)


def study(cli, previous):
    receipt = json.loads(Path(__file__).with_name("cycle-v-source-corpus.json").read_text(encoding="utf-8"))
    assert set(original_sources()) == {ROOT / r["path"] for r in receipt["sources"]}
    def check(row):
        path = ROOT / row["path"]
        result = dict(path=row["path"], source_sha256=sha(path.read_bytes()))
        assert result["source_sha256"] == row["source_sha256"]
        if "short_grid" not in row:
            return dict(**result, status="source refused")
        base = row["short_grid"]
        args = ["--dt", str(base["dt"]), "--steps", str(base["steps"]), "--nout", "1", "--trans", "0"]
        reg = run(cli, path, [*args, "--evaluator", "register"])
        if reg.returncode:
            reason = json.loads(reg.stderr)["error"]
            assert reason.startswith(("register evaluator requires", "direct convolution requires",
                                      "register lowering exceeds", "register evaluator exceeds")), (path, reason)
            return dict(**result, status="ineligible", reason=reason)
        stack = run(cli, path, [*args, "--evaluator", "stack"])
        assert stack.returncode == 0 and stack.stdout == reg.stdout, path
        a, b = map(json.loads, (stack.stderr, reg.stderr))
        assert a["status"] == b["status"] == "completed" and b["evaluator"] == "register", (path, b)
        assert len(reg.stdout.splitlines()) == base["rows"][1]+1
        result.update(status="binary64 CSV equal", rows=base["rows"][1], csv_sha256=sha(reg.stdout))
        if previous:
            old = run(previous, path, [*args, "--evaluator", "register"])
            if old.returncode == 0:
                assert old.stdout == reg.stdout, path
                result["previous_register_equal"] = True
        return result
    with ThreadPoolExecutor(4) as pool:
        originals = list(pool.map(check, receipt["sources"]))
        gallery = list(pool.map(check, receipt["contributed_sources"]))
    return dict(cli_sha256=sha(cli.read_bytes()), previous_cli_sha256=sha(previous.read_bytes()) if previous else None,
                equal_originals=sum(r["status"] == "binary64 CSV equal" for r in originals),
                previous_register_equal=sum(bool(r.get("previous_register_equal")) for r in originals),
                originals=originals, contributed=gallery)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cli", "previous", "out"):
        parser.add_argument("--"+name, type=Path, required=name!="previous")
    args = parser.parse_args()
    args.out.write_text(json.dumps(study(args.cli.resolve(), args.previous), indent=2)+"\n", encoding="utf-8")

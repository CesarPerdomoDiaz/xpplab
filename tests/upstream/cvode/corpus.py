"""Measure corrected vs historical CVODE over every original golden fixture."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import golden


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    exe = args.exe.resolve(strict=True)
    counts, changes = Counter(), {}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for mode in ("corrected", "historical"):
            for family in golden.MODEL_DIRS:
                shutil.copytree(golden.UPSTREAM/family, base/mode/family)
        for family, model in golden.models():
            runs = []
            for mode in ("corrected", "historical"):
                work = base/mode/family
                runs.append(golden.run_model(exe, work, work/model.name, historical_cvode=mode == "historical"))
            (a, corrected), (b, historical) = runs
            assert a["status"] == b["status"], (family,model.name,a,b)
            counts[a["status"]] += 1
            if corrected is None:
                assert historical is None
                continue
            if corrected == historical:
                counts["identical_numeric"] += 1
                continue
            assert len(corrected) == len(historical)
            rows_changed = sum(x != y for x,y in zip(corrected,historical))
            max_diff = [max(abs(x[j]-y[j]) for x,y in zip(corrected,historical))
                        for j in range(len(corrected[0]))]
            changes[f"{family}/{model.name}"] = dict(rows=len(corrected), rows_changed=rows_changed,
                max_abs_difference_by_column=max_diff, corrected_sha256=golden.digest(corrected),
                historical_sha256=golden.digest(historical))
    result = dict(counts=dict(counts),changed=changes)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    assert set(changes) == {f"ode/{name}.ode" for name in ("fieldnoy","itoy","toy_ok","waterwheel")}, changes


if __name__ == "__main__":
    main()

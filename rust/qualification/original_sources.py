"""Verify the frozen 206-model source population against the Cycle III receipt."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COUNTS = {"examples/classics": 25, "engine/xppaut/ode": 153, "engine/xppaut/tstauto": 28}


def cycle_iv_results():
    """Return the reviewed per-file outcomes for the original and contributed populations."""
    receipt = Path(__file__).with_name("cycle-iv-source-corpus.json")
    return json.loads(receipt.read_text(encoding="utf-8"))


def original_sources():
    receipt = Path(__file__).with_name("cycle-iii-source-corpus.json")
    models = json.loads(receipt.read_text(encoding="utf-8-sig"))["sources"]
    paths = {}
    for model in models:
        path = ROOT / model["path"]
        if path in paths or hashlib.sha256(path.read_bytes()).hexdigest() != model["source_sha256"]:
            raise ValueError(f"duplicate or changed original model: {path}")
        paths[path] = model
    counts = Counter(path.parent.relative_to(ROOT).as_posix() for path in paths)
    if counts != COUNTS:
        raise ValueError(f"original model inventory changed: {counts}")
    return paths

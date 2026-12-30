"""The isolated event observer still instruments the pinned XPPAUT evaluator."""
from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[2]


def test_event_observer_contains_the_unchanged_historical_evaluator():
    observer = runpy.run_path(str(ROOT / "rust/qualification/instrument_flags.py"))
    source = (ROOT / observer["FLAGS"]).read_text(encoding="utf-8")
    check = observer["check_evaluator"]
    check(source)
    with pytest.raises(ValueError, match="historical event evaluator changed"):
        check(source.replace("flag[i].tstar<=smin", "flag[i].tstar<smin", 1))

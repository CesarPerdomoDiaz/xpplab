"""Every shipped .ode file loads in the package unless XPPAUT cannot load it."""
import pathlib

import pytest

import xpplab as xs

ROOT = pathlib.Path(__file__).resolve().parents[2]

# The models for which unmodified XPPAUT produces no output either
# (tests/golden.py reports them as "nooutput"); ml-range loads but needs
# a range run.
XPPAUT_FAILS = {"candelator", "clustor", "hedge", "pHtools_ml",
                "pHtools_sillen", "pHtools_simple", "tstar", "tstdll2",
                "tsthom3"}


def _models():
    out = []
    for folder in ("engine/xppaut", "examples", "tests"):
        out += sorted((ROOT / folder).rglob("*.ode"))
    return out


@pytest.mark.parametrize("path", _models(), ids=lambda p: p.relative_to(ROOT).as_posix())
def test_shipped_model_loads(path):
    if path.stem in XPPAUT_FAILS:
        with pytest.raises(Exception):
            xs.load(path).close()
        return
    with xs.load(path) as m:
        assert m.variables

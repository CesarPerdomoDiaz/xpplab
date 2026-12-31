"""Exercise the stand-alone research download with the same C engine as the manual."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import runpy
from zipfile import ZipFile

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "docs/learn/files/research.py"


def test_research_download(tmp_path, monkeypatch):
    pytest.importorskip("matplotlib")
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(SCRIPT), run_name="__main__")
    bundle, = tmp_path.glob("spring-*/spring.zip")
    with ZipFile(bundle) as archive:
        manifest = json.loads(archive.read("spring/manifest.json"))
        assert set(archive.namelist()) == {
            "spring/" + item for item in
            ["manifest.json", "trajectories.csv", "sweep.csv", "research.py", "spring.pdf", "damping.ode"]
        }
        assert archive.read("spring/research.py") == SCRIPT.read_bytes()
        assert archive.read("spring/damping.ode").startswith(b"par zeta=0.25\n")
        assert archive.read("spring/spring.pdf").startswith(b"%PDF")
        for filename, digest in manifest["sha256"].items():
            assert hashlib.sha256(archive.read("spring/" + filename)).hexdigest() == digest
        assert manifest["max_state_error"] <= 1e-6
        assert manifest["max_eigenvalue_error"] <= 1e-7
        assert len(archive.read("spring/trajectories.csv").splitlines()) == 41 * 769 + 1
        rows = list(csv.DictReader(io.StringIO(archive.read("spring/sweep.csv").decode())))
        assert [float(row["zeta"]) for row in rows] == [i / 20 for i in range(41)]
        assert float(rows[20]["t"]) == 4
        assert float(rows[20]["x"]) == pytest.approx(5 * math.exp(-4), abs=1e-6)
        assert float(rows[20]["v"]) == pytest.approx(-4 * math.exp(-4), abs=1e-6)
        assert float(rows[0]["x"]) == pytest.approx(math.cos(4), abs=1e-6)
        for row in rows:
            a = complex(float(row["real1"]), float(row["imag1"]))
            b = complex(float(row["real2"]), float(row["imag2"]))
            assert abs(a + b + 2 * float(row["zeta"])) <= 1e-7
            assert abs(a * b - 1) <= 1e-7

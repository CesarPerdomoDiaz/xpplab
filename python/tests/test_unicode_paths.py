"""Files in a folder whose name is not ASCII (C:\\Users\\José): the model is
loaded from there, and the results and the AUTO diagram are written there
and read back."""
import shutil
from pathlib import Path

import numpy as np

import xpplab as xs

ROOT = Path(__file__).resolve().parents[2]
ODE = ROOT / "engine" / "xppaut" / "ode"


def _folder(tmp_path):
    folder = tmp_path / "Jos\u00e9 \u00f1and\u00fa"
    folder.mkdir()
    return folder


def test_genuine_set_restores_parameters_under_a_unicode_name(tmp_path):
    folder = _folder(tmp_path)
    ode = folder / "péndulo.ode"
    saved = folder / "ρυθμίσεις-é.set"
    shutil.copyfile(ODE / "invpend.ode", ode)
    shutil.copyfile(ODE / "invpend.ode.set", saved)
    with xs.load(ode) as baseline:
        assert baseline.get("a") == 0.3
    with xs.load(ode, options=["-setfile", saved.name]) as model:
        assert (model.get("a"), model.get("omega"), model.get("bound")) == (0.1785, 8.3, 1e7)
        trajectory = model.run(total=1)
    with xs.load(ode, options=["-setfile", str(saved)]) as fresh:
        replay = fresh.run(total=1)
        for column in trajectory.columns:
            np.testing.assert_array_equal(replay[column], trajectory[column])
    assert saved.read_bytes() == (ODE / "invpend.ode.set").read_bytes()


def test_relative_unicode_table_round_trip_uses_model_directory(tmp_path):
    folder = _folder(tmp_path)
    ode = folder / "oscilación.ode"
    tab = folder / "física-λ.tab"
    original = b"3\n0\n2\n1\n3\n5\n"
    tab.write_bytes(original)
    ode.write_text(f"table drive {tab.name}\nx'=drive(t)\n@ dt=.125,total=2\ndone\n", encoding="utf-8")
    with xs.load(ode) as model:
        run = model.run()
        np.testing.assert_array_equal(run.t, np.arange(17) / 8)
        np.testing.assert_array_equal(run["X"], run.t + run.t**2)
        output = folder / "solución-λ.csv"
        run.to_csv(output)
    np.testing.assert_array_equal(np.loadtxt(output, delimiter=",", skiprows=1),
                                  np.column_stack((run.t, run["X"])))
    assert tab.read_bytes() == original


def test_load_run_csv_and_auto_files_in_an_accented_folder(tmp_path):
    folder = _folder(tmp_path)
    ode = folder / "l\u00e9car.ode"
    shutil.copy(ODE / "lecar.ode", ode)

    with xs.load(ODE / "lecar.ode") as ref:
        expected = ref.run(total=50)["V"]

    with xs.load(ode) as m:
        sol = m.run(total=50)
        assert np.array_equal(sol["V"], expected)
        sol.to_csv(folder / "run.csv")
        header = (folder / "run.csv").read_text().splitlines()[0].split(",")
        table = np.loadtxt(folder / "run.csv", delimiter=",", skiprows=1)
        assert np.array_equal(table[:, header.index("V")], expected)

        m.apply_set("hopf")
        a = m.auto
        a.set(parmax=0.6, nmax=120)
        a.equilibria("iapp")
        before = a.diagram
        assert len(before) > 0
        a.save(folder / "d\u00e9.auto")
        assert (folder / "d\u00e9.auto").stat().st_size > 0
        a.reset()
        assert len(a.diagram) == 0
        after = a.load(folder / "d\u00e9.auto")
        assert [(p.value, p.norm) for p in after] == \
               [(p.value, p.norm) for p in before]
        a.diagram.to_csv(folder / "diagram.csv")

    assert {p.name for p in folder.iterdir()} == {
        "d\u00e9.auto", "diagram.csv", "l\u00e9car.ode", "run.csv"}

from importlib import metadata
import json
import sys

import pytest

from xpplab._toolboxes import MANIFEST, discover


def installed(tmp_path, package, identifier, *, manifest=True, first="0.3.0", inputs=None):
    dist = tmp_path / f"{package}-1.0.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(f"Name: {package}\nVersion: 1.0.0\n", encoding="utf-8")
    (dist / "entry_points.txt").write_text(
        f"[xpplab.toolbox]\n{identifier} = experimental_demo:excursion\n", encoding="utf-8",
    )
    if manifest:
        (dist / MANIFEST).parent.mkdir()
        (dist / MANIFEST).write_text(json.dumps({
            "api": 1, "id": identifier, "xpplab_min": first, "xpplab_before": "1.0.0",
            "inputs": {"variable": "column"} if inputs is None else inputs, "columns": ["excursion"],
        }), encoding="utf-8")


@pytest.mark.parametrize("name", ["model", "self"])
def test_discovery_refuses_inputs_reserved_by_the_runner(tmp_path, monkeypatch, name):
    installed(tmp_path, "demo", "trajectory-excursion", inputs={name: "number"})
    monkeypatch.delitem(sys.modules, "experimental_demo", raising=False)
    toolbox, = discover(distributions=metadata.distributions(path=[str(tmp_path)]))
    assert name in toolbox.diagnostic
    with pytest.raises(ValueError, match="toolbox inputs cannot be named"):
        toolbox.activate()
    assert "experimental_demo" not in sys.modules


def test_discovery_reads_metadata_and_imports_only_on_activation(tmp_path, monkeypatch):
    installed(tmp_path, "demo", "trajectory-excursion")
    (tmp_path / "experimental_demo.py").write_text("def excursion():\n    return 42\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "experimental_demo", raising=False)
    (toolbox,) = discover(distributions=metadata.distributions(path=[str(tmp_path)]))
    assert "experimental_demo" not in sys.modules
    assert toolbox.diagnostic is None
    assert toolbox.inputs == (("variable", "column"),)
    assert toolbox.columns == ("excursion",)
    try:
        assert toolbox.activate()() == 42
    finally:
        sys.modules.pop("experimental_demo", None)


def test_invalid_installed_toolboxes_are_visible_and_inactive(tmp_path):
    installed(tmp_path, "first", "duplicate")
    installed(tmp_path, "second", "duplicate")
    installed(tmp_path, "missing", "missing", manifest=False)
    installed(tmp_path, "future", "future", first="0.4.0")
    items = discover(distributions=metadata.distributions(path=[str(tmp_path)]))
    assert [tool.identifier for tool in items] == ["duplicate", "duplicate", "future", "missing"]
    for tool, diagnostic in zip(items, ("duplicate", "duplicate", "incompatible", "missing")):
        with pytest.raises(ValueError, match=diagnostic):
            tool.activate()


def test_typed_run_and_replay_do_not_load_on_validation_failure(tmp_path, monkeypatch):
    import xpplab._toolboxes as extension
    from xpplab import Table

    class Model:
        def last_run(self):
            return ("X",)

    installed(tmp_path, "demo", "trajectory-excursion")
    (tmp_path / "experimental_demo.py").write_text(
        "import numpy as np\n"
        "from xpplab import Table\n"
        "def excursion(model, variable):\n"
        "    return Table({'excursion': np.array([2.0])})\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "experimental_demo", raising=False)
    (toolbox,) = discover(distributions=metadata.distributions(path=[str(tmp_path)]))
    monkeypatch.setattr(extension, "discover", lambda: (toolbox,))
    model = Model()
    with pytest.raises(ValueError, match="requires column"):
        toolbox.run(model, variable="missing")
    with pytest.raises(ValueError, match="inputs differ"):
        toolbox.run(model)
    with pytest.raises(ValueError, match="demo==2.0.0"):
        extension.replay(model, identifier=toolbox.identifier, distribution="demo",
                         version="2.0.0", xpplab_version=extension.__version__, values={"variable": "X"})
    assert "experimental_demo" not in sys.modules
    try:
        table = toolbox.run(model, variable="X")
        assert isinstance(table, Table)
        assert table["excursion"].tolist() == [2.0]
        env = {"m": model}
        exec(toolbox.replay_line(model, variable="X"), env)
        assert env["result"]["excursion"].tobytes() == table["excursion"].tobytes()
    finally:
        sys.modules.pop("experimental_demo", None)

"""Replay the gallery's locally generated notebook cells and compare their plotted pixels."""

import json
import warnings
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
GALLERY = ROOT / "docs" / "gallery"


def replay(name):
    path = GALLERY / "notebooks" / f"{name}.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    # These cells are generated from tracked plotting code by make_gallery.py.
    namespace = {}
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="FigureCanvasAgg is non-interactive.*")
        for cell in notebook["cells"]:
            if cell["cell_type"] == "code":
                exec(compile("".join(cell["source"]), str(path), "exec"), namespace)
    return namespace


def check_figure(fig, image):
    fig.canvas.draw()
    with Image.open(image) as expected:
        np.testing.assert_array_equal(fig.canvas.buffer_rgba(), np.asarray(expected), err_msg=image.name)
    plt.close(fig)


def main():
    lesson = replay("first-model")
    assert lesson["model_text"] == (ROOT / "docs/learn/files/logistic.ode").read_text(encoding="utf-8")
    assert len(lesson["original"].t) == len(lesson["edited"].t) == 201
    plt.close(lesson["fig"])
    hoop = replay("rotating-hoop")
    assert hoop["model_text"] == (ROOT / "docs/learn/files/hoop.ode").read_text(encoding="utf-8")
    assert all(len(run.t) == 4097 for run in hoop["runs"])
    plt.close(hoop["fig"])
    models = sorted((ROOT / "examples" / "classics").glob("*.ode"))
    assert models, "No classic models found"
    for model in models:
        namespace = replay(model.stem)
        assert namespace["model_text"] == model.read_text(encoding="utf-8"), model
        check_figure(namespace["fig"], GALLERY / "img" / f"classic-{model.stem}.png")
    print(f"{len(models)} gallery notebooks replayed the checked-in models and matched every plotted pixel")

    index = json.loads((ROOT / "tests/golden/index.json").read_text())
    upstream = [p for p in (ROOT / "engine/xppaut/ode").glob("*.ode")
                if (item := index.get(f"ode/{p.stem}", {})).get("status") == "ok"
                and item.get("seconds", 99) <= 3]
    rendered = 0
    for model in upstream:
        with redirect_stdout(StringIO()):
            namespace = replay(f"xppaut/{model.stem}")
        source = model.read_text(encoding="utf-8")
        downloaded = (GALLERY / "models/xppaut" / model.name).read_text(encoding="utf-8")
        assert namespace["model_text"] == downloaded == source, model
        notebook = json.loads((GALLERY / f"notebooks/xppaut/{model.stem}.ipynb").read_text(encoding="utf-8"))
        assert namespace["outcome"] in "".join(notebook["cells"][0]["source"]), model
        if namespace["fig"] is None:
            assert namespace["data"] is None
            continue
        check_figure(namespace["fig"], GALLERY / "img" / f"{model.stem}.png")
        with plt.style.context("dark_background"):
            dark = namespace["upstream_figure"](namespace["data"])
            check_figure(dark, GALLERY / "img" / f"{model.stem}-dark.png")
        rendered += 1
    print(f"{len(upstream)} upstream notebooks reproduced their outcomes, {rendered} matched both plotted palettes")


if __name__ == "__main__":
    main()

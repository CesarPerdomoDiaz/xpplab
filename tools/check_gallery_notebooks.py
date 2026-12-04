"""Replay the gallery's locally generated notebook cells and compare their plotted pixels."""

import json
import warnings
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


def main():
    lesson = replay("first-model")
    assert lesson["model_text"] == (ROOT / "docs/learn/files/logistic.ode").read_text(encoding="utf-8")
    assert len(lesson["original"].t) == len(lesson["edited"].t) == 201
    plt.close(lesson["fig"])
    models = sorted((ROOT / "examples" / "classics").glob("*.ode"))
    assert models, "No classic models found"
    for model in models:
        namespace = replay(model.stem)
        assert namespace["model_text"] == model.read_text(encoding="utf-8"), model
        fig = namespace["fig"]
        fig.canvas.draw()
        with Image.open(GALLERY / "img" / f"classic-{model.stem}.png") as expected:
            np.testing.assert_array_equal(fig.canvas.buffer_rgba(), np.asarray(expected),
                                          err_msg=model.name)
        plt.close(fig)
    print(f"{len(models)} gallery notebooks replayed the checked-in models and matched every plotted pixel")


if __name__ == "__main__":
    main()

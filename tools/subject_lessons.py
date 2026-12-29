"""Build the worked comparisons and self-contained downloads in Learn by example."""

import hashlib
import json
from html import escape
from pathlib import Path
import re
from textwrap import indent
from typing import NamedTuple

from mkdocs.structure.files import File
import numpy as np
import xpplab as xs


ROOT = Path(__file__).resolve().parents[1]
LEARN = ROOT / "docs/learn"
MODEL = re.compile(r"^```ode\n(# ([\w-]+\.ode)\n.*?)^```", re.M | re.S)
PYTHON = re.compile(r"^```python\n(.*?)^```", re.M | re.S)
MARKER = re.compile(r"<!-- worked comparison: ([\w-]+) -->")


class Comparison(NamedTuple):
    column: str
    question: str
    interpret: str
    first: dict
    second: dict


# Each pair isolates the parameter or starting state discussed in its lesson.
COMPARISONS = {
    "leak": Comparison(
        "V",
        "How quickly does the membrane charge?",
        "Increasing the time constant delays the rise toward the same equilibrium voltage.",
        {"tau": 5},
        {"tau": 20},
    ),
    "theta": Comparison(
        "TH",
        "Does the phase stop or keep turning?",
        "A growing unwrapped phase counts repeated spikes. A phase approaching a constant indicates rest.",
        {"I": -0.2},
        {"I": 0.1},
    ),
    "fhn": Comparison(
        "V",
        "Does current sustain spiking?",
        "Compare the late voltage ranges on opposite sides of the first Hopf point.",
        {"I": 0.30, "trans": 150},
        {"I": 0.35, "trans": 150},
    ),
    "fish": Comparison(
        "X",
        "How does harvesting change the surviving population?",
        "Starting above the unstable threshold selects the upper equilibrium. Read its population in the final column.",
        {"h": 0.1},
        {"h": 0.24},
    ),
    "lv": Comparison(
        "X",
        "Does the numerical method preserve a predator–prey cycle?",
        "Compare the late prey extrema. Euler steps drift away from the closed orbit.",
        {"meth": "rungekutta", "trans": 60},
        {"meth": "euler", "trans": 60},
    ),
    "rm": Comparison(
        "X",
        "Does enrichment destabilize coexistence?",
        "The late prey range shrinks at low carrying capacity and stays broad beyond the Hopf point.",
        {"K": 1.2, "trans": 300},
        {"K": 2.2, "trans": 300},
    ),
    "comp": Comparison(
        "X",
        "Which competitor survives strong competition?",
        "Exchange the two initial populations and compare the final abundance of the first species.",
        {"a": 1.5, "b": 1.5, "x": 0.6, "y": 0.5},
        {"a": 1.5, "b": 1.5, "x": 0.5, "y": 0.6},
    ),
    "abc": Comparison(
        "B",
        "How much intermediate product accumulates?",
        "A faster second reaction consumes B sooner. Compare its maximum during the run.",
        {"k2": 0.3},
        {"k2": 1.0},
    ),
    "mm": Comparison(
        "C",
        "How does the enzyme supply affect the fast transient?",
        "The maximum is the amount bound in the enzyme–substrate complex. The notebook also tests the reduced model.",
        {"e0": 0.01},
        {"e0": 0.1},
    ),
    "schlogl": Comparison(
        "X",
        "Can one parameter value support two attracting concentrations?",
        "The same feed and two initial concentrations select opposite stable equilibria.",
        {"x": 0.2},
        {"x": 2},
    ),
    "bruss": Comparison(
        "X",
        "When does the chemical clock keep oscillating?",
        "Compare the late concentration range below and above the Hopf threshold B = 2.",
        {"B": 1.5, "x": 1.1, "trans": 150},
        {"B": 2.5, "x": 1.1, "trans": 150},
    ),
    "pend": Comparison(
        "TH",
        "How does friction change a free pendulum?",
        "Compare late angular extrema with and without damping. The conservative orbit retains its amplitude.",
        {"gam": 0, "trans": 20},
        {"gam": 0.1, "trans": 20},
    ),
    "hoop": Comparison(
        "TH",
        "Where does a bead settle on the rotating hoop?",
        "At high rotation speed the bead selects a tilted equilibrium. The final angle can be checked against the formula below.",
        {"Om": 0.5},
        {"Om": 1.5},
    ),
    "vibpend": Comparison(
        "TH",
        "Can vertical vibration stabilize the upper position?",
        "Both runs start just below the top. Compare their angular excursions when the drive is removed or restored.",
        {"d": 0},
        {"d": 0.1},
    ),
    "vdp": Comparison(
        "U",
        "Does oscillation decay or persist?",
        "Compare the late displacement range as the damping parameter passes through zero.",
        {"mu": -0.5, "trans": 150},
        {"mu": 0.5, "trans": 150},
    ),
    "forced": Comparison(
        "P",
        "How does the drive change the long-time response?",
        "Compare the late angular velocity traces. The stroboscopic samples and Lyapunov test below distinguish periodic motion from chaos.",
        {"a0": 0.5, "trans": 480},
        {"a0": 1.2, "trans": 480},
    ),
    "upright": Comparison(
        "TH",
        "Does an upright pendulum return after a small tilt?",
        "Opposite perturbations fall toward opposite hanging positions. The notebook then designs state feedback about the upright equilibrium.",
        {"th": -0.1},
        {"th": 0.1},
    ),
    "cstr": Comparison(
        "X2",
        "Which reactor operating point does a start select?",
        "Compare the final temperatures of cold and hot starts. The notebook linearizes and stabilizes the intermediate saddle.",
        {"x1": 0.1, "x2": 0.8},
        {"x1": 0.8, "x2": 4.8},
    ),
    "toggle_switch": Comparison(
        "X",
        "Does the switch remember its initial state?",
        "Exchange the initial activities. The two final X values measure the attracting states at the same parameters.",
        {"x": 0.2, "y": 3},
        {"x": 3, "y": 0.2},
    ),
    "repressilator": Comparison(
        "X",
        "When does the repression ring oscillate?",
        "Compare the late activity range on either side of the Hopf transition, starting away from the symmetric equilibrium.",
        {"a": 2, "x": 1.6, "trans": 100},
        {"a": 4.6, "x": 1.6, "trans": 100},
    ),
    "pendulum-builder": Comparison(
        "THETA",
        "How does restoring strength change the swing?",
        "Compare the angular traces and their times between peaks. Both use the same damping and initial angle.",
        {"strength": 1},
        {"strength": 2},
    ),
    "lambda": Comparison(
        "X",
        "Does displacement from the unit circle change the eventual phase?",
        "The off-cycle start changes the timing of the oscillator as it relaxes. The notebook measures the phase and its isochrons.",
        {"x": 1, "y": 0},
        {"x": 0.7, "y": 0.5},
    ),
    "kite": Comparison(
        "DEG",
        "How does wind change the steady tether elevation?",
        "Compare the final elevations of the fixed-length, planar kite. The continuation and tension calculations in the notebook use the same model.",
        {"VW": 4},
        {"VW": 8},
    ),
}


class Branch(NamedTuple):
    parameter: str
    start: dict
    options: dict
    point: str
    near: float


# The target values are from the equations or the worked continuation results
# in these pages. Desktop and Python independently locate each labelled point.
BRANCHES = {
    "fhn": Branch("I", {"I": 0, "v": -1.2, "w": -0.6}, {"parmax": 2}, "HB", 0.3313),
    "fish": Branch("h", {"h": 0.2, "x": 0.9}, {"parmax": 0.4}, "LP", 0.25),
    "rm": Branch("K", {"K": 1.2, "x": 0.33333, "y": 0.963}, {"parmax": 3}, "HB", 5 / 3),
    "schlogl": Branch("mu", {"mu": 0.2, "x": 0}, {"parmin": 0, "parmax": 1}, "LP", 0.6361),
    "bruss": Branch("B", {"B": 1.5, "x": 1, "y": 1.5}, {"parmax": 4}, "HB", 2),
    "hoop": Branch("Om", {"Om": 0.5, "th": 0, "p": 0}, {"parmin": 0, "parmax": 2.5}, "BP", 1),
    "vdp": Branch("mu", {"mu": -0.5, "u": 0, "v": 0}, {"parmin": -0.5, "parmax": 1}, "HB", 0),
    "toggle_switch": Branch("a", {"a": 0.05, "x": 0.01, "y": 4}, {"ds": 0.04, "dsmax": 0.08, "nmax": 350, "parmin": 0, "parmax": 8}, "LP", 3.229),
    "repressilator": Branch("a", {"a": 2, "x": 1, "y": 1, "z": 1}, {"ds": 0.04, "dsmax": 0.08, "nmax": 100, "parmin": 1, "parmax": 6}, "HB", 3 * 2 ** (1 / 3)),
    "kite": Branch("VW", {"VW": 8, "gam": 1.3642, "om": 0}, {}, "HB", 2.2207),
}


class Control(NamedTuple):
    parameter: str
    linearize_at: str
    start: dict
    perturb: dict
    column: str
    target: float


CONTROLS = {
    "upright": Control("u", "ic", {"th": 0, "w": 0}, {"th": 0.5, "w": 0}, "TH", 0.0),
    "cstr": Control("uc", "eq", {"x1": 0.5, "x2": 3}, {"x1": 0.5, "x2": 3}, "X2", 2.7517),
}


def control_commands(control):
    return [f"set {settings(control.start)}", f"linearize at {control.linearize_at} {control.parameter}",
            "lqr Q 10 1 R 1", "closedloop", f"set {settings(control.perturb)}",
            "run", "export controlled.csv"]


def control_python(key, downloaded=False):
    c = CONTROLS[key]
    source = repr(primary_name(key)) if downloaded else "model_dir / " + repr(primary_name(key))
    point = f"at={c.start!r}, " if c.linearize_at == "ic" else ""
    return (
        f"with xs.load({source}) as model:\n"
        f"    model.set(**{c.start!r})\n"
        f"    linear = model.linearize({point}inputs={c.parameter!r})\n"
        "    gain = linear.lqr(Q=[10, 1], R=1)\n"
        "    with linear.closed_loop(gain.K) as controlled:\n"
        f"        response = controlled.run(**{c.perturb!r})\n"
        f"        final = response[{c.column!r}][-1]\n"
        "        print(final)\n"
        f"        assert abs(final - {c.target!r}) < 1e-4"
    )


def branch_commands(branch):
    commands = [f"set {settings(branch.start)}", "eq"]
    if branch.options:
        commands.append(f"auto set {settings(branch.options)}")
    return commands + [f"auto steady {branch.parameter}", "export branch.csv auto"]


def branch_python(key, downloaded=False):
    branch = BRANCHES[key]
    source = repr(primary_name(key))
    if not downloaded:
        source = "model_dir / " + source
    return (
        f"with xs.load({source}) as model:\n"
        f"    model.set(**{branch.start!r})\n"
        "    model.equilibrium(set_initial=True)\n"
        f"    diagram = model.auto.equilibria({branch.parameter!r}, **{branch.options!r})\n"
        f"    points = diagram.special({branch.point!r})\n"
        "    print([(point.type, point.value) for point in points])\n"
        f"    assert any(abs(point.value - {branch.near:.8g}) < 0.002 for point in points)"
    )


def primary_name(key):
    return ("pend" if key == "upright" else key) + ".ode"


def model_sources(key, section):
    models = {name: text for text, name in MODEL.findall(section)}
    if key in {"toggle_switch", "repressilator"}:
        file = ROOT / "examples/classics" / primary_name(key)
        models[file.name] = file.read_text(encoding="utf-8")
    if key == "pendulum-builder":
        file = LEARN / "files/pendulum-builder.ode"
        models[file.name] = file.read_text(encoding="utf-8")
    if key == "lambda":
        models["coupled-clocks.ode"] = (LEARN / "files/coupled-clocks.ode").read_text(encoding="utf-8")
    return models


def settings(values):
    return " ".join(f"{key}={value}" for key, value in values.items())


def python_comparison(key, downloaded=False):
    item = COMPARISONS[key]
    source = repr(primary_name(key))
    if not downloaded:
        source = "model_dir / " + source
    return (
        f"cases = [{item.first!r}, {item.second!r}]\n"
        f"column = {item.column!r}\n"
        f"with xs.load({source}) as model:\n"
        "    for changes in cases:\n"
        "        trajectory = model.run(**changes)\n"
        "        values = trajectory[column]\n"
        "        label = ', '.join(f'{key}={value}' for key, value in changes.items())\n"
        "        print(label, 'minimum / maximum / final:', values.min(), values.max(), values[-1])\n"
        "        plt.plot(trajectory.t, values, label=label)\n"
        "plt.xlabel('Time')\nplt.ylabel(column)\nplt.legend()\nplt.show()"
    )


def notebook(key, section, models):
    item = COMPARISONS[key]
    cells = []

    def cell(kind, text):
        body = {"cell_type": kind, "metadata": {}, "source": text.strip().splitlines(keepends=True)}
        if kind == "code":
            body.update(execution_count=None, outputs=[])
        cells.append(body)

    cell("markdown", f"# {item.question}\n\n{item.interpret}\n\nRequires `xpplab`, NumPy, pandas and Matplotlib.")
    setup = [
        "import math", "from pathlib import Path", "from tempfile import TemporaryDirectory",
        "import matplotlib.pyplot as plt", "import numpy as np", "import xpplab as xs", "",
        "workspace = TemporaryDirectory()", "model_dir = Path(workspace.name)",
    ]
    cell("code", "\n".join(setup))
    for name, content in models.items():
        cell("code", f'(model_dir / {name!r}).write_text("""\\\n{content}""", encoding="utf-8")')
    cell("code", python_comparison(key))
    if key in BRANCHES:
        cell("code", branch_python(key))
    if key in CONTROLS:
        cell("code", control_python(key))
    cell("markdown", "## Continue the worked example\n\nThe following calculations come from the lesson.")
    if key == "lambda":
        cell("code", "m = xs.load(model_dir / 'lambda.ode')")
    for code in PYTHON.findall(section):
        if '--8<--' in code:
            script, label = re.search(r'--8<-- "([^":]+):([^"]+)"', code).groups()
            source = (LEARN / "files" / script).read_text(encoding="utf-8")
            snippet = source.split(f"# --8<-- [start:{label}]", 1)[1].split(f"# --8<-- [end:{label}]", 1)[0].strip()
            code = re.sub(r'--8<-- "[^"]+"', lambda _: snippet, code)
        for name in models:
            code = code.replace(f'xs.load("{name}")', f'xs.load(model_dir / "{name}")')
            code = code.replace(f'xs.load(xs.example("classics/{Path(name).stem}"))', f'xs.load(model_dir / "{name}")')
        cell("code", code)
    return json.dumps({"nbformat": 4, "nbformat_minor": 4, "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    }, "cells": cells}, ensure_ascii=False, indent=1) + "\n"


def render(key, models):
    item = COMPARISONS[key]
    primary = primary_name(key)
    rows = []
    with xs.Model.from_text(models[primary], name=primary) as model:
        parameters = {name.lower() for name in model.parameters}
        initials = {name.lower() for name in model.initial_conditions}
        fields = {}
        for name in dict.fromkeys([*item.first, *item.second]):
            panel = "Numerics"
            if name.lower() in parameters:
                panel = "Parameters"
            elif name.lower() in initials:
                panel = "Initial values"
            fields.setdefault(panel, []).append(f"`{name}`")
        for changes in (item.first, item.second):
            run = model.run(**changes)
            values = run[item.column]
            if not len(values) or not np.isfinite(values).all() or getattr(run, "failure", None):
                raise ValueError(f"{key}: incomplete comparison for {changes}")
            end = model.get("t0") + model.get("total")
            if abs(run.t[-1] - end) > 1e-5 * max(1, abs(end)):
                raise ValueError(f"{key}: the last sample is {run.t[-1]}, expected {end}")
            rows.append(f"| `{settings(changes)}` | {run.t[0]:.6g}–{run.t[-1]:.6g} | {values.min():.6g} | {values.max():.6g} | {values[-1]:.6g} |")

    commands = []
    for label, changes in zip(("first", "second"), (item.first, item.second)):
        commands += [f"set {settings(changes)}", "run", f"export {label}.csv"]
    controls = " and ".join(", ".join(names) + f" in **Workspace > {panel}**" for panel, names in fields.items())
    tabs = {
        "In the app": f"Open **{primary}** from the downloads below. Set {controls} to the values in the first row of the table. Press **Run** and inspect **{item.column}** against time. Repeat with the second row. **File > Export data as CSV or MAT** saves each run.",
        "Command": f"With **{primary}** open, run these commands to save each trajectory.\n\n```text {{ #worked-{key}-commands }}\n" + "\n".join(commands) + "\n```",
        "Python": f"```python {{ #worked-{key}-python }}\nimport matplotlib.pyplot as plt\nimport xpplab as xs\n\n" + python_comparison(key, downloaded=True) + "\n```",
    }
    if key in BRANCHES:
        b = BRANCHES[key]
        instructions = f"Set the starting values to `{settings(b.start)}`. In **Bifurcation**, select **{b.parameter}**."
        if b.options:
            instructions += f" In **Numerics**, enter `{settings(b.options)}`."
        tabs["In the app"] += "\n\n" + instructions + f" Select **Follow steady states** and find the **{b.point}** point near {b.near:.4g} in the special-points table."
        tabs["Command"] += f"\n\nTo locate the **{b.point}** point near {b.near:.4g}:\n\n```text {{ #worked-{key}-branch-commands }}\n" + "\n".join(branch_commands(b)) + "\n```"
        tabs["Python"] += f"\n\nContinue the same equilibrium family and print its **{b.point}** points.\n\n```python {{ #worked-{key}-branch-python }}\n" + branch_python(key, downloaded=True) + "\n```"
    if key in CONTROLS:
        c = CONTROLS[key]
        point = "initial conditions" if c.linearize_at == "ic" else "nearby equilibrium"
        tabs["In the app"] += (
            f"\n\nTo stabilize the model, set `{settings(c.start)}`. In **Run > Linearise**, use the {point} "
            f"and input **{c.parameter}**. Choose LQR with state weights 10 and 1 and input weight 1. "
            f"Apply the gain, run from `{settings(c.perturb)}` and compare the final **{c.column}** with {c.target:g}."
        )
        tabs["Command"] += f"\n\nBuild and run the nonlinear closed loop:\n\n```text {{ #worked-{key}-control-commands }}\n" + "\n".join(control_commands(c)) + "\n```"
        tabs["Python"] += f"\n\nDesign the same feedback and measure its response.\n\n```python {{ #worked-{key}-control-python }}\n" + control_python(key, downloaded=True) + "\n```"
    out = [f'<details class="subject-comparison" data-model="{key}" markdown>\n<summary>{escape(item.question)}</summary>']
    for title, body in tabs.items():
        out.append(f'=== "{title}"\n\n' + indent(body, "    "))
    out += [f"| Settings | Stored time | Minimum {item.column} | Maximum {item.column} | Final {item.column} |\n|---|---:|---:|---:|---:|\n" + "\n".join(rows), item.interpret]
    links = [f"[Download {name}](worked/{key}/{name}){{ download=\"{name}\" }}" for name in models]
    links.append(f"[Download the notebook](worked/{key}/{key}.ipynb){{ download=\"{key}.ipynb\" }}")
    out.append(" · ".join(links))
    out.append("</details>")
    return "\n\n".join(out)


def lessons():
    for page in sorted(LEARN.glob("*.md")):
        text = page.read_text(encoding="utf-8")
        for match in MARKER.finditer(text):
            key = match[1]
            # The three longer lessons develop one model or oscillator family
            # through several consecutive sections.
            if key in {"kite", "lambda", "pendulum-builder"}:
                section = text
            else:
                start = text.rfind("\n## ", 0, match.start())
                end = text.find("\n## ", match.end())
                section = text[start:end if end >= 0 else len(text)]
            yield key, section, model_sources(key, section)


def spanish_notebook(source, record, setup):
    """Replace instructions only, using the same source object the English site serves."""
    book = json.loads(source.content_string)
    cells = [cell for cell in book["cells"] if cell["cell_type"] == "markdown"]
    # Review the English prose whenever it changes. Ignore JSON formatting
    # and source line splitting. Code, metadata, figures and outputs stay intact.
    prose = json.dumps(["".join(cell["source"]) for cell in cells], ensure_ascii=False)
    digest = hashlib.sha256(prose.encode("utf-8")).hexdigest()
    if digest != record["reviewed_sha256"]:
        raise ValueError(f"{source.src_uri}: review the Spanish instructions in learner_notebooks_es.json "
                         f"before setting reviewed_sha256 to {digest}")
    if not cells or len(cells) != len(record["markdown"]):
        raise ValueError(f"{source.src_uri}: expected one translation per Markdown cell")
    for i, (cell, paragraphs) in enumerate(zip(cells, record["markdown"])):
        if (not isinstance(paragraphs, list) or not paragraphs
                or not all(isinstance(p, str) and p.strip() for p in paragraphs)):
            raise ValueError(f"{source.src_uri}: missing Spanish instructions in Markdown cell {i + 1}")
        if i == 0 and source.src_uri.startswith("learn/worked/"):
            if not isinstance(setup, str) or not setup.strip():
                raise ValueError("Missing Spanish setup instructions for the worked examples")
            paragraphs = [*paragraphs, setup]
        cell["source"] = "\n\n".join(paragraphs).splitlines(keepends=True)
    return json.dumps(book, ensure_ascii=False, indent=1) + "\n"


def add_spanish_notebooks(files, config):
    """Use generated worked examples and gallery files without a second copy of their code."""
    translations = json.loads(Path(__file__).with_name("learner_notebooks_es.json").read_text(encoding="utf-8"))
    for path, record in translations["notebooks"].items():
        source = files.get_file_from_path(path)
        if source is None:
            raise ValueError(f"Missing source notebook for the Spanish lesson: {path}")
        target = "learn/es/cuadernos/" + Path(path).name
        if files.get_file_from_path(target) is not None:
            raise ValueError(f"Duplicate Spanish notebook destination: {target}")
        content = spanish_notebook(source, record, translations["worked_setup"])
        files.append(File.generated(config, target, content=content.encode("utf-8")))


def on_files(files, config):
    global panels
    panels = {}
    for key, section, models in lessons():
        if key in panels:
            raise ValueError(f"Duplicate worked comparison: {key}")
        panels[key] = render(key, models)
        for name, content in {**models, f"{key}.ipynb": notebook(key, section, models)}.items():
            path = f"learn/worked/{key}/{name}"
            files.append(File.generated(config, path, content=content.encode("utf-8")))
    if set(panels) != set(COMPARISONS):
        raise ValueError("A worked comparison is missing from its lesson")
    if any(page.src_uri.startswith("learn/es/") for page in files.documentation_pages()):
        add_spanish_notebooks(files, config)
    return files


def on_page_markdown(markdown, page, config, files):
    if page.file.src_uri.startswith("learn/"):
        return MARKER.sub(lambda match: panels[match[1]], markdown)

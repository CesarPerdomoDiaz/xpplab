"""The browser presentation and downloadable files for the authored command examples."""

import ast
import csv
from functools import cache
from hashlib import sha256
import io
from itertools import count
import json
from pathlib import Path
import re
import sys
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference_routes as routes

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs/reference"
EXAMPLES = re.compile(r"(?<=^## Examples\n)(.*?)(?=^## |\Z)", re.M | re.S)
FENCE = re.compile(r"^```([^\n]*)\n(.*?)^```[ \t]*$", re.M | re.S)
HEADING = re.compile(r"^### (.+)$", re.M)
MODEL = re.compile(r"\[([^\]]+)\]\(example:([^)]+)\)")
TABLE = re.compile(r"^\|[^\n]+\|\n\|[- |:]+\|\n(?:\|[^\n]+\|(?:\n|$))+", re.M)
APP = re.compile(r"^- \*\*In the app:?\*\* (.*(?:\n  [^\n]+)*)", re.M)
PYTHON = re.compile(r"^- \*\*In Python:?\*\* (.*(?:\n  [^\n]+)*)", re.M)

# Some pages describe the methods in ordinary prose instead of syntax bullets.
OTHER_ROUTES = {
    "study": ("Select **Workspace > Studies > Open grid JSON...**.",
              "Use `from xpplab.studies import read_grid`, then "
              "`study = read_grid(path)` and `study.to_csv(output)`."),
    "auto-criticality": ("Select a labelled planar HB in **Bifurcation**, then **Inspect Hopf criticality**.",
                         "`m.auto.hopf_criticality(point)`"),
    "auto-prepare": ("Select a labelled stable orbit in **Bifurcation**, then **Prepare for phase analysis**.",
                     "`m.auto.prepare_cycle(point)`"),
    "builder": ("Open **Editor > Model builder**.", "`xs.ModelBuilder.from_file(path)`"),
    "phase": ("Use **Analysis > Phase of a point**.", "`m.asymptotic_phase([x, y])`"),
    "isochrons": ("Use **Analysis > Isochrons**.", "`m.isochrons(count=8, length=0.5)`"),
    "phase_model": ("Use **Analysis > Phase reduction**.", "`m.phase_model(coupling)`"),
    "phase_locks": ("Use **Analysis > Detuned phase locks**.", "`m.phase_locks(reduced, strength=..., detuning=...)`"),
    "phase_compare": ("Use **Analysis > Synchronization comparison**.",
                      "`m.phase_comparison(reduction, full, strength=...)`"),
    "toolbox": ("Open **Run > Analyse the run > Installed toolboxes**.",
                "Run the installed toolbox through `python -m xpplab.toolbox` with the arguments in the example."),
}
NO_DATA = {
    "clear": "Clearing the command window produces no result file.",
    "hide": "Hiding a window produces no result file.",
    "layout": "The window arrangement has no numerical export.",
    "palette": "The search lists matching desktop actions. It produces no numerical result file.",
    "quit": "Ending the command session produces no result file.",
    "show": "Bringing a window forward produces no new data.",
    "theme": "Changing the desktop colours has no numerical export. Matplotlib styles apply to Python figures.",
}
SETUP_MODELS = {
    "builder": ROOT / "docs/learn/files/logistic.ode",
    "phase_model": ROOT / "tests/models/radial_clock.ode",
    "phase_locks": ROOT / "tests/models/radial_clock.ode",
}
COMMAND_INPUTS = {
    "auto-criticality": {"bautin.ode": ROOT / "examples/studies/hopf-criticality/bautin.ode"},
    "phase": {"sync_clock.ode": ROOT / "tests/models/sync_clock.ode"},
    "isochrons": {"sync_clock.ode": ROOT / "tests/models/sync_clock.ode"},
    "phase_compare": {"sync_clock.ode": ROOT / "tests/models/sync_clock.ode",
                      "coupled-clocks.ode": ROOT / "docs/learn/files/coupled-clocks.ode"},
    "toolbox": {"oscillator.ode": ROOT / "tests/models/toolbox_oscillator.ode"},
}


@cache
def recorded_outcomes():
    return json.loads(Path(__file__).with_name("reference_outcomes.json").read_text(encoding="utf-8"))


def display_value(value):
    if isinstance(value, dict):
        return ", ".join(f"{key} = {display_value(v)}" for key,v in value.items())
    if isinstance(value, list):
        return "[" + ", ".join(display_value(v) for v in value) + "]"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


@cache
def command_names():
    source = (ROOT / "app/src/commands.c").read_text(encoding="utf-8")
    table = source.split("const CommandInfo app_command_table[]", 1)[1].split("\n};", 1)[0]
    return re.findall(r'^\s*\{"([^"]+)",', table, re.M)


def example_tabs(body, app_text, key):
    """Keep output transcripts and files visible alongside the instructions they illustrate."""
    roots = {name.split()[0] for name in command_names()}
    blocks = list(FENCE.finditer(body))
    for cmd, py in reversed(list(zip(blocks, blocks[1:]))):
        if cmd[1] not in ("", "text") or py[1] != "python" or body[cmd.end():py.start()].strip():
            continue
        words = [line.split()[0] for line in cmd[2].splitlines() if line.strip()]
        if not words or any(word not in roots for word in words):
            continue
        before = body[:cmd.start()].rstrip()
        # A numbered procedure immediately before the commands belongs to the desktop route.
        steps = re.search(r"(?:^|\n\n)(1\. [^\n]+(?:\n(?!\s*\n)[^\n]+)*)\Z", before)
        instructions = steps[1] if steps else app_text
        tabs = render_tabs(instructions, cmd[0], py[0], key)
        body = (before[:steps.start()] if steps else before) + "\n\n" + tabs + "\n" + body[py.end():]
    if '=== "In the app"' in body:
        return body
    # Keep untouched tables, captured transcripts, inline models and file contents
    # in the narrative. Move only the known command and language blocks into tabs.
    command = routes.COMMAND.get(key)
    command_block = None
    if command is None and routes.LIMITS.get(key, ("", ""))[0] != "Command":
        command_block = next((b for b in blocks if b[1] in ("", "text")), None)
    py_block = next((b for b in blocks if b[1] in ("python", "shell")), None)
    selected = [b for b in (command_block, py_block) if b]
    command_text = command_block[0] if command_block else ""
    if command:
        command_text = "```text\n" + command + "\n```"
    python_text = py_block[0] if py_block else ""
    if not python_text:
        samples = example_python(key, body)
        if samples:
            python_text = "```python\n" + "\n\n".join(samples).rstrip() + "\n```"
    if key == "toolbox/1":
        python_text = "Run the installed Python toolbox CLI in a shell.\n\n" + python_text
    insert = min((m.start() for m in selected), default=len(body))
    before = body[:insert].rstrip()
    steps = re.search(r"(?:^|\n\n)(1\. [^\n]+(?:\n(?!\s*\n)[^\n]+)*)\Z", before)
    app_text = steps[1] if steps else routes.DESKTOP.get(key, app_text)
    tail = body[insert:]
    for block in selected:
        tail = tail.replace(block[0], "", 1)
    if key == "script/1":
        tail = tail.replace("and the file reads:", "and the Python tab shows its contents.")
    if key == "toolbox/1":
        tail = tail.replace("Use the command line for a fresh model run or an exported trajectory.", "")
    return (before[:steps.start()] if steps else before) + "\n\n" + render_tabs(app_text, command_text, python_text, key) + "\n\n" + tail.strip()


def render_tabs(app, command, python, key=None):
    limited, note = routes.LIMITS.get(key, ("", ""))
    tabs = []
    for label, content in (("In the app", app), ("Command", command), ("Python", python)):
        if label == limited:
            content = (note + "\n\n" + content).strip()
        if not content:
            raise ValueError(f"{key} is missing the {label} route")
        tabs.append(f'=== "{label}"\n\n' + textwrap.indent(content, "    "))
    return "\n\n".join(tabs)


def example_python(key, body):
    source = python_sources(body)
    if source:
        return source
    if key in routes.PYTHON:
        return [routes.PYTHON[key]]
    if key == "quit/1":
        commands = next(m[2] for m in FENCE.finditer(body) if m[1] == "").strip().splitlines()
        return ['import shutil\nimport subprocess\nimport xpplab as xs\n\n'
                'batch = shutil.which("xpplab-batch")\n'
                'if not batch:\n    raise RuntimeError("Add the installed xpplab-batch executable to PATH.")\n'
                'args = [batch, str(xs.example("lecar.ode"))]\n'
                f'for command in {commands!r}:\n    args.extend(["-c", command])\n'
                'reply = subprocess.run(args, check=True, capture_output=True, text=True)\nprint(reply.stdout)']
    if key == "toolbox/1":
        import shlex
        lines = next(m[2] for m in FENCE.finditer(body) if m[1] == "shell").strip().splitlines()
        return ['import subprocess\nimport sys\n\n' +
                '\n'.join(f'subprocess.run([sys.executable, *{shlex.split(line)[1:]!r}], check=True)'
                          for line in lines)]
    if key.split("/")[0] in routes.LIVE_WINDOW:
        commands = next(m[2] for m in FENCE.finditer(body) if m[1] == "").strip().splitlines()
        return ['import xpplab as xs\n\nwith xs.app.connect() as app:\n' +
                '\n'.join(f'    app.command({cmd!r})' for cmd in commands)]
    return []


def python_sources(text):
    return [match[2] for match in FENCE.finditer(text) if match[1] == "python"]


def worked_examples(text):
    headings = list(HEADING.finditer(text))
    if not headings:
        yield "Example", text
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        yield heading[1], text[heading.end():end]


def table_rows(source):
    return [[cell.strip() for cell in line.strip("|").split("|")]
            for line in source.strip().splitlines() if not re.fullmatch(r"[|: -]+", line)]


def csv_data(rows):
    stream = io.StringIO(newline="")
    csv.writer(stream, lineterminator="\n").writerows(rows)
    return stream.getvalue()


def notebook(slug, examples):
    """Keep earlier examples in execution order so later cells inherit their state."""
    cells = []

    def markdown(source):
        cells.append(dict(cell_type="markdown", metadata={}, source=source))

    def code(source):
        cells.append(dict(cell_type="code", metadata={"tags": ["setup"]} if setup else {},
                          execution_count=None, outputs=[], source=source))

    groups = [(title, example_python(f"{slug}/{i}", body))
              for i, (title, body) in enumerate(worked_examples(examples), 1)]
    if not any(blocks for _, blocks in groups):
        return None
    setup = True
    markdown(f"# {slug.replace('-', ' ')}\n\nUse the XPP Lab Python package for this documentation version. "
             "Run the cells in order in a fresh working directory. Examples that export files write them there.")
    if slug == "auto-load":
        markdown("Create the saved diagram using the auto save example.")
        for source in python_sources((REFERENCE / "auto-save.md").read_text(encoding="utf-8")):
            code(source)
    elif slug == "rust":
        model = next(m[2] for m in FENCE.finditer(examples) if m[1] == "ode")
        markdown("Install the experimental Rust package or set XPPLAB_RUST_CLI to a local build.")
        code(f'from pathlib import Path\nPath("oscillator.ode").write_text({model!r}, encoding="utf-8")')
    elif slug == "auto-prepare":
        code('import xpplab as xs\nm = xs.load(xs.example("lecar.ode"))')
    elif slug in SETUP_MODELS:
        source = SETUP_MODELS[slug].read_text(encoding="utf-8")
        if slug == "builder":
            code('from pathlib import Path\nimport xpplab as xs\n'
                 f'Path("logistic.ode").write_text({source!r}, encoding="utf-8")')
        else:
            markdown("Prepare a full turn of the unit-frequency radial clock used to test this example.")
            code(f'import math\nimport xpplab as xs\nm = xs.Model.from_text({source!r})\n'
                 'm.run(total=math.tau, dt=math.tau/400)\nm.adjoint()')
    elif slug == "serve" or slug in routes.LIVE_WINDOW:
        markdown("Start the desktop app, load lecar.ode and enable its local server before connecting. "
                 "The following cells change that desktop session.")
    elif slug == "quit":
        markdown("Install the native desktop tools and put xpplab-batch on PATH. This example starts a separate batch process.")
    elif slug in COMMAND_INPUTS:
        if slug == "toolbox":
            markdown("Install the oscillator-returns toolbox in this notebook's interpreter before running its CLI.")
        for name, path in COMMAND_INPUTS[slug].items():
            code(f'from pathlib import Path\nPath({name!r}).write_text({path.read_text(encoding="utf-8")!r}, encoding="utf-8")')
    setup = False
    for title, blocks in groups:
        if blocks:
            markdown(f"## {title}")
            for source in blocks:
                code(source)
    return json.dumps(dict(nbformat=4, nbformat_minor=4, metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    }, cells=cells), ensure_ascii=False, indent=1) + "\n"


def syntax_tabs(markdown, slug):
    start = markdown.index("## Syntax\n") + len("## Syntax\n")
    end = markdown.index("## Description\n", start)
    syntax = markdown[start:end]
    command = FENCE.search(syntax)
    app, python = APP.search(syntax), PYTHON.search(syntax)
    app_text, python_text = OTHER_ROUTES.get(slug, ("", ""))
    if app:
        app_text = app[1]
    if python:
        python_text = python[1]
    if slug in NO_DATA:
        python_text += ("\n\nTo perform the desktop action from Python, send its command through "
                        "a [connected app session](serve.md).")
    if not (app_text and python_text and command):
        raise ValueError(f"{slug} needs a desktop, command and Python route")
    tabs = render_tabs(app_text, command[0], python_text)
    rest = syntax.replace(command[0], "", 1)
    rest = PYTHON.sub("", APP.sub("", rest)).strip()
    return markdown[:start] + "\n" + tabs + "\n\n" + (rest + "\n\n" if rest else "") + markdown[end:], app_text


def packaged_models(text, slug):
    names = {name for _, name in MODEL.findall(text)}
    for i, (_, body) in enumerate(worked_examples(EXAMPLES.search(text)[0]), 1):
        for block in example_python(f"{slug}/{i}", body):
            for name in re.findall(r'xs\.example\("([\w./-]+)"\)', block):
                names.add(name if name.endswith(".ode") else name + ".ode")
    return sorted(names)


def template_model(slug, text):
    filenames = {"new": "new-template.ode", "save": "fhn.ode", "study": "constant-slope.ode"}
    if slug not in filenames:
        return None
    sources = [node.value for block in python_sources(EXAMPLES.search(text)[0])
               for node in ast.walk(ast.parse(block))
               if isinstance(node, ast.Constant) and isinstance(node.value, str)
               and node.value.rstrip().endswith("\ndone")]
    if len(sources) != 1:
        raise ValueError(f"{slug} must contain one literal model template")
    return filenames[slug], sources[0].encode("utf-8")


def result_series():
    """Compute full series from the same model settings as the tested run and BVP pages."""
    import numpy as np
    import xpplab as xs

    with xs.load(xs.example("lecar.ode")) as m:
        for n, settings in enumerate(({}, {"iapp": .1, "total": 200}), 1):
            sol = m.run(**settings)
            yield "run", n, "Time", "Membrane potential V", ("T", "V", "W"), (sol.t, sol["V"], sol["W"])
    with xs.load(xs.example("cable.ode")) as m:
        m.set(total=1, dt=.01)
        killed = m.bvp()
        yield "bvp", 1, "Cable position", "Voltage V", ("x", "V", "V_exact", "VX"), (
            killed.t, killed["V"], np.sinh(1 - killed.t) / np.sinh(1), killed["VX"])
        m.set(a=0, b=1, V=1, VX=0)
        m.bvp()
        sealed = m.bvp(tolerance=1e-8)
        yield "bvp", 2, "Cable position", "Voltage V", ("x", "V", "V_exact", "VX"), (
            sealed.t, sealed["V"], np.cosh(1 - sealed.t) / np.cosh(1), sealed["VX"])


def on_files(files, config):
    from matplotlib import rc_context
    from matplotlib.figure import Figure
    from mkdocs.structure.files import File

    recorded_outcomes.cache_clear()
    records = recorded_outcomes()
    assets = {}
    for page in sorted(REFERENCE.glob("*.md")):
        text = page.read_text(encoding="utf-8")
        section = EXAMPLES.search(text)
        if not section:
            continue
        slug = page.stem
        if records["sources"].get(slug) != sha256(section[0].encode("utf-8")).hexdigest():
            raise ValueError(f"{page.name} worked examples changed; run python tools/reference_outcomes.py --write")
        book = notebook(slug, section[0])
        if book:
            assets[f"{slug}.ipynb"] = book
        for name in packaged_models(text, slug):
            if not re.fullmatch(r"(classics/)?[\w-]+\.ode", name):
                raise ValueError(f"{page.name}: unexpected model reference {name!r}")
            path = ROOT / ("examples" if name.startswith("classics/") else "engine/xppaut/ode") / name
            assets[f"models/{name}"] = path.read_bytes()
        template = template_model(slug, text)
        if template:
            name, content = template
            assets[f"models/{name}"] = content
        for index, (_, body) in enumerate(worked_examples(section[0]), 1):
            for tab, table in enumerate(TABLE.finditer(body), 1):
                rows = table_rows(table[0])
                assets[f"{slug}-{index}-table-{tab}.csv"] = csv_data(
                    [[cell.replace("−", "-") for cell in row] for row in rows])
            for n, model in enumerate((m for m in FENCE.finditer(body) if m[1] == "ode"), 1):
                assets[f"models/{slug}-{index}-{n}.ode"] = model[2].encode("utf-8")
    assets["models/pend.ani"] = (ROOT / "engine/xppaut/ode/pend.ani").read_bytes()
    for path in SETUP_MODELS.values():
        assets[f"models/{path.name}"] = path.read_bytes()
    for models in COMMAND_INPUTS.values():
        for name, source in models.items():
            assets[f"models/{name}"] = source.read_bytes()
    for key, rows in records["results"].items():
        assets[key.replace("/", "-") + "-results.csv"] = csv_data(
            [["Measure", "Observed value"]] + [[label, display_value(value)] for label, value in rows])
    for slug, number, x, y, header, data in result_series():
        stem = f"{slug}-{number}"
        assets[f"{stem}.csv"] = csv_data([header, *zip(*data)])
        for theme, bg, fg, line, mark in (("light", "white", "#242a34", "#184da7", "#9a420a"),
                                          ("dark", "#202635", "#e7edf7", "#90c1ff", "#ffcd96")):
            with rc_context({"text.color": fg, "axes.labelcolor": fg, "axes.edgecolor": fg,
                             "xtick.color": fg, "ytick.color": fg, "figure.facecolor": bg, "axes.facecolor": bg}):
                fig = Figure(figsize=(5, 2.8), dpi=130, layout="constrained")
                ax = fig.subplots()
                ax.plot(data[0], data[1], color=line, label="XPP Lab")
                if "V_exact" in header:
                    ax.plot(data[0][::8], data[2][::8], "o", ms=3, mfc=bg, mec=mark, label="Analytical")
                    ax.legend()
                ax.set(xlabel=x, ylabel=y)
                buf = io.BytesIO()
                fig.savefig(buf, format="png")
                assets[f"{stem}-{theme}.png"] = buf.getvalue()
    for name, content in assets.items():
        files.append(File.generated(config, f"reference/downloads/{name}", content=content))
    return files


def on_page_markdown(markdown, page, config, files):
    if not page.file.src_uri.startswith("reference/") or not EXAMPLES.search(markdown):
        return markdown
    slug = Path(page.file.src_uri).stem
    names = packaged_models(markdown, slug)
    template = template_model(slug, markdown)
    markdown, app_text = syntax_tabs(markdown, slug)
    markdown = MODEL.sub(lambda m: f"[{m[1]}](downloads/models/{m[2]}){{ download }}", markdown)
    section = EXAMPLES.search(markdown)
    source = section[0]
    links = [f"[Download {name}](downloads/models/{name}){{ download }}" for name in names]
    if template:
        name, _ = template
        links.append(f"[Download the example template ({name})](downloads/models/{name}){{ download }}")
    if slug == "kinescope-clear":
        links.append("Clearing the film and closing its Python figures requires no model file.")
    if slug == "python":
        links.append("Reading the Python interpreter details requires no model file.")
    for name in COMMAND_INPUTS.get(slug, {}):
        links.append(f"[Download the example input ({name})](downloads/models/{name}){{ download }}")
    if slug in SETUP_MODELS:
        name = SETUP_MODELS[slug].name
        links.append(f"[Download the notebook input model ({name})](downloads/models/{name}){{ download }}")
    if files.get_file_from_path(f"reference/downloads/{slug}.ipynb"):
        links.append(f"[Download the worked examples as a notebook](downloads/{slug}.ipynb){{ download }}")
    if slug == "ani":
        links.append("[Download pend.ani](downloads/models/pend.ani){ download }")
    if slug in NO_DATA:
        links.append(NO_DATA[slug])
    start = next(HEADING.finditer(source), None)
    output = [source[:start.start()] if start else "", *links]
    for index, (title, body) in enumerate(worked_examples(source), 1):
        for n, model in enumerate((m for m in FENCE.finditer(body) if m[1] == "ode"), 1):
            name = f"{slug}-{index}-{n}.ode"
            body = body.replace(model[0], model[0] + f"\n\n[Download this model](downloads/models/{name}){{ download }}", 1)
        tables = count(1)
        body = TABLE.sub(lambda m: m[0].rstrip() + "\n\n[Download the displayed table (CSV)]"
                         f"(downloads/{slug}-{index}-table-{next(tables)}.csv){{ download }}\n", body)
        key = f"{slug}/{index}"
        body = example_tabs(body, app_text, key)
        measures = recorded_outcomes()["results"].get(key)
        outcome = recorded_outcomes()["interface"].get(key)
        if measures:
            body += "\n\n| Measure | Observed value |\n|---|---|\n"
            for label, value in measures:
                body += f"| {label} | {display_value(value)} |\n"
            body += (f"\n[Download these results (CSV)](downloads/{slug}-{index}-results.csv)"
                     "{ download }\n")
        elif outcome:
            body += f"\n\n**Observed outcome.** {outcome}\n"
        if key == "figure/1":
            body += ("\n![Exported voltage trace and phase portrait](results/neuron-figure.png#only-light)\n"
                     "![Exported voltage trace and phase portrait](results/neuron-figure-dark.png#only-dark)\n\n"
                     "[Download the original figure at 600 dpi](results/neuron-figure.png){ download }\n")
        elif key == "annotate/1":
            alt = "Phase portrait with the example's label, arrow and marker"
            body += (f"\n![{alt}](results/annotated-phase.png#only-light)\n"
                     f"![{alt}](results/annotated-phase-dark.png#only-dark)\n")
        elif key == "kinescope-capture/1":
            body += "\n[Download the three-frame film (GIF)](results/neuron-film.gif){ download }\n"
        if slug in ("run", "bvp") and index <= 2:
            stem = f"{slug}-{index}"
            desc = ("Membrane potential versus simulation time" if slug == "run" else
                    "Cable voltage along its length with analytical values overlaid")
            body += (f"\n![{desc}](downloads/{stem}-light.png#only-light)\n"
                     f"![{desc}](downloads/{stem}-dark.png#only-dark)\n\n"
                     f"[Download the full computed series (CSV)](downloads/{stem}.csv){{ download }}\n")
        if start:
            output.append(f"### {title}")
        output.append(body.strip())
    return markdown[:section.start()] + "\n" + "\n\n".join(filter(None, output)) + "\n\n" + markdown[section.end():]

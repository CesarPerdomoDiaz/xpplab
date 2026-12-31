"""Build the gallery for the documentation website.

    python tools/make_gallery.py [--limit N]

- docs/gallery/index.md: the classic models of examples/classics, each with
  a figure made here by running the model with the xpplab package, its
  equations, and the description from the file's first lines.
- docs/gallery/xppaut.md: the example models that came with XPPAUT, each
  with a small plot.

Writes those pages and docs/gallery/img/*.png (not committed).
"""
import argparse
import inspect
import json
import re
import shutil
import sys
from functools import partial
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from markdown.extensions.toc import slugify, unique  # noqa: E402
import numpy as np  # noqa: E402

try:  # an installed package (with its engine) wins over the source tree
    import xpplab as xs
except ImportError:
    sys.path.insert(0, str(ROOT / "python" / "src"))
    import xpplab as xs

ODE = ROOT / "engine" / "xppaut" / "ode"
CLASSICS = ROOT / "examples" / "classics"
OUT = ROOT / "docs" / "gallery"
REPO = "https://github.com/CesarPerdomoDiaz/xpplab/blob/main/"
BLUE, RED, GREEN, YELLOW = "C0", "C3", "C2", "C1"


def describe(path: Path, limit: int = 4):
    """(title, description) from the comment lines that open a model."""
    lines = []
    for line in path.read_text(errors="replace").splitlines():
        s = line.strip()
        if not s.startswith("#"):
            if lines:
                break
            continue
        s = s.lstrip("#").strip()
        if s:
            lines.append(s)
        if limit and len(lines) >= limit:
            break
    return (lines[0] if lines else path.stem), " ".join(lines[1:])


def equations(path: Path) -> str:
    """The lines of a model that are not comments, options or 'done'."""
    keep = []
    for line in path.read_text().splitlines():
        s = line.strip()
        if s and not s.startswith(("#", "@")) and s != "done":
            keep.append(s)
    return "\n".join(keep)


# ---- The classics: one figure each ----------------------------------------

def axes(xlabel, ylabel, square=False):
    fig, ax = plt.subplots(figsize=(4.2, 3.2) if square else (4.6, 3.0), dpi=110)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(labelsize=8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return fig, ax


def phase(x, y, starts=None, skip=0.0, lw=0.7, *, m):
    """A phase-plane figure of variables x and y, from the model's own start
    or from several."""
    fig, ax = axes(x.lower(), y.lower(), square=True)
    for k, start in enumerate(starts or [{}]):
        sol = m.run(**start)
        keep = sol.t >= skip
        ax.plot(sol[x][keep], sol[y][keep], lw=lw,
                color=[BLUE, RED, GREEN, YELLOW][k % 4])
    return fig


def series(names, labels=None, *, m):
    fig, ax = axes("t", "")
    sol = m.run()
    for k, n in enumerate(names):
        ax.plot(sol.t, sol[n], lw=1.2, color=[BLUE, RED, GREEN, YELLOW][k % 4],
                label=(labels or names)[k])
    if len(names) > 1:
        ax.legend(fontsize=8, frameon=False)
    else:
        ax.set_ylabel((labels or names)[0])
    return fig


def scatter(x, y, skip=100, *, m):
    fig, ax = axes(x.lower(), y.lower(), square=True)
    sol = m.run()
    ax.plot(sol[x][skip:], sol[y][skip:], ",", color=BLUE)
    return fig


def space_time(prefix, n, length, xlabel="x", *, m):
    """u(x, t) of a model with variables prefix1..prefixn, as an image."""
    fig, ax = axes(xlabel, "t")
    sol = m.run()
    u = np.array([sol[f"{prefix}{j}"] for j in range(1, n + 1)]).T
    im = ax.imshow(u, origin="lower", aspect="auto", cmap="inferno",
                   extent=[0, length, sol.t[0], sol.t[-1]])
    fig.colorbar(im, ax=ax, label="u")
    return fig


def logistic_diagram(m):
    """The long-run values of the logistic map against r: one run for each
    r, the first 300 steps dropped."""
    fig, ax = axes("r", "x")
    rs, xs_ = [], []
    for r in np.linspace(2.6, 4.0, 400):
        sol = m.run(r=float(r), total=400)
        tail = sol["X"][300:]
        rs.append(np.full(len(tail), r))
        xs_.append(tail)
    ax.plot(np.concatenate(rs), np.concatenate(xs_), ",", color=BLUE, alpha=0.6)
    return fig


def kuramoto(m):
    fig, ax = axes("t", "order parameter r")
    for K, color in ((0.2, RED), (2.0, BLUE)):
        sol = m.run(K=K)
        ax.plot(sol.t, sol["r"], lw=1.2, color=color, label=f"K = {K:g}")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=8, frameon=False)
    return fig


def budworm(m):
    fig, ax = axes("t", "Budworm density u")
    for start, color in [(1.99, BLUE), (2.01, RED)]:
        sol = m.run(u=start)
        ax.plot(sol.t, sol["U"], label=f"u(0) = {start}", lw=1.5, color=color)
    ax.axhline(2, ls="--", lw=1, color="0.5", label="Unstable threshold")
    ax.legend(fontsize=8, frameon=False, loc="center right")
    return fig


def mackey_glass(m):
    fig, ax = axes("x(t)", "x(t - 17)", square=True)
    sol = m.run()
    lag = int(round(17 / (sol.t[1] - sol.t[0])))
    x = sol["X"][2000:]
    ax.plot(x[lag:], x[:-lag], lw=0.6, color=BLUE)
    return fig


def ornstein_uhlenbeck(m):
    fig, ax = axes("t", "x")
    m.set(seed=125)
    for k in range(4):
        sol = m.run()
        ax.plot(sol.t, sol["X"], lw=0.6, color="0.65")
    ens = m.ensemble(400)
    t, mean = ens.mean.t, ens.mean["X"]
    sd = ens.std["X"]
    ax.fill_between(t, mean - sd, mean + sd, color=BLUE, alpha=0.2, lw=0)
    ax.plot(t, mean, lw=1.4, color=BLUE)
    return fig


def kepler(m):
    fig, ax = axes("x", "y", square=True)
    sol = m.run()
    ax.plot(sol["X"], sol["Y"], lw=1.0, color=BLUE)
    ax.plot([0], [0], "o", color=YELLOW, ms=9)
    ax.set_aspect("equal")
    return fig


ROSETTE = [{"th": a, "w": 0.0} for a in (0.5, 1.5, 2.5, 3.1)]
ORBITS = [{"x": a, "y": 1.0} for a in (1.2, 1.6, 2.0, 2.6)]

#: file stem -> (how its figure is drawn, the caption under it)
FIGURES = {
    "toggle_switch": (partial(phase, "X", "Y", starts=[{"x": .2, "y": 3}, {"x": 3, "y": .2}]),
                      "Exchanging the initial levels selects the other stable equilibrium."),
    "repressilator": (partial(series, ["X", "Y", "Z"], ["x", "y", "z"]),
                      "The three components oscillate in sequence."),
    "goodwin": (partial(series, ["X", "Y", "Z"], ["x", "y", "z"]),
                "With a above its Hopf value the negative feedback loop oscillates."),
    "lorenz": (partial(phase, "X", "Z", lw=0.4), "The butterfly: x against z."),
    "rossler": (partial(phase, "X", "Y", skip=50, lw=0.4), "x against y, after the transient."),
    "chua": (partial(phase, "X", "Y", skip=20, lw=0.3), "The double scroll: x against y."),
    "vanderpol": (partial(phase, "X", "Y", starts=[{"x": 0.1, "y": 0.0}, {"x": 3.0, "y": 3.0}], lw=1.0),
                  "A start inside and a start outside end on the same cycle."),
    "duffing": (partial(phase, "X", "Y", skip=50, lw=0.3), "x against its velocity: the mass visits both wells."),
    "pendulum": (partial(phase, "TH", "W", starts=ROSETTE, lw=0.8),
                 "Four swings with friction, each spiralling in to rest."),
    "oscillator": (partial(series, ["X"], ["x"]), "The ringing dies away."),
    "budworm": (budworm,
                "A change of 0.02 in the starting density separates recovery from an outbreak."),
    "lotka_volterra": (partial(phase, "X", "Y", starts=ORBITS, lw=1.0),
                       "Rabbits against foxes: a closed curve for each start."),
    "sir": (partial(series, ["S", "I", "R"], ["susceptible", "infected", "recovered"]),
            "One outbreak: the infected rise, peak when s = 0.4, and fade."),
    "logistic_map": (logistic_diagram, "Where the population ends up, for each growth rate r."),
    "henon": (partial(scatter, "X", "Y"), "20 000 points of one orbit."),
    "fitzhugh_nagumo": (partial(series, ["V", "W"], ["v", "w"]), "Repetitive firing at I = 0.5."),
    "hodgkin_huxley": (partial(series, ["V"], ["v (mV)"]), "A train of action potentials at I = 10."),
    "hindmarsh_rose": (partial(series, ["X"], ["x"]), "Bursts of two spikes at I = 2."),
    "wilson_cowan": (partial(phase, "U", "V", lw=1.0),
                     "At drive 0.08 the excitatory and inhibitory rates approach a cycle. Try −0.08 for damped oscillations."),
    "brusselator": (partial(phase, "X", "Y", lw=1.0), "The start spirals out to the limit cycle."),
    "selkov": (partial(phase, "X", "Y", lw=1.0), "At b = 0.6 the fixed point is unstable and the start winds out to a cycle."),
    "heat": (partial(space_time, "U", 49, 1.0), "Temperature along the rod as time goes up."),
    "kuramoto": (kuramoto, "Weak coupling leaves them apart; strong coupling locks them."),
    "mackey_glass": (mackey_glass, "The count now against the count 17 time units ago."),
    "kepler": (kepler, "The orbit, with the sun at one focus."),
    "ornstein_uhlenbeck": (ornstein_uhlenbeck,
                           "Four runs (grey), and the mean of 400 with one standard "
                           "deviation either side."),
    "bouncing_ball": (partial(series, ["H"], ["height"]), "Each bounce lasts 0.8 of the one before."),
    "fisher_wave": (partial(space_time, "U", 100, 50.0), "The front advances at a steady speed, close to 2."),
}

#: file stem -> the model's equations as LaTeX, for the website
EQUATIONS = {
    "toggle_switch": r"\dot x = a/(1+y^2)-x,\qquad \dot y=b/(1+x^2)-y",
    "repressilator": r"\dot x = h(z)-x,\quad \dot y=h(x)-y,\quad \dot z=h(y)-z,\quad h(s)=a/(1+s^3)",
    "goodwin": r"\dot x = a/(1+z^n)-x,\qquad \dot y=x-y,\qquad \dot z=y-z",
    "lorenz": r"""\begin{aligned}
\dot x &= \sigma\,(y - x)\\
\dot y &= x\,(r - z) - y\\
\dot z &= x y - b z
\end{aligned}
\qquad \sigma = 10,\; r = 28,\; b = \tfrac{8}{3}""",
    "rossler": r"""\begin{aligned}
\dot x &= -y - z\\
\dot y &= x + a y\\
\dot z &= b + z\,(x - c)
\end{aligned}
\qquad a = 0.2,\; b = 0.2,\; c = 5.7""",
    "chua": r"""\begin{aligned}
\dot x &= \alpha\,\bigl(y - x - f(x)\bigr)\\
\dot y &= x - y + z\\
\dot z &= -\beta y
\end{aligned}
\qquad f(x) = m_1 x + \tfrac12 (m_0 - m_1)\bigl(|x + 1| - |x - 1|\bigr)""",
    "vanderpol": r"""\ddot x - \mu\,(1 - x^2)\,\dot x + x = 0, \qquad \mu = 1""",
    "duffing": r"""\ddot x + \delta\,\dot x - x + x^3 = \gamma \cos \omega t,
\qquad \delta = 0.3,\; \gamma = 0.5,\; \omega = 1.2""",
    "pendulum": r"""\ddot\theta + c\,\dot\theta + \sin\theta = u, \qquad c = 0.1,\; u = 0""",
    "oscillator": r"""m\,\ddot x + c\,\dot x + k\,x = 0, \qquad m = 1,\; k = 1,\; c = 0.2""",
    "budworm": r"\dot u = r u (1-u/k)-\frac{u^2}{1+u^2}",
    "lotka_volterra": r"""\begin{aligned}
\dot x &= a x - b x y\\
\dot y &= -c y + d x y
\end{aligned}
\qquad a = b = c = d = 1""",
    "sir": r"""\begin{aligned}
\dot s &= -\beta s i\\
\dot i &= \beta s i - \gamma i\\
\dot r &= \gamma i
\end{aligned}
\qquad \beta = 0.5,\; \gamma = 0.2""",
    "logistic_map": r"""x_{n+1} = r\,x_n\,(1 - x_n)""",
    "henon": r"""\begin{aligned}
x_{n+1} &= 1 - a x_n^2 + y_n\\
y_{n+1} &= b x_n
\end{aligned}
\qquad a = 1.4,\; b = 0.3""",
    "fitzhugh_nagumo": r"""\begin{aligned}
\dot v &= v - \tfrac{1}{3} v^3 - w + I\\
\dot w &= \varepsilon\,(v + a - b w)
\end{aligned}
\qquad I = 0.5,\; a = 0.7,\; b = 0.8,\; \varepsilon = 0.08""",
    "hodgkin_huxley": r"""\begin{aligned}
C\,\dot v &= I - g_{\mathrm{Na}}\, m^3 h\,(v - E_{\mathrm{Na}})
             - g_{\mathrm{K}}\, n^4 (v - E_{\mathrm{K}}) - g_{L}\,(v - E_{L})\\
\dot m &= \alpha_m(v)\,(1 - m) - \beta_m(v)\,m\\
\dot h &= \alpha_h(v)\,(1 - h) - \beta_h(v)\,h\\
\dot n &= \alpha_n(v)\,(1 - n) - \beta_n(v)\,n
\end{aligned}""",
    "hindmarsh_rose": r"""\begin{aligned}
\dot x &= y - a x^3 + b x^2 - z + I\\
\dot y &= c - d x^2 - y\\
\dot z &= r\,(s\,(x - x_R) - z)
\end{aligned}
\qquad I = 2,\; r = 0.006""",
    "wilson_cowan": r"""\begin{aligned}
\dot u &= -u + S(12(u-1/4)-8(v-1/4)+p)\\
\dot v &= -v + S(8(u-1/4)-4(v-1/4)/3+q)\\
S(z) &= 1/(1+3\exp(-z))
\end{aligned}
\qquad p = 0.08,\quad q = 0""",
    "brusselator": r"""\begin{aligned}
\dot x &= a - (b + 1)\,x + x^2 y\\
\dot y &= b x - x^2 y
\end{aligned}
\qquad a = 1,\; b = 3""",
    "selkov": r"""\begin{aligned}
\dot x &= -x + a y + x^2 y\\
\dot y &= b - a y - x^2 y
\end{aligned}
\qquad a = 0.1,\; b = 0.6""",
    "heat": r"""\frac{\partial u}{\partial t} = D\,\frac{\partial^2 u}{\partial x^2},
\qquad u(0, t) = u(1, t) = 0""",
    "kuramoto": r"""\dot\theta_j = \omega_j + \frac{K}{N} \sum_{k=1}^{N} \sin(\theta_k - \theta_j),
\qquad r\,e^{i\psi} = \frac{1}{N} \sum_{k=1}^{N} e^{i\theta_k}, \qquad N = 10""",
    "mackey_glass": r"""\dot x(t) = \beta\,\frac{x(t - \tau)}{1 + x(t - \tau)^{n}} - \gamma\,x(t),
\qquad \beta = 0.2,\; \gamma = 0.1,\; n = 10,\; \tau = 17""",
    "kepler": r"""\ddot{\mathbf r} = -\frac{\mathbf r}{|\mathbf r|^{3}},
\qquad E = \tfrac12 |\dot{\mathbf r}|^2 - \frac{1}{|\mathbf r|},
\qquad L = x\,\dot y - y\,\dot x""",
    "bouncing_ball": r"""\ddot h = -g, \qquad \dot h \to -e\,\dot h \ \text{ when } h = 0,
\qquad g = 9.81,\; e = 0.8""",
    "fisher_wave": r"""\frac{\partial u}{\partial t} = \frac{\partial^2 u}{\partial x^2} + u\,(1 - u)""",
    "ornstein_uhlenbeck": r"""dx = -\theta\,x\,dt + \sigma\,dW, \qquad \theta = 1,\; \sigma = 0.5""",
}

#: titles as they are written, where the model file keeps to plain letters
TITLES = {"rossler": "The Rössler attractor", "henon": "The Hénon map"}

#: the order of the gallery, by subject
SECTIONS = [
    ("Chaos", ["lorenz", "rossler", "chua", "duffing", "logistic_map", "henon", "mackey_glass"]),
    ("Oscillators", ["oscillator", "pendulum", "vanderpol", "brusselator", "selkov", "kuramoto"]),
    ("Life", ["lotka_volterra", "budworm", "sir", "fitzhugh_nagumo", "hodgkin_huxley",
              "hindmarsh_rose", "wilson_cowan", "toggle_switch", "repressilator", "goodwin"]),
    ("Mechanics and waves", ["kepler", "bouncing_ball", "heat", "fisher_wave"]),
    ("Noise", ["ornstein_uhlenbeck"]),
]


def model_cell(model):
    source = model.read_text(encoding="utf-8").replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    return 'model_text = """\\\n' + source + '"""'


def write_notebook(destination, cells):
    notebook = {
        "nbformat": 4, "nbformat_minor": 4,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python",
                                    "name": "python3"}},
        "cells": [{"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True),
                   **({"execution_count": None, "outputs": []} if kind == "code" else {})}
                  for kind, source in cells],
    }
    destination.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n",
                           encoding="utf-8")


def classic_notebook(destination, title, caption, model, draw):
    """Include the actual plot function and its arguments so the download works offline."""
    recipe = draw if isinstance(draw, partial) else partial(draw)
    arguments = [repr(arg) for arg in recipe.args]
    arguments.extend(f"{key}={value!r}" for key, value in recipe.keywords.items())
    arguments.append("m=model")
    call = f"{recipe.func.__name__}({', '.join(arguments)})"
    write_notebook(destination, [
        ("markdown", f"# {title}\n\n{caption}\n\nRun the cells in a Python environment "
         "with `xpplab`, `numpy` and `matplotlib` installed. The model and the figure "
         "recipe are included below. Edit them and rerun to explore."),
        ("code", "import matplotlib.pyplot as plt\nimport numpy as np\nimport xpplab as xs"),
        ("code", model_cell(model)),
        ("code", f"BLUE, RED, GREEN, YELLOW = {BLUE!r}, {RED!r}, {GREEN!r}, {YELLOW!r}\n\n"
         + inspect.getsource(axes).rstrip()),
        ("code", inspect.getsource(recipe.func).rstrip()),
        ("code", f"with xs.Model.from_text(model_text, name={model.name!r}) as model:\n"
         f"    fig = {call}\nfig.tight_layout(pad=0.4)\nplt.show()"),
    ])


def first_model_notebook(destination):
    write_notebook(destination, [
        ("markdown", "# Build a first model\n\nCompare two logistic growth curves. "
         "Run all cells with xpplab, NumPy and Matplotlib installed."),
        ("code", "import matplotlib.pyplot as plt\nimport numpy as np\nimport xpplab as xs"),
        ("code", model_cell(ROOT / "docs" / "learn" / "files" / "logistic.ode")),
        ("code", """with xs.Model.from_text(model_text, name="logistic.ode") as model:
    original = model.run()
    edited = model.run(rate=1.25, x=.75)"""),
        ("code", """fig, ax = plt.subplots()
for label, run, rate, initial in [("Original", original, .5, 1), ("Edited", edited, 1.25, .75)]:
    exact = 3 / (1 + (3 / initial - 1) * np.exp(-rate * run.t))
    np.testing.assert_allclose(run["X"], exact, rtol=0, atol=2e-5)
    ax.plot(run.t, run["X"], label=label)
ax.set(xlabel="Time", ylabel="Population")
ax.legend()
plt.show()"""),
        ("code", """print("Time  Original  Edited")
for i in [0, 100, 200]:
    print(f'{original.t[i]:.0f}     {original["X"][i]:.6f}  {edited["X"][i]:.6f}')"""),
    ])


def hoop_notebook(destination):
    write_notebook(destination, [
        ("markdown", "# A bead on a rotating hoop / Una cuenta en un aro giratorio\n\n"
         "Use xpplab, NumPy and Matplotlib. The angle is measured from the bottom. "
         "El ángulo se mide desde la vertical hacia abajo. "
         "Compare the late angles with the equilibria. Compara los ángulos finales con los equilibrios."),
        ("code", "import numpy as np\nimport matplotlib.pyplot as plt\nimport xpplab as xs"),
        ("code", model_cell(ROOT / "docs" / "learn" / "files" / "hoop.ode")),
        ("code", """starts = [-0.1, 0, 0.1]
with xs.Model.from_text(model_text, name="hoop.ode") as model:
    runs = [model.run(th=x, v=0, spin=2) for x in starts]
    endpoints = model.sweep_grid("spin", [0.5, 2], "th", starts, measure=lambda run: run["TH"][-1])
np.testing.assert_allclose(endpoints, [[0, -np.pi/3], [0, 0], [0, np.pi/3]], atol=2e-6, rtol=0)
print(endpoints)"""),
        ("markdown", "An exactly centered bead stays at the unstable equilibrium for spin = 2. "
         "Con spin = 2 la cuenta centrada permanece en el equilibrio inestable. "
         "The effective energy decreases with drag. El rozamiento disipa energía."),
        ("code", """fig, (angle, energy) = plt.subplots(2, 1, sharex=True, figsize=(7, 5))
for start, run in zip(starts, runs):
    th, v = run["TH"], run["V"]
    e = 0.5*v**2 + 1 - np.cos(th) - np.sin(th)**2
    angle.plot(run.t, th, label=f"TH(0) = {start}")
    energy.plot(run.t, e)
angle.legend()
angle.set_ylabel("TH [rad]")
energy.set(xlabel="Dimensionless time / Tiempo adimensional", ylabel="E")
fig.tight_layout()
plt.show()"""),
    ])


def classic_image(name, title):
    return (f"![{title}](img/classic-{name}.png#only-light)"
            f"![{title}](img/classic-{name}-dark.png#only-dark)")


def run_tabs(name):
    stochastic = name == "ornstein_uhlenbeck"
    seed_note = " Enter `set seed=125` in the command window before choosing **Run**." if stochastic else ""
    return [
        '??? example "Run the model and export a trajectory"', "",
        '    === "In the app"', "",
        f"        Use **File > Open** to load the downloaded **{name}.ode**.{seed_note} Choose **Run**. "
        f"Use **File > Export data as CSV or MAT** and save **{name}.csv**.", "",
        '    === "Command"', "",
        "        In the command window, open the downloaded model by its path. "
        "These commands use its filename when it is in the current model folder.", "",
        f"        ```text {{ #classic-{name}-command }}", f"        open {name}.ode",
        *(["        set seed=125"] if stochastic else []), "        run",
        f"        export {name}.csv", "        ```", "",
        '    === "Python"', "",
        "        Run in the folder containing the downloaded model.", "",
        f"        ```python {{ #classic-{name}-python }}", "        import xpplab as xs", "",
        f'        with xs.load("{name}.ode") as model:',
        *(["            model.set(seed=125)"] if stochastic else []),
        f'            model.run().to_csv("{name}.csv")', "        ```", "",
    ]


def classics_page():
    downloads = OUT / "models"
    downloads.mkdir(parents=True, exist_ok=True)
    notebooks = OUT / "notebooks"
    notebooks.mkdir(parents=True, exist_ok=True)
    first_model_notebook(notebooks / "first-model.ipynb")
    hoop_notebook(notebooks / "rotating-hoop.ipynb")
    lines = ["# Gallery", "",
             "Classic dynamical systems, each ready to run. In the app they are "
             "under **Models > Classics**; in Python, "
             "`xs.load(xs.example(\"classics/lorenz\"))`. Every figure on this "
             "page is made by running the model file shown, with its own "
             "settings. Download its model to explore it in the app, or run its "
             "notebook to repeat the figure with the same initial conditions, "
             "parameter sweeps and plotted variables.", "",
             "The example models that came with XPPAUT are on "
             "[their own page](xppaut.md).", ""]
    done = 0
    # At a glance: a card per model, which links its section below (#125).
    cards = ['<div class="grid cards gallery" markdown>', ""]
    anchors = {}
    used = {slugify("Gallery", "-")}
    for section, names in SECTIONS:
        unique(slugify(section, "-"), used)
        for name in names:
            title = TITLES.get(name, describe(CLASSICS / f"{name}.ode", limit=0)[0])
            # The original gallery used Markdown heading slugs.
            anchor = anchors[name] = unique(slugify(title, "-"), used)
            cards += [f"-   [{classic_image(name, title)}](#{anchor})", "",
                      f"    **[{title}](#{anchor})**  ", f"    {section}", ""]
    lines += cards + ["</div>", ""]
    for section, names in SECTIONS:
        lines += [f"## {section}", ""]
        for name in names:
            path = CLASSICS / f"{name}.ode"
            shutil.copyfile(path, downloads / path.name)
            draw, caption = FIGURES[name]
            title, about = describe(path, limit=0)
            # Multiplication in the model notes must survive Markdown emphasis.
            about = about.replace("*", r"\*")
            title = TITLES.get(name, title)
            for style, suffix in (("default", ""), ("dark_background", "-dark")):
                with plt.style.context(style), xs.load(path) as m:
                    fig = draw(m=m)
                    fig.tight_layout(pad=0.4)
                    fig.savefig(OUT / "img" / f"classic-{name}{suffix}.png")
                    plt.close(fig)
            classic_notebook(notebooks / f"{name}.ipynb", title, caption, path, draw)
            lines += [f"### {title} {{#{anchors[name]}}}", "",
                      classic_image(name, title), "",
                      f"*{caption}*", "", about, "",
                      "$$", EQUATIONS[name], "$$", "",
                      f'??? note "The model file: {name}.ode"', "",
                      "    ```ode",
                      *("    " + line for line in equations(path).splitlines()),
                      "    ```", "",
                      f"[Download {name}.ode](models/{name}.ode){{ download=\"{name}.ode\" }} · "
                      f"[Download figure notebook](notebooks/{name}.ipynb){{ download=\"{name}.ipynb\" }} · "
                      f"[Source]({REPO}examples/classics/{name}.ode)", "",
                      f"<!-- xpplab-model: {name}.ode -->", "",
                      *run_tabs(name)]
            done += 1
    missing = sorted(p.stem for p in CLASSICS.glob("*.ode")
                     if p.stem not in {n for _, ns in SECTIONS for n in ns}
                     or p.stem not in EQUATIONS)
    if missing:
        raise SystemExit(f"classics not in the gallery: {missing}")
    (OUT / "index.md").write_text("\n".join(lines), encoding="utf-8")
    return done


# ---- XPPAUT's own examples -------------------------------------------------

def run_outcome(sol, diagnostics, failure):
    status = diagnostics.get("status")
    label = {
        "completed": "Completed", "bound": "Stopped at a bound", "failed": "Solver failed",
        "section": "Stopped on a section", "event": f"Stopped at event {diagnostics.get('event')}",
    }.get(status)
    if label is None:
        if failure:
            label = "Solver failed"
        elif getattr(sol, "failure", None):
            label = "Stopped early"
        elif getattr(sol, "event", 0):
            label = f"Stopped at event {sol.event}"
        else:
            label = "Solver status unavailable"
    details = [f"**{label}.**"]
    if diagnostics.get("solver_time") is not None:
        details.append(f"Solver t = {diagnostics['solver_time']:.7g}, "
                       f"requested t = {diagnostics['requested_end_time']:.7g}.")
    message = diagnostics.get("message") or failure or getattr(sol, "failure", None)
    if message:
        # The structured snapshot already supplies the stopping time.
        if diagnostics and message.startswith("Integration incomplete at t=") and ": " in message:
            message = message.split(": ", 1)[1]
        details.append(message[0].upper() + message[1:].rstrip(".") + ".")
    return details


def upstream_result(load_model):
    """Run the original source and retain finite output and the solver outcome separately."""
    try:
        model = load_model()
    except xs.EngineError as error:
        return None, f"**Model unavailable.** {error.args[0]}", None, None

    with model:
        variables, params = list(model.variables), list(model.parameters)
        failure = None
        solver_detail = ""
        try:
            sol = model.run()
            diagnostics = getattr(sol, "diagnostics", None) or {}
        except xs.EngineError as error:
            failure = error.args[0]
            diagnostics = getattr(error, "diagnostics", None) or {}
            messages = [line.strip() for line in error.log.splitlines()
                        if line.strip() and line.strip() != failure]
            if messages:
                solver_detail = messages[-1]
            try:
                sol = model.last_run()
            except xs.EngineError:
                sol = None
        details = run_outcome(sol, diagnostics, failure)
        if solver_detail:
            details.append(solver_detail.rstrip(".") + ".")

        cols = [name for name in variables if sol is not None and name in sol.columns][:3]
        count = 0
        if cols:
            finite = np.isfinite(sol.t)
            for name in cols:
                finite &= np.isfinite(sol[name])
            # A divergent tail must not be joined to later finite values.
            bad = np.flatnonzero(~finite)
            count = int(bad[0]) if len(bad) else len(finite)
        if not count:
            details.append("No finite samples available for the preview.")
            return None, " ".join(details), variables, params

        t = sol.t[:count]
        # The T column of a period map holds return intervals.
        xlabel = "return interval" if model.get("POIMAP") == 3 else "t"
        if count == 1:
            details.append(f"Preview shows one finite sample at {xlabel} = {t[0]:.7g}.")
        else:
            details.append(f"Preview shows {count} finite samples "
                           f"from {xlabel} = {t[0]:.7g} through {xlabel} = {t[-1]:.7g}.")
        if count < len(sol.t):
            details.append(f"The stored output has {len(sol.t)} samples including nonfinite values.")
        columns = {name: sol[name][:count] for name in cols}
        return (xlabel, t, columns), " ".join(details), variables, params


def upstream_figure(data):
    xlabel, t, columns = data
    fig, ax = plt.subplots(figsize=(3.2, 1.9), dpi=80)
    for name, values in columns.items():
        ax.plot(t, values, lw=1.1, marker="o" if len(t) == 1 else None, label=name)
    ax.set_xlabel(xlabel, fontsize=7)
    ax.tick_params(labelsize=6)
    if len(columns) > 1:
        ax.legend(fontsize=6, loc="upper right", frameon=False)
    fig.tight_layout(pad=0.3)
    return fig


def upstream_notebook(path, destination, outcome, external):
    cells = [
        ("markdown", f"# {path.name}\n\nRun all cells with xpplab, NumPy and Matplotlib installed. "
         "The complete original model is embedded below.\n\n"
         f"**Gallery run**\n\n{outcome}" + (f"\n\n{external}" if external else "")),
        ("code", "import matplotlib.pyplot as plt\nimport numpy as np\nimport xpplab as xs"),
        ("code", model_cell(path)),
        ("markdown", "## Compute the stored trajectory\n\nThe solver can reach its requested end, "
         "stop at an event or retain only an initial segment. The following cells report what "
         "your installed engine returned and draw the available finite data."),
        ("code", inspect.getsource(run_outcome).rstrip()),
        ("code", inspect.getsource(upstream_result).rstrip()),
        ("code", inspect.getsource(upstream_figure).rstrip()),
        ("code", f"data, outcome, variables, parameters = upstream_result(\n"
         f"    lambda: xs.Model.from_text(model_text, name={path.name!r})\n)\n"
         'print(outcome.replace("**", ""))\n'
         "fig = upstream_figure(data) if data is not None else None\n"
         "if fig is not None:\n    plt.show()"),
    ]
    write_notebook(destination, cells)


def upstream_tabs(name, anchor):
    return [
        '??? example "Run this original model"', "",
        '    === "In the app"', "",
        f"        Use **File > Open** to load **{name}.ode**. Inspect the stored samples in "
        "**Data** and the solve outcome in the command window. Save the data with "
        "**File > Export data as CSV or MAT**.", "",
        '    === "Command"', "",
        "        Run in the directory containing the downloaded model. The batch app opens "
        "the model, performs its initial integration and exports the stored samples.", "",
        f"        ```sh {{ #xppaut-{anchor}-command }}", f'        xpplab-batch "{name}.ode" -c "export trajectory.csv"',
        "        ```", "",
        '    === "Python"', "",
        "        Open the downloaded file. On a solver failure, inspect its message and the "
        "retained samples before using the CSV.", "",
        f"        ```python {{ #xppaut-{anchor}-python }}", "        import xpplab as xs", "",
        f'        with xs.load("{name}.ode") as model:',
        "            try:", "                run = model.run()",
        "            except xs.EngineError as error:", "                print(error)",
        "                run = model.last_run()",
        '            print(getattr(run, "diagnostics", None) or "No ordinary solver status reported.")',
        '            run.to_csv("trajectory.csv")', "        ```", "",
    ]


def xppaut_page(limit):
    index = json.loads((ROOT / "tests" / "golden" / "index.json").read_text())
    downloads = OUT / "models" / "xppaut"
    downloads.mkdir(parents=True, exist_ok=True)
    notebooks = OUT / "notebooks" / "xppaut"
    notebooks.mkdir(parents=True, exist_ok=True)
    entries = []
    for path in sorted(ODE.glob("*.ode"), key=lambda p: p.name.lower()):
        info = index.get(f"ode/{path.stem}", {})
        if info.get("status") != "ok" or info.get("seconds", 99) > 3:
            continue
        data, outcome, variables, params = upstream_result(lambda: xs.load(path))
        external = ""
        if re.search(r"^\s*export\s*\{", path.read_text(encoding="utf-8"), flags=re.I | re.M):
            external = ("This model declares an external XPPAUT callback. The preview and notebook "
                        "run the model with the callback inactive. Reproducing the externally "
                        "coupled experiment requires the corresponding library and function.")
        if data is not None:
            for style, suffix in (("default", ""), ("dark_background", "-dark")):
                with plt.style.context(style):
                    fig = upstream_figure(data)
                    fig.savefig(OUT / "img" / f"{path.stem}{suffix}.png")
                    plt.close(fig)
        upstream_notebook(path, notebooks / f"{path.stem}.ipynb", outcome, external)
        entries.append((path, data is not None, outcome, variables, params, external))
        if limit and len(entries) >= limit:
            break
    lines = ["# XPPAUT's example models", "",
             f"These {len(entries)} models from the XPPAUT distribution include a local model "
             "download and the outcome of the gallery run. Plots show the available finite "
             "samples of the first variables. The solver can stop between saved samples. Open any of "
             "them from the app's **Models** window, or in Python with "
             "`xs.load(xs.example(\"name.ode\"))`. The "
             "[gallery](index.md) has the classic systems.", "",
             '<div class="gallery-filter" data-gallery-filter hidden>',
             '  <label for="model-filter">Filter models</label>',
             '  <input id="model-filter" type="search" aria-controls="xppaut-gallery">',
             '  <span role="status"></span>',
             '</div>', "",
             '<div id="xppaut-gallery" class="grid cards gallery" markdown>', ""]
    used = {slugify("XPPAUT's example models", "-")}
    for path, plotted, outcome, variables, params, external in entries:
        shutil.copyfile(path, downloads / path.name)
        title, rest = describe(path)
        about = " ".join(x for x in (title if title != path.stem else "", rest) if x)
        anchor = unique(slugify(path.stem, "-"), used)
        stem = quote(path.stem)
        preview = (f"![{path.stem}](img/{stem}.png#only-light)"
                   f"![{path.stem}](img/{stem}-dark.png#only-dark)") if plotted else "Preview unavailable"
        lines += [f"-   {preview}", "",
                  f"    **{path.stem}** · [Download {path.name}](models/xppaut/{stem}.ode)"
                  f'{{ download="{path.name}" }} · [Notebook](notebooks/xppaut/{stem}.ipynb)'
                  f'{{ download="{path.stem}.ipynb" }} · [Source]({REPO}engine/xppaut/ode/{stem}.ode)',
                  f"    {{ #{anchor} }}", "",
                  f"    {outcome}", "",
                  f"    {about or 'No description in the file.'}", ""]
        if variables is not None:
            lines += [f"    Variables: {', '.join(variables[:10]) or 'none'}"
                      f"{' ...' if len(variables) > 10 else ''}. "
                      f"Parameters: {', '.join(params[:10]) or 'none'}"
                      f"{' ...' if len(params) > 10 else ''}.", ""]
        if external:
            lines += [f"    {external}", ""]
        lines += ["    " + line if line else "" for line in upstream_tabs(path.stem, anchor)]
    lines += ["</div>", ""]
    (OUT / "xppaut.md").write_text("\n".join(lines), encoding="utf-8")
    return len(entries)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    notebooks = OUT / "notebooks"
    notebooks.mkdir(parents=True, exist_ok=True)
    for name in ("05_map_cobweb.ipynb", "06_step_refinement.ipynb"):
        shutil.copyfile(ROOT / "notebooks" / name, notebooks / name)
    print(f"gallery: {classics_page()} classics, {xppaut_page(args.limit)} of XPPAUT's models")


if __name__ == "__main__":
    main()

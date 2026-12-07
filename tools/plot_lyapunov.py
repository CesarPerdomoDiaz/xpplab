"""Regenerate the full-spectrum development figure from the shared engine."""
from pathlib import Path

import numpy as np
from matplotlib.figure import Figure
import xpplab as xs


ROOT = Path(__file__).resolve().parents[1]


def main():
    with xs.load(ROOT / "examples/classics/lorenz.ode") as model:
        history = model.lyapunov_spectrum(150, transient=20, interval=.25)
    elapsed = history["elapsed"]
    rates = np.array([history[f"lambda{i}"] for i in (1, 2, 3)])
    colors = ("#0072b2", "#b56300", "#534a83")
    fig = Figure(figsize=(8, 4.7), layout="constrained")
    grid = fig.add_gridspec(3, 2, width_ratios=(1.65, 1))
    for i, rate in enumerate(rates):
        ax = fig.add_subplot(grid[i, 0])
        ax.plot(elapsed, rate, color=colors[i], linewidth=1.2)
        ax.set_ylabel(f"λ{i+1}")
        ax.grid(axis="y", alpha=.2)
        if i == 0:
            ax.set_title("Running estimates", loc="left")
        if i < 2:
            ax.tick_params(labelbottom=False)
        else:
            ax.set_xlabel("Elapsed measurement time")
    end = fig.add_subplot(grid[:, 1])
    end.bar([1, 2, 3], rates[:, -1], color=colors)
    end.axhline(0, color="0.35", lw=.8)
    end.set(xticks=[1, 2, 3], xlabel="Rank", ylabel="Natural-log growth per time unit")
    end.set_title("Final spectrum", loc="left")
    for j, rate in enumerate(rates[:, -1], 1):
        end.annotate(f"{rate:.3f}", (j, rate), xytext=(0, 5 if rate > -1 else -12),
                     textcoords="offset points", ha="center", fontsize=9)
    end.margins(y=.15)
    fig.suptitle("Lorenz flow  •  measured for 150 time units after transient 20")
    fig.savefig(ROOT / "docs/images/lyapunov-spectrum.png", dpi=170)


if __name__ == "__main__":
    main()

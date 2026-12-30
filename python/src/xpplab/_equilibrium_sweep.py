"""Row-aligned views of XPPAUT's checked equilibrium sweeps."""
from __future__ import annotations

import math

import numpy as np

from ._equilibrium import _FLAGS
from .analysis import Table


class EquilibriumSweep(Table):
    """Equilibria with a separate stability check at each parameter.

    The first columns reproduce the traditional Range table. The
    ``eq_`` columns contain numerical checks at the corresponding
    parameter, and ``checked_`` columns hold the states used for them.
    A small correction never changes the guess used for the next row.

    Args:
        table: full native checked result table.
        variables: the state names in the original equation order.

    Attributes:
        variables (tuple): state names in the original equation order.
        raw (Table): the original columns, including XPPAUT's two counts.
        evidence (Table): just the checks, with canonical names. In the full
            table and its CSV, a computed name that conflicts with a state or
            parameter has the prefix ``xpplab_result_`` to keep both columns.
        status (tuple): one of ``stable``, ``unstable``, ``unresolved`` or
            ``failed`` per row. Only the last means no root was returned.
        issues (tuple): tuple of numerical warnings for each row.
            A repeated eigenvalue can obscure the type without obscuring
            the sign. Such rows can have both a status and a warning.

    Examples:
        A rotating linear system has eigenvalues $a \\pm i$. The real
        part vanishes at zero. Rows on either side have opposite signs.

        >>> with xs.Model.from_text("par a=0\\nx'=a*x-y\\ny'=x+a*y\\ndone\\n") as m:
        ...     path = m.equilibrium_sweep("a", [-.1, 0, .1], checked=True)
        >>> path.status
        ('stable', 'unresolved', 'unstable')
        >>> path.issues[1]
        ('near_neutral',)
        >>> path.raw.columns
        ['a', 'X', 'Y', 'unstable', 'stable']
        >>> bool(np.isnan(path["eq_unstable"][1]))
        True

    See also:
        [Range](../reference/range.md) and
        [single-point checks](../reference/eq.md).
    """

    def __init__(self, table: Table, variables):
        super().__init__(table._data, title=table.title, log=table.log, params=table.params)
        self.variables = tuple(variables)
        self.raw = Table({name: self[name] for name in self.columns[:len(variables) + 3]},
                         title=self.title, log=self.log, params=self.params)
        checks = {name.removeprefix("xpplab_result_"): self[name]
                  for name in self.columns[len(variables) + 3:]}
        self.evidence = Table(checks, title=self.title, log=self.log, params=self.params)
        self.status = tuple(
            "failed" if not math.isfinite(flags) else
            "unresolved" if not math.isfinite(count) else
            "unstable" if count else "stable"
            for flags, count in zip(self.evidence["eq_flags"], self.evidence["eq_unstable"]))
        self.issues = tuple(
            tuple(name for i, name in enumerate(_FLAGS) if int(flags) & (1 << i))
            if math.isfinite(flags) else ("search_failed",)
            for flags in self.evidence["eq_flags"])

    def plot(self, variable: str | None = None, *, ax=None):
        """Show separate markers for stable, unstable and unresolved rows.

        Missing roots appear as crosses along the parameter axis. A
        jump between roots leaves a gap instead of a connecting segment.

        Args:
            variable: state to display. The first state is the default.
            ax: an existing Matplotlib axes, or create one.

        Returns:
            The axes containing the marker plot.

        Examples:
            >>> with xs.Model.from_text("par a=0\\nx'=a*x-y\\ny'=x+a*y\\ndone\\n") as m:
            ...     path = m.equilibrium_sweep("a", [-.1, 0, .1], checked=True)
            >>> ax = path.plot("X")
            >>> [line.get_label() for line in ax.lines]
            ['stable', 'unresolved', 'unstable']

        See also:
            [Range](../reference/range.md) for the corresponding desktop plot.
        """
        from matplotlib import pyplot as plt
        if variable is None:
            variable = self.variables[0]
        matched = next((name for name in self.variables if name.casefold() == variable.casefold()), None)
        if matched is None:
            raise ValueError(f"{variable!r} is not a state. Choose from {self.variables!r}")
        if ax is None:
            _, ax = plt.subplots()
        parameter = self.columns[0]
        x, y = self[parameter], self[matched]
        status = np.asarray(self.status)
        for label, marker, color in (("stable", "o", "#b22330"),
                                     ("unresolved", "D", "#a0610c"),
                                     ("unstable", "o", "#303840")):
            mask = status == label
            if np.any(mask):
                ax.plot(x[mask], y[mask], marker=marker, linestyle="none", color=color,
                        fillstyle="none" if label == "unstable" else "full", label=label)
        failed = status == "failed"
        if np.any(failed):
            ax.plot(x[failed], np.full(int(failed.sum()), .02), marker="x", linestyle="none",
                    color="#6a4799", label="search failed (axis)", transform=ax.get_xaxis_transform())
        ax.set(xlabel=parameter, ylabel=matched, title=self.title)
        ax.legend()
        return ax

"""Inspect completed C equilibrium searches and replay a trusted archived model.

The Session methods `equilibria` and `find_equilibria` create these studies.
Reading, inspecting and comparing them requires only the JSON file.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, replace
import json
from pathlib import Path
import tempfile

from . import _equilibria as data
from .model import EquilibriumList
from .studies import _digest, _unique_fields


def _inputs(record):
    keys = ("parameters", "initial_conditions", "overrides", "parameter_set", "options")
    return _digest(dict(source_sha256=record["source_sha256"], request=record["request"],
                        variables=record["variables"], settings={k: record["settings"][k] for k in keys}))


def _difference(a, b, path):
    """Report the first differing field without echoing archived values."""
    if type(a) is not type(b):
        return path
    if isinstance(a, list):
        for i, (left, right) in enumerate(zip(a, b)):
            changed = _difference(left, right, f"{path}[{i}]")
            if changed:
                return changed
        if len(a) != len(b):
            return f"{path}[{min(len(a), len(b))}]"
    elif isinstance(a, dict):
        for key in sorted(a.keys() | b.keys()):
            field = f"{path}.{key}"
            if key not in a or key not in b:
                return field
            changed = _difference(a[key], b[key], field)
            if changed:
                return changed
    elif a != b or isinstance(a, float) and repr(a) != repr(b):  # include the sign of zero
        return path
    return None


def _results_difference(a, b):
    for key in ("coverage", "roots", "attempts", "csv_sha256"):
        changed = _difference(a[key], b[key], key)
        if changed:
            return changed
    return None


def _repeat(record, workdir):
    from .mcp import Session, ToolError
    request, settings = record["request"], record["settings"]
    values = {k: settings["overrides"][k] for k in request["override_order"]}
    options = dict(model="model.ode", values=values, parameter_set=settings["parameter_set"])
    with tempfile.TemporaryDirectory() as folder:
        # Never turn a recorded model name or source path into a destination.
        (Path(folder) / "model.ode").write_bytes(record["source_latin1"].encode("latin-1"))
        with closing(Session(cwd=folder, workdir=workdir)) as session:
            try:
                if request["method"] == "find_equilibria":
                    return session.find_equilibria(**options, guesses=request["guesses"], box=request["box"],
                                                   tol=request["tol"], seed=request["seed"])
                guesses = [None if g is None else dict(g) for g in request["guesses"][1:]]
                return session.equilibria(**options, guesses=guesses)
            except ToolError as error:
                raise ValueError(f"Equilibrium replay failed. {error}") from error


@dataclass(frozen=True)
class EquilibriumStudy:
    r"""A completed Newton search, including the original and checked spectra.

    Obtain one with [`read_equilibria`][xpplab.equilibria.read_equilibria].
    The C Monte Carlo routine returns distinct numerical candidates.
    For explicit guesses the JSON keeps each starting point, failure,
    retained candidate and grouped candidate, in order. Several candidates
    can represent the same equilibrium, and a candidate can also occur
    when no real equilibrium exists.

    Attributes:
        path: the JSON archive.
        record: all inputs, source bytes as Latin-1 text and complete outcomes.
        counts: recorded starts, failures, grouped guesses and classifications.
            The `roots` count includes unresolved candidates. Unavailable
            counts are `None`.
        fingerprint: SHA-256 of the canonical study record.
        csv: the new Monte Carlo CSV after replay. Loading a record does
            not require a separate CSV and leaves this `None`.

    Examples:
        >>> from xpplab.mcp import Session
        >>> from xpplab.equilibria import read_equilibria
        >>> session = Session()
        >>> result = session.equilibria("x'=x-x^3\ndone\n", guesses=[{"x": -1}, {"x": 1}])
        >>> study = read_equilibria(result["study"])
        >>> study.counts["stable"], study.counts["unstable"]
        (2, 1)
        >>> session.close()

    See also:
        [eq](../reference/eq.md) in the command window.
    """

    path: Path
    record: dict
    counts: dict
    fingerprint: str
    csv: Path | None = None

    def _checked(self):
        if self.fingerprint != _digest(self.record) or self.counts != data.validate(self.record):
            raise ValueError("The equilibrium study changed in memory")
        return self.record

    @property
    def candidate_note(self) -> str:
        r"""Explain what the retained candidate count means for this search.

        Examples:
            >>> from xpplab.mcp import Session
            >>> from xpplab.equilibria import read_equilibria
            >>> session = Session()
            >>> report = session.equilibria("x'=-x^3\ndone\n")
            >>> "unresolved" in read_equilibria(report["study"]).candidate_note
            True
            >>> session.close()

        See also:
            [`roots`][xpplab.equilibria.EquilibriumStudy.roots].
        """
        return data.candidate_note(self._checked())

    @property
    def roots(self) -> EquilibriumList:
        """Reconstruct detached equilibrium objects from the saved numerical data.

        Examples:
            >>> from xpplab.equilibria import read_equilibria
            >>> from xpplab.mcp import Session
            >>> session = Session()
            >>> result = session.equilibria("x'=-x\\ndone\\n")
            >>> roots = read_equilibria(result["study"]).roots
            >>> roots[0].stable, roots[0]["X"]
            (True, 0.0)
            >>> session.close()

        See also:
            [`EquilibriumList`][xpplab.EquilibriumList].
        """
        return data.roots(self._checked())

    def compare(self, other: EquilibriumStudy | str | Path) -> dict:
        r"""Compare whole ordered outcomes and inputs without running either model.

        Args:
            other: another study or its JSON file.

        Returns:
            Exact input and result agreement, counts and changes to the
            software identity. Input agreement includes the model bytes and
            effective settings. Result agreement covers every recorded
            attempt, full spectra, stability evidence and any CSV digest.
            `first_result_difference` identifies the first differing field
            by position, or is `None` if all results agree.

        Examples:
            >>> from xpplab.mcp import Session
            >>> from xpplab.equilibria import read_equilibria
            >>> session = Session()
            >>> result = session.equilibria("x'=-x\ndone\n")
            >>> study = read_equilibria(result["study"])
            >>> study.compare(study.path)["same_results"]
            True
            >>> session.close()

        See also:
            [`replay`][xpplab.equilibria.EquilibriumStudy.replay].
        """
        if not isinstance(other, EquilibriumStudy):
            other = read_equilibria(other)
        a, b = self._checked(), other._checked()
        changed = [key for key in ("xpplab", "numpy") if a[key] != b[key]]
        changed.extend(k for k in ("backend", "engine", "api", "engine_sha256")
                       if a["settings"][k] != b["settings"][k])
        first = _results_difference(a, b)
        return dict(same_source=a["source_sha256"] == b["source_sha256"],
                    same_inputs=_inputs(a) == _inputs(b), same_results=first is None,
                    first_result_difference=first,
                    changed_software=changed, coverage=[a["coverage"], b["coverage"]],
                    counts=[dict(self.counts), dict(other.counts)])

    def replay(self, *, workdir: str | Path | None = None) -> EquilibriumStudy:
        r"""Run a trusted self-contained model in a new C engine and verify the outcomes.

        Args:
            workdir: directory for new records. Defaults to the archive's directory.

        Returns:
            A new study with identical inputs and ordered numerical evidence.
            Software changes are visible through `compare`.

        Raises:
            ValueError: if the archive has changed, the model needs external
                files or the new run fails to reproduce the recorded results.

        Examples:
            >>> from xpplab.mcp import Session
            >>> from xpplab.equilibria import read_equilibria
            >>> session = Session()
            >>> result = session.equilibria("x'=-x\ndone\n")
            >>> study = read_equilibria(result["study"])
            >>> study.replay().counts["stable"]
            1
            >>> session.close()

        See also:
            [`compare`][xpplab.equilibria.EquilibriumStudy.compare].
        """
        self._checked()
        saved = read_equilibria(self.path)
        if saved.fingerprint != self.fingerprint:
            raise ValueError("The equilibrium study on disk has changed")
        issue = saved.record["replay_issue"] or data.replay_issue(saved.record)
        if issue:
            raise ValueError(f"Cannot replay this equilibrium study. {issue}")
        destination = self.path.parent if workdir is None else Path(workdir).expanduser().resolve()
        output = _repeat(saved.record, destination)
        result = read_equilibria(output["study"])
        agreement = saved.compare(result)
        if not agreement["same_inputs"] or not agreement["same_results"]:
            changed = agreement["first_result_difference"] or "inputs"
            raise ValueError(f"Equilibrium replay differs at {changed}. Inspect {result.path}")
        return replace(result, csv=Path(output["csv"])) if "csv" in output else result


def read_equilibria(path: str | Path) -> EquilibriumStudy:
    r"""Read and validate a completed C equilibrium search without loading the model.

    Args:
        path: the JSON study returned by `Session.equilibria` or `Session.find_equilibria`.

    Returns:
        The validated study. A checksum detects accidental edits. Establish
        the model's provenance separately before using `replay`.

    Examples:
        >>> from xpplab.mcp import Session
        >>> from xpplab.equilibria import read_equilibria
        >>> session = Session()
        >>> result = session.find_equilibria("x'=-x\ndone\n", guesses=20, seed=7)
        >>> study = read_equilibria(result["study"])
        >>> study.record["coverage"], len(study.roots)
        ('distinct_roots_only', 1)
        >>> session.close()

    See also:
        [`EquilibriumStudy`][xpplab.equilibria.EquilibriumStudy].
    """
    path = Path(path).expanduser().resolve()
    try:
        record = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        counts = data.validate(record)
    except (AttributeError, LookupError, TypeError, ArithmeticError, RecursionError) as error:
        raise ValueError("Malformed equilibrium study") from error
    return EquilibriumStudy(path, record, counts, record["record_sha256"])

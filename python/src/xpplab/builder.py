"""Inspect and edit the bytes of an XPP Lab model."""

from __future__ import annotations

import ctypes
from pathlib import Path
from typing import NamedTuple

from . import _engine as E
from .model import Model

_KINDS = ("other", "blank", "comment", "done", "trailer", "ode", "map",
          "fixed", "aux", "par", "init", "option", "algebraic", "solve", "number", "function")


class _Item(NamedTuple):
    kind: str
    span: tuple[int, int]
    first_line: int
    line_count: int
    fields: tuple[tuple[tuple[int, int], tuple[int, int]], ...]


class ModelBuilder:
    r"""An independent `.ode` draft with reversible source edits.

    Args:
        source: UTF-8 text or the original bytes of a model. A draft that
            cannot be decoded can still be inspected and copied byte for byte.

    Examples:
        >>> with xs.ModelBuilder("par k=1\nx'=-k*x\ninit x=1\ndone\n") as b:
        ...     _ = b.par(k=2)
        ...     print(b.text.splitlines()[0])
        par k=2

    See also:
        [`from_file`][xpplab.ModelBuilder.from_file] and
        [`Model.from_text`][xpplab.Model.from_text].
    """

    def __init__(self, source: str | bytes = b"done\n"):
        data = source.encode("utf-8") if isinstance(source, str) else source
        self._source = ctypes.c_void_p()
        self._engine = E.Engine()
        try:
            self._engine.call("xppe_model_parse", data, len(data), ctypes.byref(self._source))
        except BaseException:
            self._engine.close()
            raise

    @classmethod
    def from_file(cls, path: str | Path) -> ModelBuilder:
        """Read a file into its own draft and keep the original file intact.

        Args:
            path: path of the model file to read.

        Returns:
            A draft with the exact source bytes.

        Examples:
            >>> with xs.ModelBuilder.from_file(xs.example("lecar.ode")) as b:
            ...     any(item.kind == "ode" for item in b.items)
            True

        See also:
            [`source_bytes`][xpplab.ModelBuilder.source_bytes].
        """
        return cls(Path(path).read_bytes())

    @property
    def source_bytes(self) -> bytes:
        r"""The exact current bytes, including comments and line endings.

        Examples:
            >>> with xs.ModelBuilder(b"done\r\n") as b:
            ...     b.source_bytes
            b'done\r\n'

        See also:
            [`text`][xpplab.ModelBuilder.text].
        """
        with self._engine.batch():
            size = ctypes.c_size_t()
            data = self._engine.call("xppe_model_text", self._source, ctypes.byref(size))
            return ctypes.string_at(data, size.value)

    @property
    def text(self) -> str:
        """The current source decoded as UTF-8.

        Examples:
            >>> with xs.ModelBuilder() as b:
            ...     print(b.text.strip())
            done

        See also:
            [`source_bytes`][xpplab.ModelBuilder.source_bytes].
        """
        return self.source_bytes.decode("utf-8")

    @property
    def items(self) -> tuple[_Item, ...]:
        r"""Statement kinds and locations, in source order.

        Each item has a kind, a half-open byte span, a one-based first line,
        a line count and a sequence of name and value byte spans.

        Examples:
            >>> with xs.ModelBuilder("par k=1\ndone\n") as b:
            ...     b.items[0].kind, b.items[0].first_line
            ('par', 1)

        See also:
            [`source_bytes`][xpplab.ModelBuilder.source_bytes].
        """
        with self._engine.batch():
            count = self._engine.call("xppe_model_items", self._source)
            return tuple(self._item(i) for i in range(count))

    def _item(self, index: int) -> _Item:
        item = E.SourceItem()
        self._engine.call("xppe_model_item", self._source, index, ctypes.byref(item))
        fields = []
        for i in range(item.field_count):
            field = E.SourceField()
            self._engine.call("xppe_model_field", self._source, index, i, ctypes.byref(field))
            fields.append((field.name.bounds(), field.value.bounds()))
        return _Item(_KINDS[item.kind], item.span.bounds(), item.first_line,
                     item.line_count, tuple(fields))

    def _command(self, operation: str, *args) -> bool:
        with self._engine.batch():
            rev = self._engine.call("xppe_model_revision", self._source)
            return bool(self._engine.call(operation, self._source, rev, *args))

    def _scalar(self, kind: str, entries: dict) -> bool:
        if len(entries) != 1:
            raise ValueError("provide one existing name and value per edit")
        name, value = next(iter(entries.items()))
        spelling = str(value)
        if "\0" in name or "\0" in spelling:
            raise ValueError("a name or value contains a NUL byte")
        return self._command("xppe_model_edit_number", _KINDS.index(kind),
                             name.encode("utf-8"), spelling.encode("utf-8"))

    def par(self, **values: float | str) -> bool:
        r"""Change one existing numeric parameter without reformatting the draft.

        Args:
            **values: one parameter name and its decimal value.

        Returns:
            True if the source changed.

        Examples:
            >>> with xs.ModelBuilder("param k=1\ndone\n") as b:
            ...     b.par(k="2e-1")
            True

        See also:
            [`init`][xpplab.ModelBuilder.init] and [`undo`][xpplab.ModelBuilder.undo].
        """
        return self._scalar("par", values)

    def init(self, **values: float | str) -> bool:
        r"""Change one existing numeric initial condition.

        Args:
            **values: one variable name and its decimal initial value.

        Returns:
            True if the source changed.

        Examples:
            >>> with xs.ModelBuilder("x'=x\nx(0)=1\ndone\n") as b:
            ...     b.init(x=2)
            True

        See also:
            [`par`][xpplab.ModelBuilder.par] and [`undo`][xpplab.ModelBuilder.undo].
        """
        return self._scalar("init", values)

    def number(self, **values: float | str) -> bool:
        r"""Change one existing numeric constant without reformatting the source.

        Args:
            **values: one constant name and its new decimal value or spelling.

        Returns:
            True if the numeric spelling changed.

        Examples:
            >>> with xs.ModelBuilder("number k=2\nx'=-k*x\ndone\n") as b:
            ...     _ = b.number(k=3)
            ...     print(b.text.splitlines()[0])
            number k=3

        See also:
            [`par`][xpplab.ModelBuilder.par] changes a parameter.
        """
        return self._scalar("number", values)

    def option(self, **values: float | str) -> bool:
        r"""Replace one existing numerical integration setting in the source.

        Args:
            **values: one named setting from DT, DTMIN, DTMAX, T0, TOTAL,
                TRANS, BOUND, TOL, ATOL and NOUT. TOLER, ATOLER and NJMP
                are equivalent source spellings. NOUT needs positive digits.

        Returns:
            True when the stored spelling changes.

        Examples:
            >>> with xs.ModelBuilder("x'=-x\n@ dt=.1,total=1\ndone\n") as b:
            ...     _ = b.option(DT=".025")
            ...     print(b.text.splitlines()[1])
            @ dt=.025,total=1

        See also:
            [`undo`][xpplab.ModelBuilder.undo] restores the original bytes.
        """
        return self._scalar("option", values)

    def expression(self, line: int, expression: str) -> bool:
        r"""Replace the right-hand side of an expression at a source line.

        Args:
            line: one-based line number from [`items`][xpplab.ModelBuilder.items].
            expression: a single XPPAUT expression for an existing
                differential equation, map, fixed quantity or auxiliary.

        Returns:
            True if the source changed. XPPAUT validates the changed
                expression when [`model`][xpplab.ModelBuilder.model] loads it.

        Examples:
            >>> with xs.ModelBuilder("x'=-x\ninit x=1\ndone\n") as b:
            ...     b.expression(1, "-2*x")
            True

        See also:
            [Desktop builder command](../reference/builder.md) and
            [`undo`][xpplab.ModelBuilder.undo].
        """
        if not isinstance(line, int) or not 0 < line < 1 << (8 * ctypes.sizeof(ctypes.c_size_t)):
            raise ValueError("line must be a positive source line number")
        if "\0" in expression:
            raise ValueError("the expression contains a NUL byte")
        return self._command("xppe_model_edit_expression", line, expression.encode("utf-8"))

    def insert(self, declaration: str) -> bool:
        r"""Insert one supported declaration into the source draft.

        Args:
            declaration: One equation, map, fixed expression, auxiliary,
                parameter, initial value, option, residual, or solver guess.

        Returns:
            True after inserting before ``done`` or at the end of the draft.

        Raises:
            EngineError: The declaration is unsupported, duplicates a name in
                its scope, or the draft has an opaque statement.

        Examples:
            >>> with xs.ModelBuilder("done\n") as b:
            ...     b.insert("x'=-x")
            True

        See also:
            [Desktop builder command](../reference/builder.md) and
            [`model`][xpplab.ModelBuilder.model] for engine validation.
        """
        if "\0" in declaration:
            raise ValueError("the declaration contains a NUL byte")
        return self._command("xppe_model_insert", declaration.encode("utf-8"))

    def remove(self, kind: str, name: str) -> bool:
        r"""Remove an unreferenced named declaration from the draft.

        Args:
            kind: ``ode``, ``map``, ``par``, ``init``, ``aux``, ``fixed``,
                ``option``, ``solve``, ``number`` or ``function``.
            name: Name to remove. Matching ignores case.

        Returns:
            True after removing the declaration. Removing a state also
                removes its explicit initial value in the same undo step.

        Raises:
            EngineError: The declaration is missing, used or ambiguous,
                or the draft contains opaque source.

        Examples:
            >>> with xs.ModelBuilder("x'=-x\npar spare=1\ndone\n") as b:
            ...     b.remove("par", "spare")
            True

        See also:
            [Desktop builder command](../reference/builder.md) and
            [`undo`][xpplab.ModelBuilder.undo].
        """
        if "\0" in name:
            raise ValueError("the declaration name contains a NUL byte")
        return self._command("xppe_model_remove", _KINDS.index(kind), name.encode("utf-8"))

    def inline_parameter(self, name: str) -> bool:
        r"""Replace supported references with a parameter's declared numeric value.

        Args:
            name: Parameter name in the draft. Matching ignores case.

        Returns:
            True after replacing the references and removing the declaration
            as a single undoable source edit.

        Raises:
            EngineError: The parameter is missing, ambiguous or reserved, or
                a source construct prevents safe substitution.

        Examples:
            >>> with xs.ModelBuilder("par gain=-2\nx'=gain^2\ndone\n") as b:
            ...     b.inline_parameter("gain")
            ...     b.source_bytes
            True
            b"x'=(-2)^2\ndone\n"

        See also:
            [Desktop builder command](../reference/builder.md) and
            [`remove`][xpplab.ModelBuilder.remove] for ordinary removal.
        """
        if "\0" in name:
            raise ValueError("the parameter name contains a NUL byte")
        return self._command("xppe_model_inline_parameter", name.encode("utf-8"))

    def rename(self, kind: str, name: str, new_name: str) -> bool:
        r"""Rename a definition and the references the builder can identify.

        Args:
            kind: ``ode``, ``map``, ``par``, ``aux``, ``fixed``, ``solve``,
                ``number`` or ``function``.
            name: Existing declaration name.
            new_name: Destination spelling. Matching ignores case.

        Returns:
            True after a change. The rename is a single undo step.

        Raises:
            EngineError: The definition is absent or a collision, opaque
                statement, or ambiguous reference prevents renaming.

        Examples:
            >>> with xs.ModelBuilder("x'=-rate*x\npar rate=1\ndone\n") as b:
            ...     b.rename("par", "rate", "decay")
            True

        See also:
            [Desktop builder command](../reference/builder.md) and
            [`undo`][xpplab.ModelBuilder.undo].
        """
        if "\0" in name or "\0" in new_name:
            raise ValueError("the declaration name contains a NUL byte")
        return self._command("xppe_model_rename", _KINDS.index(kind), name.encode("utf-8"),
                             new_name.encode("utf-8"))

    def undo(self) -> bool:
        r"""Undo the most recent edit and return whether anything changed.

        Returns:
            True if an edit was undone.

        Examples:
            >>> with xs.ModelBuilder("par k=1\ndone\n") as b:
            ...     _ = b.par(k=2)
            ...     b.undo()
            True

        See also:
            [`redo`][xpplab.ModelBuilder.redo].
        """
        return self._command("xppe_model_undo")

    def redo(self) -> bool:
        """Reapply the last undone edit and return whether anything changed.

        Returns:
            True if an edit was reapplied.

        Examples:
            >>> with xs.ModelBuilder() as b:
            ...     b.redo()
            False

        See also:
            [`undo`][xpplab.ModelBuilder.undo].
        """
        return self._command("xppe_model_redo")

    def check(self, path: str | Path | None = None) -> dict[str, list[str]]:
        r"""Compile this draft in a fresh XPPAUT engine without saving it.

        Args:
            path: proposed model file. XPPAUT looks for includes and tables in
                its parent directory. The file itself is never written or read
                as the draft. Omit it for a self-contained model.

        Returns:
            The names of the state variables and parameters. This only tests
            loading. It does not integrate or establish numerical validity.

        Raises:
            EngineError: XPPAUT could not load the draft. Inspect its log for
                the failing expression.
            FileNotFoundError: the proposed directory does not exist.

        Examples:
            >>> with xs.ModelBuilder("par k=2\nx'=-k*x\ndone\n") as b:
            ...     b.check()
            {'variables': ['X'], 'parameters': ['k']}

        See also:
            [The editor](../reference/builder.md) and
            [ModelBuilder.model][xpplab.ModelBuilder.model].
        """
        import os

        target = Path(path).absolute() if path is not None else None
        if target is not None and not target.parent.is_dir():
            raise FileNotFoundError(target.parent)
        source = self.source_bytes
        engine = E.Engine()
        try:
            # disc() in XPPAUT recognizes these suffixes after the *first* dot.
            ext = target.name.partition(".")[2] if target is not None else ""
            probe = engine.workdir / ("draft." + (ext if ext in ("dis", "dif") else "ode"))
            probe.write_bytes(source)
            engine.cwd = target.parent if target is not None else engine.workdir
            name = os.fsencode(probe if target is not None else probe.name)
            if len(name) >= 255:
                raise ValueError("the temporary draft path is too long for XPPAUT")
            engine.call("xppe_load", name, 0, None)
            for message in engine.log.splitlines():
                if "Cant open include file <" in message:
                    raise E.EngineError(message.strip(), log=engine.log)
            return {"variables": engine.names(E.VARIABLES),
                    "parameters": engine.names(E.PARAMETERS)}
        finally:
            engine.close()

    def model(self, name: str = "model.ode") -> Model:
        r"""Load a self-contained draft into a fresh simulation engine.

        Args:
            name: file name for the loaded snapshot.

        Returns:
            The model loaded from the current source bytes in a temporary directory.

        Examples:
            >>> with xs.ModelBuilder("x'=-x\ninit x=1\ndone\n") as b, b.model() as m:
            ...     m.variables
            ['X']

        See also:
            [`Model.from_text`][xpplab.Model.from_text].
        """
        data = self.source_bytes
        data.decode("utf-8")
        if b"\0" in data:
            raise ValueError("this draft contains a NUL byte")
        return Model._from_source_bytes(data, name)

    def close(self) -> None:
        """Free the draft and its undo history.

        Examples:
            >>> b = xs.ModelBuilder()
            >>> b.close()

        See also:
            [`Model.close`][xpplab.Model.close].
        """
        if self._source.value:
            with self._engine.batch():
                if self._source.value:
                    self._engine.call("xppe_model_free", self._source)
                    self._source.value = None
                    self._engine.close()

    def __enter__(self) -> ModelBuilder:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

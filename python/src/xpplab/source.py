"""An owned byte-preserving Rust source editor with revision-checked operations."""
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import weakref

from . import _engine as E
from ._rust_native import load_library


class SourceDocument:
    """Edit a bounded .ode document without executing it or modifying its file.

    Use snapshot() for exact bytes and compile() for an independent executable
    Rust model. Opaque source can be copied or have recognized numerical fields
    edited. Symbol-wide operations require a complete supported namespace.

    Examples:
        >>> with xs.SourceDocument("done") as doc:
        ...     doc.snapshot()
        b'done'

    See also:
        [Desktop model builder](../reference/builder.md).
    """
    def __init__(self, source, *, rust_library=None):
        raw = source.encode("utf-8") if isinstance(source, str) else source
        if not isinstance(raw, bytes) or len(raw) > 2 * 1024 * 1024:
            raise ValueError("use bytes or UTF-8 text up to 2 MiB")
        self._lib = lib = load_library(rust_library)
        self._library_path = rust_library
        self._lock = threading.RLock()
        self.revision = 0
        # These optional additions leave older ABI 1 simulators usable.
        try:
            lib.xpr_document.argtypes, lib.xpr_document.restype = [C.c_void_p, C.c_size_t], C.c_uint64
            lib.xpr_edit.argtypes = [C.c_uint64, C.c_uint64, C.c_void_p, C.c_size_t]
            lib.xpr_edit.restype = C.c_uint64
        except AttributeError as exc:
            raise E.EngineError("Rust library lacks the source document interface", E.ERR_LOAD) from exc
        self._id = lib.xpr_document(raw, len(raw))
        if not self._id:
            raise E.EngineError("Rust source handle limit reached", E.ERR_STATE)
        self.close = weakref.finalize(self, lib.xpr_release, self._id)
        if lib.xpr_status(self._id) != 0:
            try:
                error = json.loads(self._block(self._id, 0))["error"]
            finally:
                self.close()
            raise E.EngineError(error, E.ERR_LOAD)

    @classmethod
    def from_file(cls, path, **options):
        """Read up to 2 MiB of source bytes into an independent editor.

        Args:
            path: Source file to read.
            **options: Constructor options such as rust_library.

        Examples:
            >>> from pathlib import Path
            >>> _ = Path("example.ode").write_bytes(b"done")
            >>> with xs.SourceDocument.from_file("example.ode") as doc:
            ...     doc.snapshot()
            b'done'

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        with Path(path).open("rb") as f:
            return cls(f.read(2*1024*1024 + 1), **options)

    def _block(self, handle, index):
        n = self._lib.xpr_copy(handle, index, None, 0)
        if not 0 <= n <= 8*1024*1024:
            raise E.EngineError("Invalid source snapshot size", E.ERR_STATE)
        data = C.create_string_buffer(n)
        if self._lib.xpr_copy(handle, index, data, n) != n:
            raise E.EngineError("Source snapshot unavailable", E.ERR_STATE)
        return data.raw

    def _call(self, operation, *args, expected_revision=None, copy=False):
        if any("\0" in s for s in args):
            raise ValueError("Source edit arguments cannot contain NUL")
        payload = "\0".join((operation, *args)).encode("utf-8")
        with self._lock:
            rev = self.revision if expected_revision is None else expected_revision
            if type(rev) is not int or not 0 <= rev < 2**64:
                raise ValueError("expected_revision must be an unsigned integer")
            h = self._lib.xpr_edit(self._id, rev, payload, len(payload))
            if not h:
                raise E.EngineError("Source document closed or handle limit reached", E.ERR_STATE)
            try:
                info = json.loads(self._block(h, 0))
                if self._lib.xpr_status(h):
                    raise E.EngineError(info["error"], E.ERR_STATE)
                self.revision = info["revision"]
                if copy:
                    data = self._block(h, 4)
                    if hashlib.sha256(data).hexdigest() != info["source_sha256"]:
                        raise E.EngineError("Source snapshot hash mismatch", E.ERR_STATE)
                    return data
                return info
            finally:
                self._lib.xpr_release(h)

    def snapshot(self):
        """Return the exact bytes of the current revision.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.snapshot().splitlines()[0]
            b'par k=2'

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("snapshot", copy=True)

    def items(self):
        """List recognized declarations and their source spans.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.items()[0]["kind"]
            'Parameter'

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("items")["items"]

    def references(self, name):
        """Find recognized source references to a symbol.

        Args:
            name: Model symbol to look up.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     bool(doc.references("k"))
            True

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("refs", name)["references"]

    def set_number(self, kind, name, value, *, expected_revision=None):
        """Replace a recognized numeric declaration and return the new revision.

        Args:
            kind: Declaration category such as parameter.
            name: Model symbol to update.
            value: New finite numerical value.
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.set_number("parameter", "k", 3)["revision"]
            1

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("set", kind, name, str(value), expected_revision=expected_revision)

    def insert(self, declaration, *, expected_revision=None):
        """Insert a declaration before the terminating statement.

        Args:
            declaration: A supported, complete declaration on one line.
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.insert("aux speed=k*x")["revision"]
            1

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("insert", declaration, expected_revision=expected_revision)

    def expression(self, name, expression, *, expected_revision=None):
        """Replace an equation expression and validate the resulting document.

        Args:
            name: Name of the existing equation.
            expression: Replacement right-hand side.
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.expression("x", "-k*x")["revision"]
            1

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("expression", name, expression, expected_revision=expected_revision)

    def rename(self, old, new, *, expected_revision=None):
        """Rename a symbol and its recognized uses.

        Args:
            old: Symbol currently in the model.
            new: New unused symbol name.
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     doc.rename("k", "rate")["revision"]
            1

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("rename", old, new, expected_revision=expected_revision)

    def remove(self, name, *, expected_revision=None):
        """Remove a declaration after checking its dependencies.

        Args:
            name: Unreferenced model symbol to remove.
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par p=3\\nx'=1\\ndone") as doc:
            ...     doc.remove("p")["revision"]
            1

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("remove", name, expected_revision=expected_revision)

    def undo(self, *, expected_revision=None):
        """Restore the previous source snapshot and advance the revision.

        Args:
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     _ = doc.rename("k", "rate")
            ...     doc.undo()["revision"]
            2

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("undo", expected_revision=expected_revision)

    def redo(self, *, expected_revision=None):
        """Reapply the most recently undone edit and advance the revision.

        Args:
            expected_revision: Current revision required for the edit. The latest known revision is the default.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc:
            ...     _ = doc.rename("k", "rate")
            ...     _ = doc.undo()
            ...     doc.redo()["revision"]
            3

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        return self._call("redo", expected_revision=expected_revision)

    def compile(self, name="model.ode", *, resources=None):
        """Build an independent Rust experiment from the current UTF-8 snapshot.

        Args:
            name: Filename to use for this in-memory model.
            resources: Optional mapping of logical resource names to contents.

        Examples:
            >>> with xs.SourceDocument("par k=2\\nx'=k\\ndone") as doc, doc.compile() as model:
            ...     float(model.rhs()[0])
            2.0

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        from .rust import RustModel
        return RustModel.from_text(self.snapshot().decode("utf-8"), name, transport="native",
                                   rust_library=self._library_path, resources=resources)

    def save(self, path):
        """Atomically write the current source bytes to a destination.

        Args:
            path: Destination file in an existing directory.

        Examples:
            >>> from pathlib import Path
            >>> with xs.SourceDocument("done") as doc:
            ...     doc.save("edited.ode")
            >>> Path("edited.ode").read_bytes()
            b'done'

        See also:
            [Desktop model builder](../reference/builder.md).
        """
        target = Path(path)
        data = self.snapshot()
        temp = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
                temp = Path(f.name)
                f.write(data)
            os.replace(temp, target)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

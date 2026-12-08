"""Exercise the public C ABI with UTF-8 filenames in an explicitly selected model directory."""
import ctypes
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


MODEL = "péndulo.ode"
SET = "ρυθμίσεις-é.set"
TABLE = "física-λ.tab"


def direct(engine, case):
    lib = ctypes.CDLL(str(engine))
    strings = ctypes.POINTER(ctypes.c_char_p)
    doubles = ctypes.POINTER(ctypes.c_double)
    lib.xppe_load.argtypes = [ctypes.c_char_p, ctypes.c_int, strings]
    lib.xppe_get.argtypes = [ctypes.c_char_p, doubles]
    lib.xppe_column.argtypes = [ctypes.c_int, doubles, ctypes.c_int]
    lib.xppe_error.restype = ctypes.c_char_p
    options = (ctypes.c_char_p * 2)(b"-setfile", SET.encode()) if case == "set" else None
    # Absolute Unicode model path, relative Unicode .set or table name.
    code = lib.xppe_load(str(Path(MODEL).resolve()).encode(), 2 if options else 0, options)
    assert code == 0, lib.xppe_error()
    if options:
        for name, expected in [(b"A", 0.1785), (b"OMEGA", 8.3), (b"BOUND", 1e7)]:
            value = ctypes.c_double()
            assert lib.xppe_get(name, ctypes.byref(value)) == 0
            assert value.value == expected, (name, value.value)
    else:
        assert lib.xppe_run() == 0, lib.xppe_error()
        n = lib.xppe_rows()
        assert n == 17
        x = (ctypes.c_double * n)()
        assert lib.xppe_column(1, x, n) >= 0
        assert list(x) == [i / 8 + (i / 8)**2 for i in range(n)]


def main():
    engine = Path(sys.argv[1]).resolve()
    if len(sys.argv) == 4:
        direct(engine, sys.argv[3])
        return
    fixtures = Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work) / "José ñandú"
        directory.mkdir()
        source = directory / MODEL
        original_set = (fixtures / "invpend.ode.set").read_bytes()
        shutil.copyfile(fixtures / "invpend.ode", source)
        (directory / SET).write_bytes(original_set)
        script = Path(__file__).resolve()
        # A C engine image owns one model. Start each case with fresh engine state.
        subprocess.run([sys.executable, script, engine, "--case", "set"], cwd=directory, check=True)
        assert (directory / SET).read_bytes() == original_set
        original_table = b"3\n0\n2\n1\n3\n5\n"
        (directory / TABLE).write_bytes(original_table)
        source.write_text(f"table drive {TABLE}\nx'=drive(t)\n@ dt=.125,total=2\ndone\n", encoding="utf-8")
        subprocess.run([sys.executable, script, engine, "--case", "table"], cwd=directory, check=True)
        assert (directory / TABLE).read_bytes() == original_table


if __name__ == "__main__":
    main()

"""Exercise the public C ABI with UTF-8 filenames in an explicitly selected model directory."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


MODEL = "péndulo.ode"
SET = "ρυθμίσεις-é.set"
TABLE = "física-λ.tab"


def main():
    executable = Path(sys.argv[1]).resolve()
    fixtures = Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory() as work:
        directory = Path(work) / "José ñandú"
        directory.mkdir()
        source = directory / MODEL
        original_set = (fixtures / "invpend.ode.set").read_bytes()
        shutil.copyfile(fixtures / "invpend.ode", source)
        (directory / SET).write_bytes(original_set)
        # A C engine image owns one model. Start each case with fresh engine state.
        path = (str(source.resolve()) + "\n").encode("utf-8")
        subprocess.run([executable, "set"], input=path + (SET + "\n").encode("utf-8"),
                       cwd=directory, check=True)
        assert (directory / SET).read_bytes() == original_set
        original_table = b"3\n0\n2\n1\n3\n5\n"
        (directory / TABLE).write_bytes(original_table)
        source.write_text(f"table drive {TABLE}\nx'=drive(t)\n@ dt=.125,total=2\ndone\n", encoding="utf-8")
        subprocess.run([executable, "table"], input=path, cwd=directory, check=True)
        assert (directory / TABLE).read_bytes() == original_table
        diagram = directory / "bifurcación-λ.auto"
        source.write_text("par a=0\nx'=a-x\ninit x=0\ndone\n", encoding="utf-8")
        subprocess.run([executable, "diagram"], input=path + (str(diagram) + "\n").encode("utf-8"),
                       cwd=directory, check=True)
        assert diagram.stat().st_size > 0


if __name__ == "__main__":
    main()

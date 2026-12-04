"""Build original XPPAUT source files with MinGW-w64 and batch-only X11 adapters."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
PLATFORM = HERE.parents[1] / "engine" / "platform"


def run(cmd):
    print(subprocess.list2cmdline([str(x) for x in cmd]), flush=True)
    subprocess.run(cmd, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", choices=("8.0", "8.4.2"), required=True)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    src, out = args.source.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    makefile = (src / "Makefile").read_text(encoding="latin-1")
    object_list = makefile.split("OBJECTS = ", 1)[1].split("\n\n")[0]
    sources = [src / (name + ".c") for name in re.findall(r"([a-z0-9_-]+)\.o", object_list)]
    sources += [PLATFORM / "nullx/nullx.c", PLATFORM / "compat/dlfcn_win.c"]
    if args.version == "8.4.2":
        sources.append(HERE / "win/nullx842.c")
    version = ("8.0", "1") if args.version == "8.0" else ("8.4", "2")
    flags = ["-std=gnu99", "-O2", "-w", "-fpermissive", "-ffp-contract=off", "-fcommon",
             "-DMAXW=50", "-DNORAND48", "-DNOERRNO", "-DNON_UNIX_STDIO", "-DAUTO",
             "-DCVODE_YES", "-DHAVEDLL", "-DMYSTR1=" + version[0], "-DMYSTR2=" + version[1],
             "-DCoordModeOrigin=0", "-DConvex=2", "-I" + str(PLATFORM / "compat/win"),
             "-I" + str(PLATFORM / "nullx/include"), "-I" + str(HERE / "win")]

    def compile(source):
        names = HERE / "win/names.h" if source.stem == "simplenet" else PLATFORM / "compat/win/compat.h"
        obj = out / (source.stem + ".o")
        run(["gcc", *flags, "-include", names, "-c", source, "-o", obj])
        return obj

    run(["gcc", "--version"])
    with ThreadPoolExecutor(max_workers=4) as pool:
        objects = list(pool.map(compile, sources))
    run(["gcc", "-o", out / "xppaut.exe", *objects, "-lm", "-lws2_32"])


if __name__ == "__main__":
    main()

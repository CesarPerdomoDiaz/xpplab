"""Link the scientific test driver to the stock objects on the current host."""

import argparse
import os
from pathlib import Path
import shlex
import subprocess

from build_stock_windows import HERE, PLATFORM


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("source", "objects", "out"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    src, objdir, out = (p.resolve() for p in (args.source, args.objects, args.out))
    out.mkdir(parents=True, exist_ok=True)
    windows = os.name == "nt"
    cc = os.environ.get("CC", "gcc" if windows else "cc")
    flags = ["-std=gnu99", "-O2", "-w", "-fcommon", "-ffp-contract=off", "-DAUTO",
             "-DCVODE_YES", "-DNOERRNO", "-DNON_UNIX_STDIO", "-DHAVEDLL",
             "-DMYSTR1=8.4", "-DMYSTR2=2", "-I" + str(src)]
    if "clang" in subprocess.check_output([cc, "--version"], text=True).lower():
        flags.extend("-Wno-error=" + flag for flag in (
            "implicit-function-declaration", "implicit-int", "int-conversion",
            "incompatible-pointer-types", "incompatible-function-pointer-types", "return-type"))
    else:
        flags.append("-fpermissive")
    if windows:
        flags += ["-DNORAND48", "-DMAXW=50", "-include", str(PLATFORM / "compat/win/compat.h"),
                  "-I" + str(PLATFORM / "compat/win"), "-I" + str(PLATFORM / "nullx/include")]
        libs = ["-lm", "-lws2_32"]
    else:
        flags += shlex.split(subprocess.check_output(["pkg-config", "--cflags", "x11"], text=True))
        libs = shlex.split(subprocess.check_output(["pkg-config", "--libs", "x11"], text=True)) + ["-lm", "-ldl"]
    # my_rhs.c owns main(). Keep all of its other entry points available to stock.
    rhs = out / "my_rhs_probe.o"
    subprocess.run([cc, *flags, "-Dmain=stock_main", "-c", src / "my_rhs.c", "-o", rhs], check=True)
    objs = sorted(p for p in objdir.glob("*.o") if p.stem not in ("lyapunov", "my_rhs"))
    exe = out / ("scientific-probe.exe" if windows else "scientific-probe")
    subprocess.run([cc, *flags, HERE / "scientific_probe.c", rhs, *objs, *libs, "-o", exe], check=True)
    with (out / "scientific.txt").open("w") as stream:
        subprocess.run([exe], stdout=stream, check=True)


if __name__ == "__main__":
    main()

"""Add a passive event ledger to a disposable C reference checkout for cycle4_events.py."""
import argparse
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
FLAGS = Path("engine/xppaut/flags.c")
# Review the entire source and the original evaluator independently.
# API 33 added a read-only query after the event evaluator. Both checks
# must pass before instrumenting a disposable copy.
BLOB = "198a449e117546de25db398f2906a00b341a6ce2"
HISTORICAL = "9e77eaff3a6ec2a558e338847bf251bf7389f438"


def check_evaluator(source):
    start = source.index("/* XPP Lab: local stability can be checked away from a stopping surface.")
    end = source.index("void xpplab_clear_halt_flag(void)", start)
    original = (source[:start] + source[end:]).encode("utf-8")
    header = f"blob {len(original)}\0".encode("ascii")
    if hashlib.sha1(header + original, usedforsecurity=False).hexdigest() != HISTORICAL:
        raise ValueError("the historical event evaluator changed outside the stop-only query")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    folder = parser.parse_args().checkout.resolve(strict=True)
    file = folder / FLAGS
    if file.resolve() == (ROOT / FLAGS).resolve():
        raise ValueError("the observer needs its own disposable reference checkout")
    if subprocess.check_output(["git", "-C", folder, "hash-object", FLAGS], text=True).strip() != BLOB:
        raise ValueError("unexpected reference flags.c revision")
    src = file.read_text(encoding="utf-8")
    check_evaluator(src)
    start = src.index("if(flag[i].hit==ncycle&&flag[i].tstar<=smin){")
    end = src.index("    /* printf(\"step 7", start)
    # This first loop holds the live evaluator variables. ynew is updated later.
    body = src[start:end]
    body = body.replace("for(j=0;j<nevents;j++){", """const char *name=getenv("XPPLAB_QUAL_EVENT_LEDGER");
        FILE *ledger=name ? fopen(name,"a") : NULL;
        int coordinate;
        if(name && !ledger) abort();
        if(ledger){
          fprintf(ledger,"%d,%.17g",i+1,*tnew);
          for(coordinate=0;coordinate<neq;coordinate++)
            fprintf(ledger,",%.17g",GETVAR(coordinate+1));
        }
        for(j=0;j<nevents;j++){""", 1)
    point = body.rindex("      }")
    body = body[:point] + """        if(ledger){
          for(coordinate=0;coordinate<neq;coordinate++)
            fprintf(ledger,",%.17g",GETVAR(coordinate+1));
          fputc('\\n',ledger);
          if(fclose(ledger)) abort();
        }
""" + body[point:]
    file.write_text(src[:start] + body + src[end:], encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()

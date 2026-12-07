"""Fingerprint top-level engine C/headers in each tree, normalizing CRLF only."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess

ORIGINAL = "f48ffdb26936aee638d6720cb3ab865f51af9df8"
TAG = "497bf97671fed6fcee85ba1f425bda145dc61f5c"

# A source can carry more than one patch. docs/upstream-issues.md identifies
# individual functions, reproductions and their effects on standalone runs.
LOCAL_PATCHES = {
    "animation": ["aniparse.c"],
    "AUTO and spectrum ownership": ["autevd.c", "autlib1.c", "autlib5.c",
                                    "auto_nox.c", "diagram.c", "gogoauto.c", "xAuto.h"],
    "solver lifetime and history": ["cv2.c", "delay_handle.c", "delay_handle.h", "do_fit.c",
                                    "integrate.c", "odesol2.c", "simplenet.c", "volterra2.c"],
    "parser, UTF-8 paths and external callbacks": ["form_ode.c", "load_eqn.c", "load_eqn.h",
                                                  "extra.c", "extra.h"],
    "delay equilibrium analysis": ["del_spec.c", "del_stab.h"],
    "dialog and log adapters": ["dialog_box.c", "ggets.c", "main.c", "pop_list.c", "rubber.c"],
    "event API and model state": ["flags.c"],
}


def git(root, *args, **kwargs):
    return subprocess.check_output(["git", "-C", root, *args], **kwargs)


def tree(repo, ref, subtree=None):
    directory = ref + (":" + subtree if subtree else "")
    objects = {}
    for line in git(repo, "ls-tree", "-z", directory).split(b"\0"):
        if not line:
            continue
        meta, name = line.split(b"\t", 1)
        name = name.decode()
        if name.startswith("._") or Path(name).suffix not in (".c", ".h"):
            continue
        objects[name] = meta.split()[2]
    blobs = io.BytesIO(git(repo, "cat-file", "--batch",
                           input=b"\n".join(objects.values()) + b"\n"))
    hashes = {}
    for name in objects:
        size = int(blobs.readline().split()[-1])
        hashes[name] = hashlib.sha256(blobs.read(size).replace(b"\r\n", b"\n")).hexdigest()
        assert blobs.read(1) == b"\n"
    return hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock842", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    head = git(root, "rev-parse", "HEAD").decode().strip()
    sources = {"stock80": tree(root, ORIGINAL, "engine/xppaut"),
               "embedded": tree(root, head, "engine/xppaut"),
               "stock842": tree(args.stock842, TAG)}
    by_name = {f: group for group, files in LOCAL_PATCHES.items() for f in files}
    files = {}
    for name in sorted(set.union(*(set(v) for v in sources.values()))):
        fingerprints = {engine: data.get(name) for engine, data in sources.items()}
        touched = fingerprints["stock80"] != fingerprints["embedded"]
        group = by_name.get(name, "requires review") if touched else None
        files[name] = dict(sha256_lf=fingerprints, local_patch=group)
    report = {"scope": "top-level C and header files", "stock80": ORIGINAL, "embedded": head,
              "stock842": TAG, "files": files}
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

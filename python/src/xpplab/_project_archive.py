"""Bounded file handling for the portable single-run project format.

Inspection and export only process data. Never load a model, invoke a tool
from the project, or pass member names to a general ZIP extractor.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_STORED

from .studies import _unique_fields

MIB = 1024 * 1024
MAX_SOURCES = 32
MAX_CELLS = 1_000_000
MODEL = "model/model.ode"
CSV = "trajectory.csv"
MANIFEST = "manifest.json"
FORMAT = "xpplab.run/1"
LIMITS = {MANIFEST: MIB, CSV: 28 * MIB}
MAX_BYTES = 64 * MIB


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(record):
    return json.dumps(record, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _numeric(token):
    # Bound integer parsing on all supported Python versions. The request
    # protocol passes binary64 numbers and ordinary diagnostic counters.
    if len(token) > 40 or not math.isfinite(float(token)):
        raise ValueError("Invalid project number")
    return float(token) if any(c in token for c in ".eE") else int(token)


def decode(data):
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields,
                           parse_constant=_numeric, parse_int=_numeric, parse_float=_numeric)
    except RecursionError as exc:
        raise ValueError("JSON nesting exceeds the project limit") from exc
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def _plain(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError("Choose local files without links or reparse points")
    return info


def read_bytes(path, limit=MAX_BYTES):
    """Refuse special files, oversized inputs and replacement during a read."""
    info = _plain(path)
    if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
        raise ValueError(f"Expected a regular file up to {limit} bytes")

    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))

    with open(path, "rb", opener=opener) as stream:
        active = os.fstat(stream.fileno())
        if not os.path.samestat(info, active) or active.st_size > limit:
            raise ValueError("Input changed while opening")
        data = stream.read(active.st_size)
        after = os.fstat(stream.fileno())
    if active.st_mtime_ns != after.st_mtime_ns or len(data) != active.st_size or len(data) != after.st_size:
        raise ValueError("Input changed during the read")
    return data


def _dependency(name, include):
    # Portable relative names. In particular disallow drives, device files,
    # ADS, dot segments, trailing spaces/dots and ambiguous path separators.
    ext = (".inc", ".ode") if include else (".tab", ".dat", ".txt")
    parts = name.split("/")
    if len(parts) > 8 or len(name) > 120 or not name.lower().endswith(ext):
        raise ValueError("Unsupported include or table path")
    for part in parts:
        if (not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part)
                or part.endswith(".")
                or re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", part.split(".")[0], re.I)):
            raise ValueError("Unsafe include or table path")
    return "model/" + name


def _references(data, included=False):
    if not data or b"\0" in data or b"\x1a" in data:
        raise ValueError("Expected nonempty plain model text")
    if not included and re.match(rb"[ \t]*\+?0*[1-9]", data):
        raise ValueError("Use equation syntax. Legacy numbered models use a different input grammar.")
    for raw in data.decode("latin-1").split("\n"):
        line = raw.strip()
        lower = line.lower()
        if lower == "done" or included and raw.startswith("#done"):
            return
        if lower.startswith("#include"):
            if not raw.startswith("#include "):
                raise ValueError("Use #include followed by a relative filename at the start of the line")
            yield _dependency(line[9:].strip(), True), True
            continue
        if not line or line.startswith(("#", '"')):
            continue
        # The first project profile supports ordinary, deterministic ODE
        # runs. Be conservative about abbreviated and continued statements.
        compact = "".join(lower.split())
        command = re.match(r"([a-z]\w*)\s+([^=\s].*)", lower)
        keyword = command.group(1) if command else ""
        if ("\\" in line or re.search(r"\b(?:ran|normal|delay|del_shft)\(|\bpoisson\b", compact)
                or re.search(r"\(t\+1\)=|^0=|\bint[\[{]", compact)
                or keyword.startswith(("w", "ma", "g", "sp", "ex", "im", "sol", "on", "v"))
                or re.search(r"\b(?:dll\w*|include|setfile|parfile|icfile)=", compact)):
            raise ValueError("Projects require a deterministic ordinary ODE without events or external code")
        if keyword.startswith("ta") or keyword == "t":
            parts = line.split(None, 2)
            if len(parts) != 3 or parts[0].lower() != "table":
                raise ValueError("Use a full table declaration")
            if not parts[2].startswith("%"):
                yield _dependency(parts[2], False), False


def inputs(source, read_dependency):
    """Build the dependency closure from disk or validate it in memory."""
    files = {MODEL: source}
    seen = {MODEL.lower()}
    pending = []

    def scan(data, included):
        for ref in _references(data, included):
            if len(pending) >= 128:
                raise ValueError("Too many pending project dependencies")
            pending.append(ref)

    scan(source, False)
    while pending:
        name, include = pending.pop()
        if name in files and not include:
            continue
        key = name.lower()
        if (len(files) >= MAX_SOURCES or key in seen
                or any(k.startswith(key + "/") or key.startswith(k + "/") for k in seen)):
            raise ValueError("Repeated include, conflicting filename or too many model inputs")
        data = read_dependency(name)
        if not data or len(data) > MIB or b"\0" in data:
            raise ValueError("Expected a nonempty plain input up to 1 MiB")
        files[name] = data
        seen.add(key)
        if include:
            scan(data, True)
    return files


def collect(path, directory, source_sha256):
    source = read_bytes(path, MIB)
    if source_sha256 is not None and digest(source) != source_sha256:
        raise ValueError("Model changed since loading. Reload it and run again.")

    def relative(name):
        target = directory / name.removeprefix("model/")
        for parent in target.relative_to(directory).parents:
            if not stat.S_ISDIR(_plain(directory / parent).st_mode):
                raise ValueError("Expected an ordinary model directory")
        return read_bytes(target, MIB)

    return inputs(source, relative)


def write_files(directory, files):
    """Caller owns a fresh directory. All names originate in the checked closure."""
    for name, data in files.items():
        if name not in (MANIFEST, CSV, MODEL):
            relative = name.removeprefix("model/")
            if name != _dependency(relative, relative.lower().endswith((".ode", ".inc"))):
                raise ValueError("Expected an input within the model directory")
        dest = directory / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(data)


def pack(path, manifest, files):
    record = dict(manifest, format=FORMAT, sha256={k: digest(v) for k, v in files.items()})
    record.pop("fingerprint", None)
    record["fingerprint"] = digest(canonical(record))
    data = canonical(record)
    if len(data) > LIMITS[MANIFEST] or len(files[CSV]) > LIMITS[CSV]:
        raise ValueError("Project metadata or data exceeds its size limit")
    # Stored members only: the declared and on-disk sizes must be identical.
    # Publish only to a new name, never truncate a previous investigation.
    with ZipFile(path, "x", compression=ZIP_STORED, allowZip64=False) as archive:
        archive.writestr(ZipInfo(MANIFEST), data)
        for name, body in sorted(files.items()):
            archive.writestr(ZipInfo(name), body)


def unpack(path):
    blob = read_bytes(Path(path))
    # Bound ZipFile's work before opening even a crafted directory with
    # millions of empty entries. This format has no comment or ZIP64 data.
    if len(blob) < 22 or blob[-22:-18] != b"PK\x05\x06":
        raise ValueError("Expected a portable XPP Lab project")
    disk, start, entries, count, size, offset, comment = struct.unpack_from("<4HIIH", blob, len(blob) - 18)
    if (disk or start or entries != count or count > MAX_SOURCES + 2 or size > 16384
            or offset + size != len(blob) - 22 or comment or blob[-42:-38] == b"PK\x06\x07"):
        raise ValueError("Invalid project directory")
    files = {}
    try:
        with ZipFile(BytesIO(blob)) as archive:
            if len(archive.infolist()) != count:
                raise ValueError("Inconsistent project directory")
            for info in archive.infolist():
                name = info.filename
                if (name != info.orig_filename or name in files or info.flag_bits
                        or info.compress_type != ZIP_STORED or info.file_size != info.compress_size
                        or info.file_size > LIMITS.get(name, MIB)
                        or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)):
                    raise ValueError("Duplicate or unsupported project member")
                # No member name is used as a path until the closure is checked.
                files[name] = archive.read(info)
    except (BadZipFile, EOFError, NotImplementedError) as exc:
        raise ValueError("Invalid project ZIP") from exc
    if not {CSV, MODEL, MANIFEST}.issubset(files):
        raise ValueError("Missing project member")
    record = decode(files.pop(MANIFEST))
    fingerprint = record.pop("fingerprint", None)
    if record.get("format") != FORMAT or digest(canonical(record)) != fingerprint:
        raise ValueError("Unknown format or damaged project manifest")
    record["fingerprint"] = fingerprint
    if {k: digest(v) for k, v in files.items()} != record.get("sha256"):
        raise ValueError("Project file checksum mismatch")
    try:
        sources = inputs(files[MODEL], files.__getitem__)
    except KeyError as exc:
        raise ValueError("Missing project dependency") from exc
    if set(files) != set(sources) | {CSV}:
        raise ValueError("Unexpected project member")
    return record, files

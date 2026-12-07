"""Build a process-local evaluator from the native parser's postfix program."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
from time import perf_counter


FLAGS = ("-std=c99", "-dynamiclib" if platform.system() == "Darwin" else "-shared",
         "-fPIC", "-O2", "-fno-fast-math", "-ffp-contract=off", "-fno-builtin")

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


@dataclass
class Build:
    key: str
    library: Path | None = None
    reason: str = ""
    reused: bool = False
    emit_s: float = 0
    compiler_s: float = 0


class KernelCache:
    """Only reuse binaries built in this session's private temporary directory."""

    def __init__(self, work, probe, compiler, flags=FLAGS):
        self.work = work
        self.probe = probe
        self.requested_compiler = compiler
        self.flags = flags
        self.entries = {}
        self.identity = {}

    def prepare(self, model):
        tool = shutil.which(self.requested_compiler)
        current = {"probe_sha256": digest(self.probe), "platform": platform.system(),
                   "machine": platform.machine(), "flags": self.flags, "compiler": tool}
        if tool:
            try:
                current["compiler_sha256"] = digest(Path(tool))
                for field, argument in (("version", "--version"), ("target", "-dumpmachine")):
                    if (current["compiler_sha256"] == self.identity.get("compiler_sha256")
                            and tool == self.identity.get("compiler") and field in self.identity):
                        current[field] = self.identity[field]
                    else:
                        answer = subprocess.run([tool, argument], check=True, capture_output=True,
                                                text=True, timeout=15).stdout.splitlines()
                        if not answer:
                            raise ValueError("compiler did not identify itself")
                        current[field] = answer[0]
            except (OSError, ValueError, subprocess.SubprocessError):
                tool = None
        self.compiler = tool
        self.identity = current
        payload = json.dumps(current, sort_keys=True).encode() + b"\0" + model.read_bytes()
        result = Build(sha256(payload).hexdigest())
        if not self.compiler:
            result.reason = "system compiler unavailable"
            return result
        if result.key in self.entries:
            path, expected = self.entries[result.key]
            if not path.is_file() or digest(path) != expected:
                result.reason = "locally generated artifact digest mismatch"
                return result
            result.library, result.reused = path, True
            return result
        start = perf_counter()
        emitted = subprocess.run([self.probe, "emit", model], cwd=self.work, capture_output=True, timeout=30)
        result.emit_s = perf_counter() - start
        if emitted.returncode:
            result.reason = emitted.stderr.decode(errors="replace").strip()
            return result
        source = self.work / (result.key + ".c")
        source.write_bytes(emitted.stdout)
        suffix = {"Windows": ".dll", "Darwin": ".dylib"}.get(platform.system(), ".so")
        output = self.work / (result.key + suffix)
        start = perf_counter()
        try:
            built = subprocess.run([self.compiler, *self.flags, source, "-o", output, "-lm"],
                                   cwd=self.work, capture_output=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            built = None
        result.compiler_s = perf_counter() - start
        if built is None or built.returncode:
            result.reason = "system compiler rejected the generated kernel"
            return result
        self.entries[result.key] = output, digest(output)
        result.library = output
        return result

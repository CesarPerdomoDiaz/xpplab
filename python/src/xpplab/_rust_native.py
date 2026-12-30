"""ctypes adapter for the versioned, owned Rust model/request interface."""
import ctypes as C
import json
import os
from pathlib import Path
import sys
import weakref

import numpy as np

from . import _engine as E


def library_name():
    if sys.platform == "win32":
        return "xpplab_native.dll"
    return "libxpplab_native.dylib" if sys.platform == "darwin" else "libxpplab_native.so"


def load_library(path=None):
    location = Path(path or os.environ.get("XPPLAB_RUST_LIBRARY") or
                    Path(__file__).with_name("_lib") / library_name()).resolve()
    try:
        lib = C.CDLL(str(location))
        signatures = {
            "version": (C.c_uint32, ()),
            "model": (C.c_uint64, (C.c_void_p, C.c_size_t)),
            "model_resources": (C.c_uint64, (C.c_void_p,C.c_size_t,C.c_uint32,C.c_void_p,C.c_size_t)),
            "prepare": (C.c_uint64, (C.c_uint64,)),
            "retain_model": (C.c_uint64, (C.c_uint64,)),
            "call": (C.c_int32, (C.c_uint64, C.c_uint32, C.c_void_p, C.c_size_t)),
            "status": (C.c_int32, (C.c_uint64,)),
            "cancel": (C.c_int32, (C.c_uint64,)),
            "release": (C.c_int32, (C.c_uint64,)),
            "copy": (C.c_ssize_t, (C.c_uint64, C.c_uint32, C.c_void_p, C.c_size_t)),
        }
        for name, (output, inputs) in signatures.items():
            fn = getattr(lib, "xpr_" + name)
            fn.restype, fn.argtypes = output, inputs
        if lib.xpr_version() != 1:
            raise ValueError("unsupported Rust ABI version")
    except (OSError, AttributeError, ValueError) as err:
        raise E.EngineError(f"Cannot load the Rust native ABI at {location}: {err}", E.ERR_LOAD) from err
    return lib


class Native:
    def __init__(self, source, path, resources=None, resource_dir=None, evaluator="stack"):
        mode = 256 if evaluator == "register" else 0
        self.lib = load_library(path)
        if resources is not None and resource_dir is not None:
            raise ValueError("Choose supplied resources or one authorized resource directory")
        if resources is not None:
            bundle = bytearray()
            if len(resources) > 32:
                raise ValueError("At most 32 resources are supported")
            for name, value in resources.items():
                name = name.encode("utf-8")
                if isinstance(value, str):
                    value = value.encode("utf-8")
                if not isinstance(value, bytes) or b"\0" in name or b"\0" in value or len(value)>65536:
                    raise ValueError("Resource content must be bounded UTF-8 text or bytes")
                if len(bundle)+len(name)+len(value)+2 > 512*1024+64:
                    raise ValueError("Resource bundle too large")
                bundle.extend(name+b"\0"+value+b"\0")
            data = bytes(bundle)
            self.handle = self.lib.xpr_model_resources(source, len(source), mode | 1, data, len(data))
        elif resource_dir is not None:
            data = str(Path(resource_dir).resolve(strict=True)).encode("utf-8")
            self.handle = self.lib.xpr_model_resources(source, len(source), mode | 2, data, len(data))
        elif mode:
            self.handle = self.lib.xpr_model_resources(source, len(source), mode, None, 0)
        else:
            self.handle = self.lib.xpr_model(source, len(source))
        if not self.handle:
            raise E.EngineError("Rust native handle limit reached", E.ERR_LOAD)
        self.close = weakref.finalize(self, self.lib.xpr_release, self.handle)
        try:
            self.info = self.metadata(self.handle)
            if self.lib.xpr_status(self.handle):
                raise E.EngineError(self.info.get("error", "Rust model load failed"), E.ERR_LOAD)
        except BaseException:
            self.close()
            raise

    def configured(self, args):
        # Resolve this additive ABI 1 operation only for a model that advertises it.
        fn = self.lib.xpr_configure
        fn.argtypes, fn.restype = (C.c_uint64, C.c_void_p, C.c_size_t), C.c_uint64
        data = b"\0".join(v.encode("utf-8") for v in args)
        child = type(self).__new__(type(self))
        child.lib = self.lib
        child.handle = fn(self.handle, data, len(data))
        if not child.handle:
            raise E.EngineError("Could not allocate a configured Rust model", E.ERR_STATE)
        child.close = weakref.finalize(child, child.lib.xpr_release, child.handle)
        try:
            child.info = child.metadata(child.handle)
            if child.lib.xpr_status(child.handle):
                raise E.EngineError(child.info["error"], E.ERR_RANGE)
            return child
        except BaseException:
            child.close()
            raise

    def retain(self):
        child = type(self).__new__(type(self))
        child.lib = self.lib
        child.handle = self.lib.xpr_retain_model(self.handle)
        if not child.handle:
            raise E.EngineError("Could not retain the compiled Rust model", E.ERR_STATE)
        child.close = weakref.finalize(child, child.lib.xpr_release, child.handle)
        child.info = self.info
        return child

    def metadata(self, handle):
        length = self.lib.xpr_copy(handle, 0, None, 0)
        if not 0 < length <= 8 * 1024 * 1024:
            raise E.EngineError("Missing or oversized Rust metadata", E.ERR_STATE)
        storage = C.create_string_buffer(length)
        if self.lib.xpr_copy(handle, 0, storage, length) != length:
            raise E.EngineError("Rust metadata no longer available", E.ERR_STATE)
        return json.loads(storage.raw)

    def array(self, handle, block, shape):
        size = self.lib.xpr_copy(handle, block, None, 0)
        count = int(np.prod(shape))
        if count < 0 or count > 4_000_000 or size != 8 * count:
            raise E.EngineError("Rust array shape differs from its owned buffer", E.ERR_STATE)
        result = np.empty(shape, dtype=np.float64)
        if self.lib.xpr_copy(handle, block, result.ctypes.data, result.nbytes) != size:
            raise E.EngineError("Rust numerical buffer no longer available", E.ERR_STATE)
        return result

    def prepare(self):
        handle = self.lib.xpr_prepare(self.handle)
        if not handle:
            raise E.EngineError("Cannot prepare an independent Rust experiment", E.ERR_STATE)
        return handle

    def call(self, handle, op, args, code):
        if any("\0" in v for v in args):
            raise ValueError("A Rust option contains a NUL delimiter")
        payload = b"\x00".join(v.encode("utf-8") for v in args)
        status = self.lib.xpr_call(handle, op, payload, len(payload))
        metadata = self.metadata(handle)
        if status < 0:
            raise E.EngineError(metadata.get("error", "Invalid Rust request"), code)
        return metadata

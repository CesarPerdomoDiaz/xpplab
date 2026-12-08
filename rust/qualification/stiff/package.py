"""Package and exercise the optional BDF CLI or its complete offline build source."""

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MANIFEST = HERE / "Cargo.toml"
LOCKED = ["--manifest-path", str(MANIFEST), "--locked"]


def command(*args, cwd=ROOT):
    return subprocess.check_output(args, cwd=cwd, text=True, encoding="utf-8").strip()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checksum(path):
    value = digest(path)
    path.with_name(path.name + ".sha256").write_text(f"{value}  {path.name}\n", encoding="ascii")
    print(path.name, path.stat().st_size, value)


def replay(executable, model):
    for matrix, linear in [("dense", "nalgebra-dense-lu"), ("sparse", "faer-sparse-lu")]:
        cmd = [executable, matrix, model, "1e-8", "1e-12", "0,.001,.1,1"]
        record = json.loads(subprocess.check_output(cmd, cwd=model.parent, timeout=30))
        assert record["model_sha256"] == digest(model) and record["linear_solver"] == linear
        assert record["status"] == "completed" and record["time"] == [0, 0.001, 0.1, 1]
        for t, (charge, current) in zip(record["time"], record["states"], strict=True):
            slow, fast = math.exp(-t), math.exp(-1000 * t)
            assert abs(charge - (1000 * slow - fast) / 999) < 1e-6
            assert abs(current - 1000 * (fast - slow) / 999) < 1e-6
        limited = subprocess.run([*cmd, "1"], cwd=model.parent, capture_output=True, timeout=30)
        prefix = json.loads(limited.stdout)
        assert (
            limited.returncode == 3 and prefix["status"] == "step_limit" and prefix["time"] == [0]
        )


def source_name(revision):
    return f"xpplab-bdf-source-{revision[:12]}.tar.gz"


def binary_package(out, revision):
    # The binary identifies an immutable source revision. Refuse to stamp
    # local edits to the compiled sources or dependency manifests with its ID.
    subprocess.run(
        [
            "git",
            "diff",
            "--quiet",
            revision,
            "--",
            "rust/Cargo.toml",
            "rust/crates/core/src",
            "rust/crates/core/Cargo.toml",
            "rust/qualification/stiff/src",
            "rust/qualification/stiff/Cargo.toml",
            "rust/qualification/stiff/Cargo.lock",
            "rust/qualification/stiff/forced.ode",
            "rust/qualification/stiff/robertson.ode",
        ],
        cwd=ROOT,
        check=True,
    )
    subprocess.run(
        ["cargo", "build", "--release", *LOCKED, "--bin", "xpplab-bdf"], check=True, cwd=ROOT
    )
    rustc = command("rustc", "-vV")
    host = next(
        line.removeprefix("host: ") for line in rustc.splitlines() if line.startswith("host: ")
    )
    metadata = json.loads(
        command("cargo", "metadata", *LOCKED, "--format-version", "1", "--filter-platform", host)
    )
    tree = command(
        "cargo",
        "tree",
        *LOCKED,
        "--target",
        host,
        "-e",
        "normal,build",
        "--prefix",
        "none",
        "--format",
        "{p}",
    )
    selected = {tuple(line.split()[:2]) for line in tree.splitlines()}
    name = "xpplab-bdf.exe" if os.name == "nt" else "xpplab-bdf"
    binary = Path(metadata["target_directory"]) / "release" / name
    lock = tomllib.loads((HERE / "Cargo.lock").read_text(encoding="utf-8"))
    crate_hashes = {
        (p["name"], p["version"]): p["checksum"] for p in lock["package"] if "source" in p
    }
    extra = json.loads((HERE / "notices/sources.json").read_text(encoding="utf-8"))
    files = {
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
        "Cargo.lock": (HERE / "Cargo.lock").read_bytes(),
        name: binary.read_bytes(),
        "series-rlc.ode": (HERE / "series-rlc.ode").read_bytes(),
    }
    dependencies = []
    for pkg in sorted(metadata["packages"], key=lambda p: (p["name"], p["version"])):
        crate, version = pkg["name"], pkg["version"]
        if not pkg["source"] or (crate, "v" + version) not in selected:
            continue
        folder = Path(pkg["manifest_path"]).parent
        paths = {
            p
            for p in folder.rglob("*")
            if p.is_file()
            and p.name.lower().startswith(("license", "licence", "copying", "notice", "copyright"))
        }
        if pkg["license_file"]:
            paths.add(folder / pkg["license_file"])
        notices = []
        for p in sorted(paths):
            dest = f"licenses/{crate}-{version}/{p.relative_to(folder).as_posix()}"
            files[dest] = p.read_bytes()
            notices.append(dest)
        supplemental = extra.get(f"{crate}@{version}")
        if supplemental:
            p = HERE / "notices" / supplemental["file"]
            assert digest(p) == supplemental["sha256"]
            dest = "licenses/upstream/" + p.name
            files[dest] = p.read_bytes()
            notices.append(dest)
        if not notices:
            raise RuntimeError(f"No notice for linked crate {crate} {version}")
        dependencies.append(
            dict(
                name=crate,
                version=version,
                spdx=pkg["license"],
                repository=pkg["repository"],
                authors=pkg["authors"],
                archive_sha256=crate_hashes[crate, version],
                notices=notices,
                supplemental_source=supplemental["source"] if supplemental else None,
            )
        )
    recorded = {(p["name"], "v" + p["version"]) for p in dependencies}
    first_party = {(p["name"], "v" + p["version"]) for p in metadata["packages"] if not p["source"]}
    if recorded != selected - first_party:
        raise RuntimeError("The package inventory does not cover the target dependency graph")
    # Rust's shipped standard-library attribution includes its nested notices.
    docs = Path(command("rustc", "--print", "sysroot")) / "share/doc/rust"
    for p in [docs / "COPYRIGHT-library.html", *sorted((docs / "licenses").glob("*.txt"))]:
        files["licenses/rust/" + p.relative_to(docs).as_posix()] = p.read_bytes()
    files["dependencies.json"] = json.dumps(dependencies, indent=2, ensure_ascii=False).encode()
    files["build.json"] = json.dumps(
        dict(
            revision=revision,
            target=host,
            rustc=rustc,
            source_archive=source_name(revision),
            executable=name,
            executable_sha256=digest(binary),
            lock_sha256=digest(HERE / "Cargo.lock"),
        ),
        indent=2,
    ).encode()
    files["README.txt"] = (
        f"Optional XPP Lab BDF for {host}. Extract this archive into a directory.\n"
        f"Run ./{name} sparse series-rlc.ode 1e-7 1e-12 0,.001,.1,1\n"
        "Use dense or sparse explicitly. Exit 0 means completion. Exit 3 returns retained observations.\n"
        f"Offline build source: {source_name(revision)} from this workflow run.\n"
        f"https://github.com/CesarPerdomoDiaz/xpplab/blob/{revision}/rust/qualification/stiff/source-bdf.md\n"
    ).encode()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {n}\n" for n, data in sorted(files.items())
    ).encode()
    archive = out / f"xpplab-bdf-{host}-{revision[:12]}.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for n, data in sorted(files.items()):
            item = zipfile.ZipInfo(n)
            item.compress_type = zipfile.ZIP_DEFLATED
            item.create_system = 3
            item.external_attr = (0o100755 if n == name else 0o100644) << 16
            z.writestr(item, data)
    with tempfile.TemporaryDirectory() as tmp:
        extracted = Path(tmp) / "extracted"
        with zipfile.ZipFile(archive) as z:
            z.extractall(extracted)
        for row in (extracted / "SHA256SUMS").read_text().splitlines():
            expected, path = row.split("  ", 1)
            assert digest(extracted / path) == expected
        (extracted / name).chmod(0o755)
        replay(extracted / name, extracted / "series-rlc.ode")
        # A following workflow step may exercise Python against this verified executable.
        if os.getenv("GITHUB_ENV"):
            dest = Path(os.environ["RUNNER_TEMP"]) / "stiff-extracted" / name
            dest.parent.mkdir(exist_ok=True)
            shutil.copy2(extracted / name, dest)
            with open(os.environ["GITHUB_ENV"], "a", encoding="utf-8") as env:
                env.write(f"XPPLAB_BDF={dest}\n")
    checksum(archive)


def source_package(out, revision):
    archive = out / source_name(revision)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        vendor = work / "vendor"
        subprocess.run(
            ["cargo", "vendor", *LOCKED, "--versioned-dirs", vendor],
            check=True,
            cwd=ROOT,
            stdout=subprocess.DEVNULL,
        )
        cached = {p.name for p in vendor.iterdir()}
        locked = tomllib.loads((HERE / "Cargo.lock").read_text(encoding="utf-8"))["package"]
        assert cached == {f"{p['name']}-{p['version']}" for p in locked if "source" in p}
        snapshot = work / "project.tar"
        command(
            "git",
            "archive",
            "--format=tar",
            "--output",
            str(snapshot),
            revision,
            "--",
            "LICENSE",
            "rust/Cargo.toml",
            "rust/Cargo.lock",
            "rust/rust-toolchain.toml",
            "rust/crates",
            "rust/bench",
            "rust/qualification/stiff",
        )
        config = b'[source.crates-io]\nreplace-with = "vendored"\n[source.vendored]\ndirectory = "vendor"\n'
        readme = (
            f"XPP Lab BDF corresponding source at {revision}, with the complete locked Cargo dependency tree.\n"
            "From the extracted directory, using Rust 1.90 and a working host C linker, run:\n"
            "cargo build --offline --locked --release --manifest-path rust/qualification/stiff/Cargo.toml --bin xpplab-bdf\n"
            "The binary is in rust/qualification/stiff/target/release unless CARGO_TARGET_DIR is set.\n"
        ).encode()
        with (
            tarfile.open(archive, "w:gz", compresslevel=5) as tar,
            tarfile.open(snapshot) as project,
        ):
            for entry in project:
                if entry.isfile():
                    tar.addfile(entry, project.extractfile(entry))
            tar.add(vendor, arcname="vendor")
            for n, data in [
                (".cargo/config.toml", config),
                ("BUILD.txt", readme),
                ("SOURCE_COMMIT", (revision + "\n").encode()),
            ]:
                entry = tarfile.TarInfo(n)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
        unpacked = work / "source"
        with tarfile.open(archive) as tar:
            tar.extractall(unpacked, filter="data")
        # No downloaded Cargo registry and no inherited build products participate.
        clean = dict(
            os.environ,
            CARGO_HOME=str(work / "cargo-home"),
            CARGO_TARGET_DIR=str(work / "target"),
            CARGO_NET_OFFLINE="true",
        )
        subprocess.run(
            [
                "cargo",
                "build",
                "--offline",
                "--locked",
                "--release",
                "--manifest-path",
                "rust/qualification/stiff/Cargo.toml",
                "--bin",
                "xpplab-bdf",
            ],
            cwd=unpacked,
            env=clean,
            check=True,
        )
        name = "xpplab-bdf.exe" if os.name == "nt" else "xpplab-bdf"
        replay(work / "target/release" / name, unpacked / "rust/qualification/stiff/series-rlc.ode")
    checksum(archive)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["binary", "source"])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (source_package if args.kind == "source" else binary_package)(
        out, command("git", "rev-parse", "HEAD")
    )

"""Check the release packages and render their checksums and notes."""

import argparse
import hashlib
from pathlib import Path
import re
import tomllib


ROOT = Path(__file__).resolve().parents[1]
DESKTOP = (
    "XPPLab-Windows-x64.exe",
    "XPPLab-Windows-x64.zip",
    "XPPLab-macOS.dmg",
    "XPPLab-Linux-x86_64.tar.gz",
    "XPPLab-Linux-x86_64.AppImage",
)
STABLE_VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def project_version():
    cmake = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
    match = re.search(r"^project\(XPPLab VERSION (\S+)", cmake, re.MULTILINE)
    python = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = python["project"]["version"]
    if not re.fullmatch(STABLE_VERSION, version) or not match or match[1] != version:
        raise ValueError("CMake and Python must share a stable MAJOR.MINOR.PATCH version")
    return version


def check_assets(directory, version):
    wheels = {}
    for wheel in sorted(directory.glob("*.whl")):
        platform = wheel.name.removeprefix(f"xpplab-{version}-py3-none-")
        if platform == wheel.name:
            raise ValueError(f"wheel name does not match xpplab {version}: {wheel.name}")
        family = platform.split("_", 1)[0]
        if family not in {"manylinux", "macosx", "win"} or family in wheels:
            raise ValueError(f"unexpected wheel platform: {wheel.name}")
        wheels[family] = wheel
    if wheels.keys() != {"manylinux", "macosx", "win"}:
        raise ValueError("expected one Linux, macOS and Windows wheel")

    paths = sorted([*(directory / name for name in DESKTOP), *wheels.values()], key=lambda path: path.name)
    extra = sorted(set(directory.glob("XPPLab-*")) - set(paths))
    if extra:
        raise ValueError(f"unexpected desktop packages: {', '.join(p.name for p in extra)}")
    for path in paths:
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"missing or empty release package: {path.name}")
    return paths


def release_changes(version, publish):
    history = (ROOT / "docs/whats-new.md").read_text(encoding="utf-8")
    sections = re.split(r"^## (.+)$", history, flags=re.MULTILINE)
    content = dict(zip(sections[1::2], (section.strip() for section in sections[2::2])))
    if content.get(version):
        return content[version]
    if not publish and content.get("Not released yet"):
        return content["Not released yet"]
    raise ValueError(f"missing release sheet section '## {version}' in docs/whats-new.md")


def python_install(paths, version, publish):
    if publish:
        return f"```\npython -m pip install xpplab=={version}\n```"
    wheels = "\n".join(f"- [{path.name}](./{path.name})" for path in paths if path.suffix == ".whl")
    return ("Extract this bundle, then choose the wheel for your platform and install it "
            "with `python -m pip install ./<wheel-file>` using its filename.\n\n"
            f"{wheels}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--tag", help="render public release notes for this matching tag")
    args = parser.parse_args()
    try:
        version = project_version()
        tag = f"v{version}"
        publish = args.tag is not None
        if publish and args.tag != tag:
            raise ValueError(f"the release tag must match the stable project version {tag}")
        changes = release_changes(version, publish)
        checksums = []
        paths = check_assets(args.directory, version)
        for path in paths:
            with path.open("rb") as package:
                checksums.append(f"{hashlib.file_digest(package, 'sha256').hexdigest()}  {path.name}")
        checksum_text = "\n".join(checksums) + "\n"
        template = (ROOT / ".github/release-notes.md").read_text(encoding="utf-8")
        asset_prefix = (f"https://github.com/CesarPerdomoDiaz/xpplab/releases/download/{tag}/"
                        if publish else "./")
        notes = template.replace("@VERSION@", version).replace("@ASSET_PREFIX@", asset_prefix)
        notes = notes.replace("@PYTHON_INSTALL@", python_install(paths, version, publish))
        notes = notes.replace("@CHANGES@", changes)
        if not publish:
            notes = ("**Release preview from the current development branch.** "
                     "Extract the `release-assets` bundle to use the package links below.\n\n" + notes)
        notes += f"\n## Checksums (SHA-256)\n\n```text\n{checksum_text}```\n"
        (args.directory / "SHA256SUMS").write_text(checksum_text, encoding="utf-8", newline="\n")
        (args.directory / "notes.md").write_text(notes, encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"release assets: {exc}\n")


if __name__ == "__main__":
    main()

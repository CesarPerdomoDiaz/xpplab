"""Add pinned release snapshots to an existing GitHub Pages build."""

import argparse
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).with_name("docs_versions.json")
BASE = "https://cesarperdomodiaz.github.io/xpplab/"
RELEASES = "https://github.com/CesarPerdomoDiaz/xpplab/releases/"
SOURCE = "https://github.com/CesarPerdomoDiaz/xpplab/blob/"


def build_snapshot(version, commit, target, scratch, releases):
    tag = f"v{version}"
    tag_commit = subprocess.check_output(
        ["git", "rev-parse", f"refs/tags/{tag}^{{commit}}"], cwd=ROOT, text=True
    ).strip()
    if tag_commit != commit:
        raise ValueError(f"{tag} resolved to {tag_commit}, expected {commit}")

    with TemporaryDirectory(dir=scratch) as temp:
        checkout = Path(temp) / "source"
        archive = subprocess.check_output(["git", "archive", "--format=zip", commit], cwd=ROOT)
        with ZipFile(io.BytesIO(archive)) as files:
            files.extractall(checkout)
        config = checkout / "versioned-mkdocs.yml"
        config.write_text(json.dumps({
            "INHERIT": "mkdocs.yml",
            "site_url": f"{BASE}{version}/",
            "edit_uri": f"blob/{tag}/docs/",
            "theme": {"custom_dir": str(ROOT / "tools/docs-theme")},
            "extra": {"docs_version": version, "docs_releases": releases},
        }), encoding="utf-8")

        package = str(Path(temp) / "package")
        subprocess.run([sys.executable, "-m", "pip", "install", "--no-deps", "--target", package, "."],
                       cwd=checkout, check=True)
        env = dict(os.environ, PYTHONPATH=package)
        subprocess.run([sys.executable, "tools/make_gallery.py"], cwd=checkout, env=env, check=True)
        subprocess.run([sys.executable, "-m", "mkdocs", "build", "--strict", "-f", str(config),
                        "-d", str(target)], cwd=checkout, env=env, check=True)

    for page in target.rglob("*.html"):
        html = page.read_text(encoding="utf-8")
        updated = html.replace("https://github.com/CesarPerdomoDiaz/xppstudio/releases/", RELEASES)
        updated = updated.replace(f'{RELEASES}latest/download/', f'{RELEASES}download/{tag}/')
        updated = updated.replace(f'{RELEASES}latest"', f'{RELEASES}tag/{tag}"')
        updated = updated.replace(f"{SOURCE}main/", f"{SOURCE}{tag}/")
        if html != updated:
            page.write_text(updated, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    options = parser.parse_args()
    site = options.site.resolve()
    if not (site / "index.html").is_file() or not (site / "versions/index.html").is_file():
        parser.error("build the current MkDocs site before adding release snapshots")
    versions = json.loads(MANIFEST.read_text(encoding="utf-8"))
    seen = set()
    for version, commit in versions:
        if (not re.fullmatch(r"\d+\.\d+\.\d+", version) or version in seen
                or not re.fullmatch(r"[0-9a-f]{40}", commit)):
            parser.error("expected unique release versions and full commit IDs")
        seen.add(version)
    if not versions:
        parser.error("at least one stable release is required")

    with TemporaryDirectory(dir=site.parent) as directory:
        scratch = Path(directory)
        releases = [version for version, _ in versions]
        for version, commit in versions:
            build_snapshot(version, commit, scratch / version, scratch, releases)
        shutil.copytree(site, scratch / "dev", ignore=shutil.ignore_patterns("dev", "stable", *seen))
        shutil.copytree(scratch / versions[0][0], scratch / "stable")
        for directory in ["dev", "stable", *(version for version, _ in versions)]:
            shutil.copytree(scratch / directory, site / directory, dirs_exist_ok=False)


if __name__ == "__main__":
    main()

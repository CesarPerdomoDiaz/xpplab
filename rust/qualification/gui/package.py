"""Package the optional native prototype, pinned dependency notices and an example."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    host = next(line.split(": ")[1] for line in subprocess.check_output(
        ["rustc", "-vV"], text=True).splitlines() if line.startswith("host: "))
    git = subprocess.check_output(["git","rev-parse","HEAD"], cwd=ROOT, text=True).strip()
    opts = ["--manifest-path", str(HERE/"Cargo.toml"), "--locked"]
    used = subprocess.check_output(["cargo","tree",*opts,"--target",host,"-e","normal,build",
                                    "--prefix","none","--format","{p}"],text=True)
    ids = {tuple(line.split()[:2]) for line in used.splitlines()}
    meta = json.loads(subprocess.check_output(["cargo","metadata",*opts,"--format-version","1",
                                               "--filter-platform",host]))
    args.out.mkdir(parents=True, exist_ok=True)
    executable = "xpplab-rust" + (".exe" if args.binary.suffix.lower() == ".exe" else "")
    archive = args.out/f"xpplab-rust-native-prototype-{host}.zip"
    records = []
    supplements = json.loads((HERE/"notices/sources.json").read_text(encoding="utf-8"))
    copied_notices = set()
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, strict_timestamps=False) as z:
        # Preserve executable permissions when a Windows-built or Unix-built file is unpacked.
        info = ZipInfo.from_file(args.binary, executable)
        info.create_system = 3
        info.external_attr = 0o100755 << 16
        info.compress_type = ZIP_DEFLATED
        z.writestr(info,args.binary.read_bytes())
        z.write(HERE/"oscillator.ode","oscillator.ode")
        z.write(HERE/"limit-cycle.ode","limit-cycle.ode")
        z.write(HERE/"Cargo.lock","Cargo.lock")
        z.write(ROOT/"LICENSE","LICENSE")
        z.writestr("README.txt",f"Experimental XPP Lab Rust desktop for {host}.\n"
                   f"Launch ./{executable} to open the bundled model, or ./{executable} oscillator.ode.\n"
                   "Edit k or initial x, run the integration, inspect the time series and phase plane, "
                   "then export CSV or a Python replay. Replay needs the experimental xpplab wheel from the same build.\n"
                   f"Run ./{executable} limit-cycle.ode and select Scientific analysis for shooting, phase response, spectra, sections and frequency response.\n"
                   "The standalone application executes xpplab-core directly. It requires the platform graphics runtime.\n"
                   "On Ubuntu with X11, install libxkbcommon-x11-0 and a working OpenGL driver.\n"
                   f"Source revision: {git}\n")
        for pkg in meta["packages"]:
            name, version = pkg["name"], pkg["version"]
            if not pkg["source"] or (name,"v"+version) not in ids:
                continue
            src = Path(pkg["manifest_path"]).parent
            files = [p for p in src.iterdir() if p.is_file() and p.name.lower().startswith(
                ("license","licence","copying","notice","copyright","ofl"))]
            if pkg.get("license_file"):
                files.append(src/pkg["license_file"])
            # Default typefaces are embedded. Include the font authors' accompanying notices.
            if name == "epaint_default_fonts":
                files += [p for p in src.rglob("*") if p.is_file() and p.suffix.lower() in (".txt",".md")]
            names = []
            for path in sorted(set(files)):
                if path.is_file() and path.is_relative_to(src):
                    dest = f"licenses/{name}-{version}/{path.relative_to(src).as_posix()}"
                    z.write(path,dest)
                    names.append(dest)
            references = supplements.get(f"{name}@{version}", [])
            for entry in references:
                filename = entry["file"]
                dest = "licenses/upstream/"+filename
                if dest not in copied_notices:
                    z.write(HERE/"notices"/filename,dest)
                    copied_notices.add(dest)
                names.append(dest)
            if not names:
                raise RuntimeError(f"No license notice available for {name} {version}")
            records.append({"package":name,"version":version,"license":pkg["license"],"source":pkg["source"],
                            "repository":pkg["repository"],"authors":pkg["authors"],"notices":names,
                            "supplemental_sources":[entry["upstream"] for entry in references]})
        z.writestr("dependencies.json",json.dumps(records,indent=2))
        z.writestr("build.json",json.dumps({"target":host,"revision":git,"executable":executable,"numerical_engine":"xpplab-core","engine_linkage":"static","c_engine_required":False,
                   "executable_sha256":hashlib.sha256(args.binary.read_bytes()).hexdigest()},indent=2))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (args.out/(archive.name+".sha256")).write_text(f"{digest}  {archive.name}\n",encoding="ascii")
    print(archive.name,digest,len(records),"platform dependencies")


if __name__ == "__main__":
    main()

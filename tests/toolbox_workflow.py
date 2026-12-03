"""Installed toolbox discovery, cancellation, native chart/CSV and exact replay."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

try:
    import numpy as np
except ImportError:
    sys.exit(77)

ROOT = Path(__file__).resolve().parents[1]
APP = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "python/src"))
import xpplab as xs


def install(directory, title, package, module, action, version, manifest):
    """Unpacked wheel layout, including the distribution's extra metadata."""
    meta = directory / f"{package.replace('-', '_')}-{version}.dist-info"
    extra = meta / "extra_metadata"
    extra.mkdir(parents=True)
    (meta / "METADATA").write_text(f"Metadata-Version: 2.3\nName: {package}\nVersion: {version}\n")
    (meta / "entry_points.txt").write_text(f"[xpplab.toolbox]\n{title} = {module}:{action}\n")
    shutil.copyfile(manifest, extra / "xpplab-toolbox.json")


def wait_status(client, text):
    for _ in range(250):
        time.sleep(.04)
        if text in client.command("toolbox status"):
            return
    raise AssertionError(f"expected toolbox status {text!r}, got {client.command('toolbox status')!r}")


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    model = d / "oscillator.ode"
    model.write_text("x'=v\nv'=-4*x\ninit x=1\n@ total=22,dt=.037,meth=rungekutta\ndone\n")
    ref = ROOT / "examples/toolboxes/oscillator-returns"
    install(d, "oscillator-returns", "xpplab-oscillator-returns", "xpplab_oscillator_returns",
            "return_intervals", "0.1.0", ref / "xpplab-toolbox.json")
    shutil.copyfile(ref / "xpplab_oscillator_returns.py", d / "xpplab_oscillator_returns.py")
    slow = d / "slow-manifest.json"
    slow.write_text((ref / "xpplab-toolbox.json").read_text().replace("oscillator-returns", "slow-fixture"))
    install(d, "slow-fixture", "xpplab-slow-fixture", "slow_fixture", "run", "1.0.0", slow)
    (d / "slow_fixture.py").write_text(
        "import time\nfrom xpplab_oscillator_returns import return_intervals\n"
        "def run(model, **kwargs):\n time.sleep(2); return return_intervals(model, **kwargs)\n")
    channel = d / "channel.json"
    os.environ["XPPLAB_CHANNEL"] = str(channel)
    env = dict(os.environ, XPPLAB_PYTHON=sys.executable,
               PYTHONPATH=os.pathsep.join([str(ROOT / "python/src"), str(d)]),
               MPLBACKEND="Agg")
    libs = list(APP.parent.glob("*xppe.*"))
    if libs:
        env["XPPLAB_ENGINE"] = str(next(lib for lib in libs if lib.suffix in (".dll", ".so", ".dylib")))
    args = ["--arg", "variable=X", "--arg", "level=0.1", "--arg", "ascending=true"]
    cli_csv = d / "cli.csv"
    cmd = [sys.executable, "-m", "xpplab.toolbox", "run", "oscillator-returns",
           "--model", str(model), *args, "--csv", str(cli_csv), "--replay", str(d / "cli.py")]
    subprocess.run(cmd, check=True, env=env, cwd=d, timeout=60)
    original = cli_csv.read_bytes()
    cli_csv.unlink()
    subprocess.run([sys.executable, "cli.py"], check=True, env=env, cwd=d, timeout=60)
    assert cli_csv.read_bytes() == original
    if not os.environ.get("DISPLAY") and sys.platform.startswith("linux") and not os.environ.get("WAYLAND_DISPLAY"):
        print("CLI passed; no desktop display")
        sys.exit(77)
    shot, log = d / "app.png", d / "gui.log"
    proc = subprocess.Popen([str(APP), str(model), "--serve", "--screenshot", str(shot),
                             "--frames", "10000", "--log", str(log)], env=env)
    try:
        for _ in range(200):
            if channel.exists():
                break
            if proc.poll() is not None:
                raise RuntimeError(f"desktop exited early with {proc.returncode}")
            time.sleep(.05)
        with xs.app.connect() as client:
            client.command("toolbox list")
            wait_status(client, "installed toolbox entries")
            select = " variable=X level=0.1 ascending=true"
            client.command("toolbox run slow-fixture" + select)
            client.command("toolbox cancel")
            wait_status(client, "Cancelled")
            client.command("toolbox run slow-fixture" + select)
            client.run()
            wait_status(client, "stored run changed")
            client.command("toolbox run oscillator-returns" + select)
            wait_status(client, "xpplab-oscillator-returns 0.1.0")
            output, replay = d / "native.csv", d / "session.py"
            client.command(f"export {output.as_posix()} analysis")
            client.command(f"script {replay.as_posix()}")
            try:
                client.command("quit")
            except xs.app.AppError:
                pass
        assert output.read_bytes() == original, (output.read_bytes()[:240], original[:240])
        assert "xpplab-oscillator-returns" in replay.read_text(encoding="utf-8")
        output.unlink()
        subprocess.run([sys.executable, str(replay)], env=env, cwd=d, timeout=60, check=True)
        assert output.read_bytes() == original
        print("Native CSV, CLI CSV and both version-checked replays match byte for byte")
        data = np.genfromtxt(output, names=True, delimiter=",")
        np.testing.assert_allclose(data["return_interval"], np.pi, rtol=0, atol=6e-5)
        original_replay = replay.read_text(encoding="utf-8")
        wrong = original_replay.replace('version="0.1.0"', 'version="9.9.9"')
        assert wrong != original_replay
        (d / "wrong.py").write_text(wrong, encoding="utf-8")
        failed = subprocess.run([sys.executable, "wrong.py"], env=env, cwd=d,
                                capture_output=True, text=True, timeout=60)
        assert failed.returncode and "requires xpplab-oscillator-returns==9.9.9" in failed.stderr
    finally:
        if proc.poll() is None:
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=10)

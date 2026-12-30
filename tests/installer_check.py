"""The Windows installer: a silent install and uninstall, and a model opened
from the installed app.

usage: installer_check.py XPPLab-Windows-x64.exe model.ode [--required] [--previous INSTALLER]

Run in a Windows account without an existing XPP Lab installation.
The release workflow requires an installer and a working display.
"""
import argparse
import ctypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from ctypes import wintypes
from hashlib import sha256
from pathlib import Path

if sys.platform != "win32":
    print("the installer is for Windows")
    sys.exit(77)

import winreg

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("installer", type=Path)
parser.add_argument("model", type=Path)
parser.add_argument("--required", action="store_true")
parser.add_argument("--previous", type=Path, help="install this older package before the upgrade test")
parser.add_argument("--version", help="expected version in Installed apps")
parser.add_argument("--phase-model", type=Path, help="run the installed radial-clock phase analysis")
parser.add_argument("--fault-injection", action="store_true",
                    help="test a package built with XPPS_INSTALLER_TEST_FAULTS=ON")
parser.add_argument("--uninstall-cleanup", action="store_true",
                    help="test a persistent and a transient lock of an installed file")
parser.add_argument("--fresh-profile", metavar="USER", help="initialize shell folders for a new test account")
args = parser.parse_args()
installer, model = str(args.installer.resolve()), args.model.resolve()
if not Path(installer).exists():
    print("no installer was built: " + installer)
    sys.exit(1 if args.required else 77)
if args.previous is not None and not args.previous.is_file():
    parser.error(f"previous installer does not exist: {args.previous}")
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\XPPLab"
APP = r"Software\XPPLab"
ODE = r"Software\Classes\.ode"
PROGID = r"Software\Classes\XPPLab.ode"
OPEN_WITH = ODE + r"\OpenWithProgids"
FOLDER = "ñandú é"


def read(path, name=""):
    """A HKCU value, or None when the key or the value is missing."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except FileNotFoundError:
        return None


def exists(path):
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, path))
        return True
    except FileNotFoundError:
        return False


def special_folder(csidl):
    buf = ctypes.create_unicode_buffer(1024)
    status = ctypes.windll.shell32.SHGetFolderPathW(0, csidl, 0, 0, buf)
    if status:
        raise OSError(f"cannot find Windows shell folder {csidl} (HRESULT {status & 0xffffffff:#x})")
    return Path(buf.value)


def initialize_test_profile(expected_user):
    # Start-Process with alternate credentials can inherit the caller's
    # environment. Resolve the owner of the current token before using it.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    userenv = ctypes.WinDLL("userenv", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                       ctypes.POINTER(wintypes.HANDLE)]
    userenv.GetUserProfileDirectoryW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x8, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(path))
        if not userenv.GetUserProfileDirectoryW(token, path, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(token)
    profile = Path(path.value)
    who = subprocess.check_output(["whoami.exe"], text=True).strip().rsplit("\\", 1)[-1]
    if who.casefold() != expected_user.casefold() or not profile.name.casefold().startswith(who.casefold()):
        raise OSError(f"unexpected recovery test account or profile: {who}, {profile.name}")
    local, roaming = (profile / "AppData" / part for part in ("Local", "Roaming"))
    temp = local / "Temp"
    programs = roaming / "Microsoft/Windows/Start Menu/Programs"
    desktop = profile / "Desktop"
    for folder in (temp, programs, desktop):
        folder.mkdir(parents=True, exist_ok=True)
    os.environ.update(USERPROFILE=str(profile), LOCALAPPDATA=str(local), APPDATA=str(roaming),
                      TEMP=str(temp), TMP=str(temp))
    return programs, desktop


programs, desktop_folder = (initialize_test_profile(args.fresh_profile) if args.fresh_profile
                            else (special_folder(0x02), special_folder(0x10)))
start_menu = programs / "XPP Lab" / "XPP Lab.lnk"
desktop = desktop_folder / "XPP Lab.lnk"


def state():
    return {"ode": read(ODE), "ode_key": exists(ODE),
            "open_with": read(OPEN_WITH, "XPPLab.ode"),
            "progid": exists(PROGID), "app": exists(APP),
            "uninstall": exists(UNINSTALL), "start": start_menu.exists(),
            "desktop": desktop.exists()}


def fail(msg):
    sys.exit(msg)


def check(ok, what):
    if not ok:
        fail("FAILED: " + what)
    print("ok: " + what)


def native_path(path):
    # Even normpath can retain forward slashes under MSYS2. NSIS
    # requires backslashes for /D and for registered commands.
    native = os.path.normpath(os.path.abspath(path)).replace("/", "\\")
    if len(native) < 3 or native[1:3] != ":\\":
        raise ValueError(f"expected a local absolute Windows test path, got {native!r}")
    return native


def silent_install(*options, target=None, expected=0, package=installer):
    # NSIS wants /D= last and unquoted, so the command line is a string.
    cmd = f'"{package}" /S ' + " ".join(options)
    if target is not None:
        cmd += f" /D={native_path(target)}"
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    check(r.returncode == expected,
          f"the silent install ({options}, {target}) exits {expected} (got {r.returncode})")


@contextmanager
def deny_file_replacement(path):
    """Allow reads and hold a real Windows handle that denies writes and deletion."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                    ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                    wintypes.HANDLE)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL
    handle = kernel32.CreateFileW(str(path), 0x80000000, 1, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel32.CloseHandle(handle)


def installed_files(target):
    return {path.relative_to(target): sha256(path.read_bytes()).digest()
            for path in target.rglob("*") if path.is_file()}


def installed_registry():
    paths = (UNINSTALL, APP, ODE, OPEN_WITH, PROGID, PROGID + r"\DefaultIcon",
             PROGID + r"\shell\open\command")
    snapshots = {}
    for path in paths:
        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except FileNotFoundError:
            continue
        with key:
            values = [winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1])]
            snapshots[path] = {name: (value, kind) for name, value, kind in values}
    return snapshots


def check_locked_upgrade(target):
    # Give the upgrade something to replace even when both installers use the
    # same payload.
    readme = target / "README.md"
    marked = readme.read_bytes() + b"\nInstaller acceptance marker\n"
    readme.write_bytes(marked)
    files, registry = installed_files(target), installed_registry()
    for name in ("xpplab.exe", "xpplab-batch.exe", "SDL3.dll"):
        with deny_file_replacement(target / name):
            silent_install(expected=2)
            check(installed_files(target) == files and installed_registry() == registry,
                  f"upgrade leaves installed files and registry intact while {name} is locked")
    silent_install()
    check(readme.read_bytes() != marked, "the upgrade replaces files after the handle is closed")


def check_interrupted_upgrade(target):
    readme = target / "README.md"
    readme.write_bytes(readme.read_bytes() + b"\nRollback acceptance marker\n")
    files, registry = installed_files(target), installed_registry()
    silent_install("/FAILSTAGE=1", expected=2)
    check(installed_files(target) == files and installed_registry() == registry,
          "a staging write failure leaves the previous package intact")
    silent_install("/FAILREPLACE=4", expected=2)
    check(installed_files(target) == files and installed_registry() == registry,
          "a replacement failure restores every affected installed file")
    transaction = target / ".xpplab-install"
    process = subprocess.Popen(f'"{installer}" /S /PAUSEREPLACE=1')
    try:
        deadline = time.monotonic() + 15
        while not (transaction / ".test-waiting").is_file():
            if process.poll() is not None or time.monotonic() >= deadline:
                fail("setup did not reach the pause after preflight")
            time.sleep(0.05)
        with deny_file_replacement(target / "xpplab.exe"):
            (transaction / ".test-continue").touch()
            check(process.wait(timeout=30) == 2, "setup detects a lock taken after preflight")
        check(installed_files(target) == files and installed_registry() == registry,
              "the late Windows file lock restores the previous package")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
    silent_install("/STOPREPLACE=4", expected=23)
    check((transaction / ".ready").exists() and
          installed_registry() == registry,
          "termination leaves a recovery record and the previous registry state")
    # A staging failure in the second attempt reveals the state after recovery
    # without committing another successful replacement over the restored files.
    silent_install("/FAILSTAGE=1", expected=2)
    check(installed_files(target) == files and installed_registry() == registry,
          "rerunning the installer restores the interrupted package")


def silent_uninstall(target):
    # NSIS starts a second process to run the uninstall.
    r = subprocess.run([str(target / "Uninstall.exe"), "/S"],
                       capture_output=True, timeout=300)
    check(r.returncode == 0, "the silent uninstall exits 0")
    deadline = time.monotonic() + 60
    while ((target / "Uninstall.exe").exists() or exists(UNINSTALL)) and time.monotonic() < deadline:
        time.sleep(0.1)
    check(not (target / "Uninstall.exe").exists() and not exists(UNINSTALL),
          "the uninstall worker removed its executable and registration")


def check_uninstall_locks(target, work):
    # Run NSIS's actual uninstall worker and wait for its own exit code.
    worker = work / "uninstall-worker.exe"
    shutil.copyfile(target / "Uninstall.exe", worker)
    command = f'"{worker}" /S _?={native_path(target)}'
    log = special_folder(0x1c) / "XPPLab" / "uninstall.log"
    data = target / "python" / "xpplab" / "__init__.py"
    files, registry = installed_files(target), installed_registry()
    with deny_file_replacement(data):
        process = subprocess.run(command, cwd=work, timeout=45)
        check(process.returncode == 2 and installed_files(target) == files and
              installed_registry() == registry,
              "a persistent lock leaves every installed file and registry value intact")
    report = log.read_text(encoding="utf-16-le")
    check("win32=32" in report and str(data) in report and "operation=complete" not in report,
          "the uninstall log names the locked Python package file and sharing error")
    print(report.strip().splitlines()[-1])

    with deny_file_replacement(data):
        process = subprocess.Popen(command, cwd=work)
        deadline = time.monotonic() + 10
        try:
            while True:
                try:
                    report = log.read_text(encoding="utf-16-le", errors="ignore")
                except OSError:
                    report = ""
                if f"pid={process.pid} " in report and "operation=probe" in report and "win32=32" in report:
                    break
                if process.poll() is not None or time.monotonic() >= deadline:
                    fail("the new uninstall worker did not report the held file")
                time.sleep(.025)
        except BaseException:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            raise
    check(process.wait(timeout=45) == 0, "the uninstall worker succeeds when the transient lock closes")
    report = log.read_text(encoding="utf-16-le")
    check("operation=complete" in report, "the uninstall log records completed cleanup")


def open_model(exe, work):
    """Run the installed app on a copy of the model, from another folder."""
    models = work / "modelos" / FOLDER
    src = models / "mi modelo ñandú.ode"
    models.mkdir(parents=True)
    shutil.copyfile(model, src)
    elsewhere = work / "otra carpeta"
    elsewhere.mkdir()
    shot = models / "captura.png"
    log = models / "registro.txt"
    env = dict(os.environ, PATH=os.pathsep.join(
        str(Path(os.environ["SystemRoot"]) / part) for part in ("System32", "")),
        XPPLAB_DOCUMENTS=str(work))
    r = subprocess.run([str(exe), str(src), "--cmd", "run",
                        "--cmd", "auto steady iapp", "--screenshot", str(shot),
                        "--log", str(log), "--frames", "4"],
                       cwd=elsewhere, capture_output=True, text=True, env=env,
                       timeout=120)
    err = Path(str(shot) + ".err")
    if r.returncode != 0 and err.exists() and any(
            k in err.read_text() for k in
            ("SDL_Init", "SDL_CreateWindow", "SDL_CreateRenderer")):
        print("no window available: " + err.read_text().strip())
        return None
    check(r.returncode == 0, f"the installed app exits 0 ({r.stderr!r})")
    check(shot.read_bytes()[:4] == b"\x89PNG", "the screenshot is a PNG")
    lines = log.read_text(encoding="utf-8").splitlines()
    check(any(line.startswith(f"Loaded {src.name}: ") for line in lines),
          f"the app loaded {src.name} from its first argument")
    check(any(line == "AUTO computed 42 points." for line in lines),
          "the installed engine ran AUTO on Morris-Lecar")
    return True


def measure_phase(exe, work):
    shot, log = work / "phase.png", work / "phase.log"
    env = dict(os.environ, PATH=os.pathsep.join(
        str(Path(os.environ["SystemRoot"]) / part) for part in ("System32", "")),
        XPPLAB_DOCUMENTS=str(work))
    result = subprocess.run([
        str(exe), str(args.phase_model.resolve()),
        "--cmd", "set total=6.283185307179586 dt=0.015707963267948967",
        "--cmd", "run", "--cmd", "prc stored", "--cmd", "phase 0 0.8",
        "--screenshot", str(shot), "--log", str(log), "--frames", "8",
    ], cwd=work, env=env, capture_output=True, timeout=120)
    check(result.returncode == 0 and shot.is_file() and log.is_file(),
          "the installed app renders native phase analysis")
    phase = re.search(r"Asymptotic phase ([0-9.eE+-]+) cycles", log.read_text(encoding="utf-8"))
    check(phase and abs(float(phase[1]) - 0.25) < 2e-4,
          "the installed radial clock measures one quarter of a cycle")


def round_(assoc, desktop_shortcut):
    other = "XPPLabTest.other"
    created_ode = assoc and not exists(ODE)
    if created_ode:
        winreg.SetValue(winreg.HKEY_CURRENT_USER, ODE, winreg.REG_SZ, other)
    try:
        return round_inner(assoc, desktop_shortcut)
    finally:
        if created_ode and read(ODE) == other:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, ODE)


def round_inner(assoc, desktop_shortcut):
    with tempfile.TemporaryDirectory() as t:
        work = Path(t)
        target = work / FOLDER / "XPP Lab"
        before = state()
        options = ["/ASSOC=1"] if assoc else []
        if desktop_shortcut:
            options.append("/DESKTOP=1")
        previous = str(args.previous.resolve()) if assoc and args.previous else None
        try:
            silent_install(*options, target=target, package=previous or installer)
            exe = target / "xpplab.exe"
            check(exe.exists() and (target / "Uninstall.exe").exists(),
                  "the app and the uninstaller are in the folder")
            for payload in ("libxppe.dll", "SDL3.dll", "xpplab-batch.exe", "LICENSE",
                            "THIRD-PARTY-NOTICES.md", "examples/lecar.ode",
                            "python/xpplab/__init__.py"):
                check((target / payload).is_file(), f"installer includes {payload}")
            check(not (target / "xpplab").exists(), "wheel-only files are excluded")
            now = state()
            check(now["uninstall"], "it is listed under Installed apps")
            check(read(UNINSTALL, "InstallLocation") == native_path(target),
                  "the listing records the folder")
            check(now["start"], "the Start menu entry exists")
            check(now["desktop"] == (before["desktop"] or desktop_shortcut),
                  "the desktop shortcut exists only when asked for")
            if assoc:
                cmd = read(PROGID + r"\shell\open\command")
                check(now["open_with"] == "" and cmd == f'"{native_path(exe)}" "%1"',
                      "the .ode Open with entry points to the installed app")
            else:
                check(not now["progid"] and now["open_with"] == before["open_with"],
                      "without /ASSOC=1 Open with stays as it was")
            check(now["ode"] == before["ode"], "the existing .ode default is preserved")
            saved_model = target / "python" / "my model.ode"
            shutil.copyfile(model, saved_model)
            if assoc:
                silent_install(target=work / "different folder", expected=2)
                previous_version = read(UNINSTALL, "DisplayVersion") if previous else "0.0.0"
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL, 0,
                                    winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "99.0.0")
                    silent_install(expected=2)
                    winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, previous_version)
                if args.fault_injection:
                    check_interrupted_upgrade(target)
                check_locked_upgrade(target)
                check(state() == now and
                      read(UNINSTALL, "InstallLocation") == native_path(target),
                      "an upgrade reuses the custom folder and preserves optional entries")
                check(read(UNINSTALL, "DisplayVersion") not in (None, previous_version, "99.0.0"),
                      "the upgrade records its installed version")
            if args.version:
                check(read(UNINSTALL, "DisplayVersion") == args.version,
                      f"Installed apps reports {args.version}")
            opened = open_model(exe, work)
            if opened and assoc and args.phase_model:
                measure_phase(exe, work)
            package_files = set(installed_files(target)) - {saved_model.relative_to(target)}
            if assoc and args.uninstall_cleanup:
                check_uninstall_locks(target, work)
        finally:
            uninstaller = target / "Uninstall.exe"
            if uninstaller.exists():
                silent_uninstall(target)
        check(saved_model.read_bytes() == model.read_bytes(), "the upgrade and uninstall preserve user models")
        leftovers = [str(path) for path in sorted(package_files) if (target / path).exists()]
        check(not leftovers, f"the uninstall removed all installed package files (leftovers: {leftovers})")
        check(state() == before,
              "the registry and shortcuts are as before the install")
        return opened


before = state()
check(not any(before[key] for key in ("uninstall", "app", "progid", "start"))
      and before["open_with"] is None, "the test account has no XPP Lab installation")
with tempfile.TemporaryDirectory() as occupied:
    existing = Path(occupied) / "existing.ode"
    existing.write_text("user model", encoding="utf-8")
    silent_install(target=Path(occupied), expected=2)
    check(existing.read_text(encoding="utf-8") == "user model" and state() == before,
          "setup refuses a nonempty destination and leaves it intact")

results = [round_(True, True)]
created_shortcut = not desktop.exists()
if created_shortcut:
    desktop.write_bytes(b"existing shortcut")
try:
    original_shortcut = desktop.read_bytes()
    results.append(round_(False, True))
    check(desktop.read_bytes() == original_shortcut,
          "setup and uninstall preserve a pre-existing desktop shortcut")
finally:
    if created_shortcut:
        desktop.unlink(missing_ok=True)
if not all(results):
    sys.exit(1 if args.required else 77)

"""Acceptance test in a new local Windows standard user's loaded profile."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import winreg


class ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG),
        ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
        ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
        ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE),
        ("hProcess", wintypes.HANDLE),
    ]


def shell_open(model, work):
    shell = ctypes.WinDLL("shell32", use_last_error=True)
    shell.ShellExecuteExW.argtypes = [ctypes.POINTER(ShellExecuteInfo)]
    shell.ShellExecuteExW.restype = wintypes.BOOL
    info = ShellExecuteInfo(cbSize=ctypes.sizeof(ShellExecuteInfo),
                            fMask=0x1 | 0x40 | 0x100 | 0x400,
                            lpVerb="open", lpFile=str(model),
                            lpDirectory=str(work), nShow=1,
                            lpClass="XPPLab.ode")
    if not shell.ShellExecuteExW(ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    assert info.hProcess, "the Windows shell returned no app process handle"
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    try:
        status = kernel.WaitForSingleObject(info.hProcess, 120_000)
        assert status == 0, f"waiting for the shell-launched app returned {status}"
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(info.hProcess, ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        assert code.value == 0, f"shell-launched app exited {code.value}"
    finally:
        kernel.CloseHandle(info.hProcess)


def use_logged_on_profile():
    # The parent starts us with alternate credentials and some of its own
    # environment. Ask Windows for the profile of our actual process token.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    profile_api = ctypes.WinDLL("userenv", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                       ctypes.POINTER(wintypes.HANDLE)]
    profile_api.GetUserProfileDirectoryW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x8, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(path))
        if not profile_api.GetUserProfileDirectoryW(token, path, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(token)
    profile = Path(path.value)
    user = subprocess.check_output(["whoami.exe"], text=True).strip().split("\\")[-1]
    assert user.casefold() == "xpplabacceptance", f"unexpected test principal: {user}"
    assert profile.name.casefold().startswith("xpplabacceptance"), f"unexpected profile: {profile}"
    local = profile / "AppData" / "Local"
    temp = local / "Temp"
    os.environ.update(USERPROFILE=str(profile), LOCALAPPDATA=str(local),
                      APPDATA=str(profile / "AppData" / "Roaming"),
                      TEMP=str(temp), TMP=str(temp))
    for folder in (profile / "Desktop", temp):
        folder.mkdir(parents=True, exist_ok=True)
    print(f"Using fresh profile {profile.name} for standard user {user}.")


assert not ctypes.windll.shell32.IsUserAnAdmin(), "test account must be a standard user"
use_logged_on_profile()
for tool in ("python.exe", "git.exe", "gcc.exe", "cmake.exe"):
    assert shutil.which(tool) is None, f"{tool} is visible to the test account"
print("Developer tools absent from the test account's PATH.")

installer, example = (Path(arg).resolve() for arg in sys.argv[1:])
subprocess.run([sys.executable, "-u", "installer_check.py", str(installer),
                str(example), "--required"], check=True)

with tempfile.TemporaryDirectory() as scratch:
    work = Path(scratch)
    model = work / "Modelo ñandú.ode"
    shutil.copyfile(example, model)
    target = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "XPP Lab"
    assert not target.exists(), "the standard user's default install folder already exists"
    try:
        subprocess.run([str(installer), "/S", "/ASSOC=1"], check=True, timeout=120)
        exe = target / "xpplab.exe"
        assert exe.is_file(), "per-user default target is missing"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Classes\.ode\OpenWithProgids") as key:
            assert winreg.QueryValueEx(key, "XPPLab.ode")[0] == ""
        command_key = r"Software\Classes\XPPLab.ode\shell\open\command"
        shot, log = work / "shell.png", work / "shell.log"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, command_key, access=winreg.KEY_ALL_ACCESS) as key:
            original, registry_type = winreg.QueryValueEx(key, "")
            assert original == f'"{exe}" "%1"'
            # Preserve the installed app and the shell's %1 substitution.
            # Append bounded test options so the window closes on its own.
            options = ["--cmd", "auto steady iapp", "--screenshot", str(shot),
                       "--log", str(log), "--frames", "8"]
            command = original + " " + subprocess.list2cmdline(options)
            winreg.SetValueEx(key, "", 0, registry_type, command)
            os.environ["XPPLAB_DOCUMENTS"] = str(work)
            try:
                shell_open(model, work)
            finally:
                winreg.SetValueEx(key, "", 0, registry_type, original)
        assert shot.read_bytes().startswith(b"\x89PNG")
        result = log.read_text(encoding="utf-8")
        assert "Loaded Modelo ñandú.ode:" in result
        assert "AUTO computed 42 points." in result
        print("Windows Shell opened a Unicode .ode by XPP Lab's registered ProgID and ran AUTO.")
    finally:
        uninstaller = target / "Uninstall.exe"
        if uninstaller.exists():
            subprocess.run([str(uninstaller), "/S"], check=True, timeout=120)
            deadline = time.monotonic() + 30
            while uninstaller.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            assert not uninstaller.exists(), "the shell test left the app installed"

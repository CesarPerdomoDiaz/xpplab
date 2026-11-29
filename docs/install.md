# Installing XPP Lab

XPP Lab comes ready to run on Windows, macOS and Linux, and as a Python
package. Nothing else is needed: no X server, no compiler, no Terminal
commands beyond the ones below.

| Your computer | Download |
|---|---|
| Windows 10 or 11, 64-bit | [Per-user installer](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.exe) or [portable ZIP](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Windows-x64.zip) |
| macOS 11 or later, Apple silicon or Intel | [XPPLab-macOS.dmg](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-macOS.dmg) |
| Linux, x86-64 | [AppImage](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.AppImage) or [tarball](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/XPPLab-Linux-x86_64.tar.gz) |

These links give the latest stable release. To check the downloaded file,
use its [SHA-256 checksum](https://github.com/CesarPerdomoDiaz/xpplab/releases/latest/download/SHA256SUMS).
Older packages and their release notes are in the
[release archive](https://github.com/CesarPerdomoDiaz/xpplab/releases).

The apps are not yet signed with a paid certificate (an Authenticode
certificate on Windows, Apple's notarization on macOS). That is why
Windows and macOS ask you to confirm the first time you open them. The
steps below show how.

## Windows

### With the installer

1. Download `XPPLab-Windows-x64.exe` from the release's assets and run it.
2. If Windows shows "Windows protected your PC", click **More info**, then
   **Run anyway**. Windows asks only the first time. The installer is not
   signed yet, which is why it asks.
3. The installer lists what to add. XPP Lab itself and its Start menu entry
   are always installed. Two boxes are off until you tick them:
    - **Desktop shortcut**.
    - **Add XPP Lab to Open with for .ode files**. Use Windows' **Open with**
      menu to launch a model. You can also choose XPP Lab as the default
      there.
4. Click **Install**, then open **XPP Lab** from the Start menu.

The installer needs no administrator rights. It puts XPP Lab in
`%LOCALAPPDATA%\Programs\XPP Lab` for your user only; the folder page lets
you choose another empty folder. To upgrade, close XPP Lab and finish any
batch runs, then run the newer installer and accept the existing installation
folder. Setup checks the installed executables and DLLs before copying files
and stops if any cannot be opened for writing. Keep XPP Lab closed until setup
finishes. If copying fails after that check, fix the reported problem and
rerun the installer to finish replacing the files.

To remove XPP Lab, open **Settings > Apps > Installed apps**, choose **XPP
Lab** and click **Uninstall**. This removes the packaged files, the
shortcuts created by the installer and its entry in **Open with**.
Keep your models and results in a workspace outside the installation
folder, especially if you edit a bundled example.

To install or remove with no windows, for example on many computers, run
`XPPLab-Windows-x64.exe /S`. Add `/ASSOC=1` to register with **Open with** and
`/DESKTOP=1` for the desktop shortcut; neither is added unless you ask.
`/D=C:\Users\you\XPP Lab` chooses the folder; it must come last and have no
quotes.
The uninstaller is `Uninstall.exe` in the install folder, also with `/S`.

### Without installing

1. Download `XPPLab-Windows-x64.zip` and unzip it anywhere: your
   Documents, the Desktop or a USB stick. It needs no installation and no
   administrator rights.
2. Open the folder and run `xpplab.exe`.
3. If Windows shows "Windows protected your PC", click **More info**, then
   **Run anyway**. Windows asks only the first time.

To remove XPP Lab, delete the folder.

### What is installed

The folder holds the app, the engine (`libxppe.dll`), SDL (`SDL3.dll` and
`libiconv-2.dll`), XPPAUT's example models in `examples`, and the licences.

### Opening a model

`xpplab.exe` takes the path of a model as its first argument, so a
double-click on an `.ode` file (if XPP Lab is your Windows default), **Open with**,
a dragged file and `xpplab.exe model.ode` in a terminal all open it. The
folder you start from does not matter, and the path may have spaces and
letters such as `ñ` or `é`.

## macOS

1. Download `XPPLab-macOS.dmg` and open it.
2. Drag the app to **Applications**.
3. Open it from Applications. The first time, macOS says it cannot check
   the app:
    - **macOS 15 and later:** click **Done**, open **System Settings >
      Privacy & Security**, scroll down to the message about the app,
      click **Open Anyway** and confirm.
    - **macOS 14 and earlier:** Control-click the app (or right-click it),
      choose **Open**, then **Open** again.

If macOS instead says the app "is damaged and can't be opened", the
download's quarantine mark is to blame, not the app. Remove the mark in
Terminal, then open the app as above:

```bash
xattr -dr com.apple.quarantine /Applications/xpplab.app
```

The app runs natively on both Apple silicon and Intel Macs.

## Linux

```bash
tar xzf XPPLab-Linux-x86_64.tar.gz
XPPLab-Linux-x86_64/xpplab
```

The folder holds the app, the engine (`libxppe.so`), SDL (`libSDL3.so`),
the example models and the licences, and it runs from
wherever you put it. It is built on Ubuntu 22.04 and needs a desktop with
X11 or Wayland and OpenGL, which every desktop distribution has. If it does
not start, run it from a terminal: the message says what is missing.

### AppImage

Download `XPPLab-Linux-x86_64.AppImage` from the release's assets. On
desktop Linux, mark the file as executable and open it. You can also run
these commands:

```bash
chmod +x XPPLab-Linux-x86_64.AppImage
./XPPLab-Linux-x86_64.AppImage
```

If the system cannot mount the image with FUSE, use this command:

```bash
./XPPLab-Linux-x86_64.AppImage --appimage-extract-and-run
```

or unpack it once with `--appimage-extract` and start
`squashfs-root/AppRun`. It holds the app, the engine (`libxppe.so`) and
SDL (`libSDL3.so`); the system's C library, X11 or Wayland, and OpenGL
come from your distribution, as with the tarball. It is built on Ubuntu
22.04, so it needs glibc 2.35 or later. The Help pages are inside the
program, and `python fetch` downloads into your own user folder (or
`XPPLAB_RUNTIME_DIR`), so neither depends on the read-only image.

The image carries a `.desktop` file and a MIME type for `.ode` files, which
tools such as AppImageLauncher use to add XPP Lab to the menu and to open
`.ode` files with it.

## Python

The Python package runs the same engine, AUTO included, on Python 3.9 or
later on all three systems. It is on [PyPI](https://pypi.org/project/xpplab/),
with a ready-built wheel for each system, so nothing is compiled on your
machine:

```bash
pip install xpplab
```

For plots and data frames, add the extras: `pip install "xpplab[all]"`.
The wheels are also attached to each
[release](https://github.com/CesarPerdomoDiaz/xpplab/releases). Then
follow the [Python quick start](python/quickstart.md).

## Updating

Open **Help > Check for updates** to see the installed version and release
history. Follow **Check the latest stable release** to compare versions
and choose a download. Close the app before replacing it. For the
Windows installer, run the new installer for the same installation
folder. For portable packages, unpack the new copy into a fresh
folder and reopen your models from your workspace.

## Checking a download

Each release lists the SHA-256 checksum of every file, in its notes and in
the file `SHA256SUMS`. To compare, compute the checksum of your download:

| System | Command |
|---|---|
| Windows (PowerShell) | `Get-FileHash XPPLab-Windows-x64.zip` |
| macOS | `shasum -a 256 XPPLab-macOS.dmg` |
| Linux | `sha256sum XPPLab-Linux-x86_64.tar.gz` |

## Building from source

To build XPP Lab yourself, or on a system without a download, see
[Building from source](https://github.com/CesarPerdomoDiaz/xpplab#building-from-source)
in the README. You need a C compiler, CMake 3.20 or later, and SDL 3 for
the app.

## Something went wrong?

Please [open an issue](https://github.com/CesarPerdomoDiaz/xpplab/issues/new/choose)
with your system, the version (in **Help > About XPP Lab**), and what you saw.

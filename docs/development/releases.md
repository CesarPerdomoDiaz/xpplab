# Building a release

Use patch releases for bug fixes and minor releases for compatible
features. Keep experimental prereleases separate from stable downloads.
Record the features included, test runs and package hashes in the handover.

The corrected C-based 0.3.0 candidate is ready for maintainer review. Its release sheet explains the CVODE tolerance change and historical compatibility setting, and lists the installed-package tests and exact checksums. [Corrected 0.3.0 candidate](release-0.3.0-cvode.md)

1. Set the same version in CMake, `pyproject.toml` and `CITATION.cff`.
   Give that version a section in [What's new](../whats-new.md). CMake uses
   the project version in the app and in Windows and macOS metadata.
2. Dispatch `gh workflow run release.yml --ref BRANCH` for the candidate.
   An optional `previous_installer_run` identifies a verified release
   artifact with an older NSIS installer for the Windows upgrade test.
3. Verify the candidate's source CI, the release workflow and the exact
   packages. Download its `release-assets` artifact. Compare
   `SOURCE_COMMIT` with the Actions head and intended tag commit, and
   verify every package against `SHA256SUMS`. The release workflow also
   verifies the archived digests, runs the AppImage from a FUSE mount and
   installs the archived Windows package under a fresh standard user over
   the public 0.2.0 installer. Require those jobs and the separate
   fault-injected Windows installer recovery job to pass for the same source.
4. After merging the tested source, render the public notes from those
   same packages with `python tools/release_assets.py DIST --tag vVERSION`.
   Verify that the checksum manifest still matches. Stage the release with
   the existing built files and the exact tested commit. Check the draft's
   packages and hashes before publishing it. Tags do not start another build.
5. Publishing on GitHub triggers the PyPI trusted publisher. It checks the
   three wheel digests against the release manifest before uploading. Check
   the GitHub and PyPI downloads and test clean installs from the public
   files.
6. Add the published version and peeled tag commit as the first entry in
   `tools/docs_versions.json`. The Pages build puts each archived manual
   at its version URL, gives the first one the `/stable/` alias, and keeps
   the development site at `/dev/` and its existing URLs. Check the
   version chooser and a deep link from the archived install guide.

Publish fixes as patch versions when they can ship independently.
Use a minor version for an independently usable scientific or desktop
feature, such as the first editable model builder workflow. The next
substantial development target is 0.3.0. Experimental releases use an
explicit prerelease version and a separate GitHub prerelease. Publish a
stable tag only after the package acceptance described above.

Automatic updates require separate acceptance and signing setup.
See [desktop updates](../design/updates.md).

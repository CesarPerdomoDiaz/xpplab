# Building a release

Use patch releases for bug fixes and minor releases for compatible
features. Keep experimental prereleases separate from stable downloads.
Record the features included, test runs and package hashes in the handover.

1. Set the same version in CMake, `pyproject.toml` and `CITATION.cff`.
   Give that version a section in [What's new](../whats-new.md). CMake uses
   the project version in the app and in Windows and macOS metadata.
2. Dispatch `gh workflow run release.yml --ref BRANCH` for the candidate.
   An optional `previous_installer_run` identifies a verified release
   artifact with an older NSIS installer for the Windows upgrade test.
3. Verify the candidate's source CI, the release workflow and the exact
   packages. Download its `release-assets` artifact. Compare
   `SOURCE_COMMIT` with the Actions head and intended tag commit, and
   verify every package against `SHA256SUMS`.
4. After merging the tested source, render the public notes from those
   same packages with `python tools/release_assets.py DIST --tag vVERSION`.
   Verify that the checksum manifest still matches. Stage the release with
   the existing built files and the exact tested commit. Check the draft's
   packages and hashes before publishing it. Tags do not start another build.
5. Publishing on GitHub triggers the PyPI trusted publisher. It checks the
   three wheel digests against the release manifest before uploading. Check
   the GitHub and PyPI downloads and test clean installs from the public
   files.

Publish fixes as patch versions when they can ship independently.
Use a minor version for an independently usable scientific or desktop
feature, such as the first editable model builder workflow. The next
substantial development target is 0.3.0. Experimental releases use an
explicit prerelease version and a separate GitHub prerelease. Publish a
stable tag only after the package acceptance described above.

Automatic updates require separate acceptance and signing setup.
See [desktop updates](../design/updates.md).

## Permanent archive

Zenodo's GitHub integration can archive a public source repository when
it publishes a release and assign a version DOI. For an existing tag,
prepare a manual archive from the exact tagged source. Include the
release sheet and checksum manifest so readers can identify the matching
binaries. Check the archive metadata and attribution with the maintainer
before publishing a record. Add the assigned version DOI to the citation
metadata and release documentation after the record is public.
[GitHub archiving guidance](https://docs.github.com/en/repositories/archiving-a-github-repository/referencing-and-citing-content)

For 0.2.0, the release tag is `v0.2.0` and its source is
`a5385f726a943696996078d694c0a968f787289f`. Preserve its release sheet,
`SHA256SUMS` and the `SOURCE_COMMIT` file from the verified build. Record
the version DOI once the archive has been checked and published. Include
the publisher and license with the version-specific citation. Keep the
version DOI alongside the general project citation for reproducibility.
[0.2.0 release](https://github.com/CesarPerdomoDiaz/xpplab/releases/tag/v0.2.0) ·
[Verified release build](https://github.com/CesarPerdomoDiaz/xpplab/actions/runs/46268602742) ·
[Zenodo software archiving](https://help.zenodo.org/docs/github/)

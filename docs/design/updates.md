# Desktop updates

The Help menu shows the installed version and the release history from
`docs/whats-new.md`. Its stable release link opens GitHub in the browser.
Users choose their download and install it. Startup works offline.

## Signing and release metadata

Keep GitHub Releases for installers, portable packages and their notes.
The release workflow builds and verifies those files and can generate
them on a branch through a dry run. SHA-256 checksums detect corruption.
Publisher verification requires a signature chained to a key or
publisher identity already trusted by the installed app.

The Windows prototype uses [The Update Framework](https://theupdateframework.io/spec/)
through [go-tuf](https://github.com/theupdateframework/go-tuf). It runs as a
standalone executable so the SDL application can launch it without blocking
the main thread or linking a second runtime into the numerical application.
TUF verifies metadata expiry, signature thresholds and metadata rollback.
The application also enforces the installed version and stable channel.

[WinSparkle](https://winsparkle.org/guides/getting-started/) has an MIT
license, a C interface, a small Windows DLL and a ready-made update dialog.
Its documented EdDSA API verifies the installer. Authenticating the feed
and release notes before displaying them would require an additional
layer. For macOS, [Sparkle](https://sparkle-project.org/documentation/publishing/)
can verify signed appcasts, release notes and Developer ID-signed bundles.
A separate native Mac updater remains an option. Both paths can use the
release notes from `docs/whats-new.md`.

The Windows prototype checks the top-level TUF repository on a fixed
HTTPS origin. Its two signed targets are `XPPLab-Windows-x64.exe` and
`release-notes.md`. The installer target's signed custom fields are
`version` and `channel`. It checks the release notes before returning them
and downloads the installer only for the exact version selected. Standard
TUF file naming supports consistent snapshots. GitHub Pages can host
the metadata and targets together. Use a separate repository and cache
for a future preview channel.

The experimental helper in `updater/` checks and stages the installer.
Its production root is the literal JSON value `null`, so the production
build returns `unconfigured` before making a network request. The CLI
accepts the installed version and the exact version to stage. The trust
root, TLS configuration and origin are set at build time. The desktop
and release workflow still use manual updating.

The maintainer needs to establish custody for the TUF root, targets,
snapshot and timestamp roles. Use separate keys and keep enough root keys
offline to meet the chosen threshold after losing a device. Restrict access
to the online timestamp and snapshot keys to a protected release
environment. The maintainer can operate TUF with the existing GitHub
repository and owned signing keys. Commit only the reviewed public root to
`updater/trust/production-root.json`. Private keys and development roots
belong outside the production build and release workflow.

- **Windows.** Obtain an Authenticode signing identity from a trusted
  certificate provider or through an eligible Azure Artifact Signing public
  trust profile. Microsoft publishes the eligibility and CI setup. Sign
  and timestamp the application and installer in the release workflow.
  Authenticode identifies the publisher to Windows and is independent of
  the TUF roles. Review the provider's plan and local eligibility before
  paying for a credential.
  [Microsoft signing setup](https://learn.microsoft.com/en-us/azure/trusted-signing/how-to-signing-integrations)
- **macOS.** The Apple Developer Program account holder can create a
  Developer ID Application certificate and arrange CI credentials for
  Apple's notary service. Sign the bundle with hardened runtime, notarize
  the distribution and staple the ticket. Apple lists the annual program
  fee as USD 99 or the applicable local price.
  [Apple Developer ID](https://developer.apple.com/developer-id/) ·
  [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) ·
  [Enrollment and fees](https://developer.apple.com/help/account/membership/program-enrollment/)

## Development tests

Run `go test -v ./...` in `updater/`. Tests generate separate Ed25519
keys in memory for each TUF role and serve the signed fixtures over
local TLS. They cover the stable channel, metadata rollback and expiry,
malformed metadata, signature and TLS rejection, redirects, corrupted
and partial downloads, and a staging path that cannot be used.

The Windows test can also upgrade a real installation. Build two NSIS
installers in isolated trees with CMake project versions 0.1.3 and 0.1.4.
Keep the installers in separate directories and set
`XPPLAB_UPDATE_TEST_OLD` and `XPPLAB_UPDATE_TEST_NEW` to their full paths.
In a test account without an existing installation, run
`go test -run TestPackagedUpgrade -v`. The test signs the newer installer
with its ephemeral fixture keys, stages it, runs it after the earlier app
has closed, starts the new app on a preserved model and uninstalls it.
The fixture does not add a development trust root to either installer.

## Installing an authenticated update

Start with the per-user Windows installer. Check in a worker, respect
the user's settings and wait until the app can exit safely. The update
dialog should show both versions and the changes, offer postponement and
report download progress or specific errors. Keep the download in a private
temporary directory, verify it fully and stage it before replacing files.
An installer failure must leave a runnable previous version or a recovery
path with its verified package. Test locked binaries and insufficient disk
space before enabling unattended installation.

Use the native bundle updater on macOS if the signing and bundle tests pass.
Keep the portable ZIP, tarball and AppImage on the manual path until there
is a safe way to identify an installation the app owns and to restore it
after a failed replacement. User models, settings and workspaces belong
outside the application payload. A running simulation or unsaved editor
work must defer installation.

Validate with local fixtures for valid and invalid signatures, downgrade
attempts, prereleases, malformed metadata, unexpected redirect targets,
stale metadata, network and disk failures, and corrupted or partial
downloads. Verify that disabling checks makes startup network-free.
Test a failed installation and recovery on real packaged builds.

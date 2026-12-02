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
accepts the installed version and the version and fingerprint from the
discovery result to stage. The fingerprint binds the approved installer
and release notes, including when the published version number stays the
same. The trust root, TLS configuration and origin are set at build time.
The desktop and release workflow still use manual updating.

The helper downloads and verifies the installer under a temporary
`.part` name. It checks the saved file against the signed length and
SHA-256, flushes it and closes it before publishing the final name in the same
directory. A failed or cancelled stage returns no installer path and
cleans up its temporary files. The installed application stays usable
throughout staging.

Each check reconstructs the trusted root from the embedded root and any
cached, sequentially numbered rotations. Go TUF verifies both the old
and new root signatures before the helper passes a cached rotation to
the library as current. An unversioned cache file never supplies trust.
Local and fetched metadata have an independent 2 MiB limit, including
when a signed reference advertises a larger length.

The maintainer needs to establish custody for the TUF root, targets,
snapshot and timestamp roles. Use separate keys and keep enough root keys
offline to meet the chosen threshold after losing a device. Restrict access
to the online timestamp and snapshot keys to a protected release
environment. The maintainer can operate TUF with the existing GitHub
repository and owned signing keys. Commit only the reviewed public root to
`updater/trust/production-root.json`. Private keys and development roots
belong outside the production build and release workflow.

Before configuring production, name the root and targets key custodians
and agree on their recovery procedure. A two-of-three offline root can
tolerate the loss of one device. Give the protected release environment
only the online snapshot and timestamp permissions. If using GitHub Pages
for the configured origin, include the current verified repository in
every Pages deployment so a documentation rebuild preserves the feed.
Upload content-addressed targets and versioned metadata before replacing
`timestamp.json`. Verify the published repository with the embedded root
and establish how to renew the timestamp while the release is unchanged.

- **Windows.** SignPath Foundation offers free Authenticode signing for
  accepted open-source projects. Its terms require verifiable builds,
  multi-factor authentication, a public signing policy and manual release
  approval. XPP Lab includes a modified upstream engine, so confirm how the
  Foundation applies its upstream rules before relying on this option.
  [SignPath Foundation eligibility](https://signpath.org/terms)

  A project-owned Authenticode identity is available from a trusted
  certificate provider or through Azure Artifact Signing. Sign and timestamp
  the application and installer in the release workflow before computing
  TUF target hashes. Microsoft's published Basic price is USD 9.99 per
  month. Microsoft lists public-trust eligibility for organizations in
  the EU and for individuals in the US and Canada. For example, SSL.com
  lists an individual certificate at USD 129 per year, with a separate
  hardware token or cloud-signing subscription. A token keeps the private
  key on the device for an attended signing step. Cloud signing holds the
  key in the provider's hardware security module and can integrate with
  CI. For Azure, set up the Artifact Signing account, verified publisher
  and public-trust profile, then grant the release's federated identity
  access to that profile. For a certificate provider, set up its verified
  publisher and either a token signing procedure or its scoped CI identity.
  Prices are published US examples. Verify local terms before purchasing.
  [Microsoft eligibility](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) ·
  [Microsoft pricing](https://azure.microsoft.com/en-us/products/artifact-signing/) ·
  [Microsoft signing setup](https://learn.microsoft.com/en-us/azure/trusted-signing/how-to-signing-integrations) ·
  [SSL.com certificate and storage prices](https://www.ssl.com/products/software-integrity/signing-service/)
- **macOS.** The Apple Developer Program account holder can create a
  Developer ID Application certificate and arrange CI credentials for
  Apple's notary service. Configure release signing with the protected
  certificate and private key, Apple Team ID and a notary credential
  such as an App Store Connect API key. Sign the bundle with hardened
  runtime, notarize the distribution and staple the ticket. Apple lists
  the annual program fee as USD 99 or the applicable local price.
  [Apple Developer ID](https://developer.apple.com/developer-id/) ·
  [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution) ·
  [Enrollment and fees](https://developer.apple.com/help/account/membership/program-enrollment/)

  Apple offers a fee waiver for eligible legal entities such as nonprofit
  organizations, accredited educational institutions and government
  entities. Individual enrollment uses the standard fee.
  [Apple's fee-waiver requirements](https://developer.apple.com/help/account/membership/fee-waivers)

## Maintainer setup

Keep platform signing and TUF metadata credentials in separate accounts
and storage. The platform signer identifies the Windows publisher. TUF
authorizes the installer and release notes that the app can fetch.

1. Decide who will approve Windows signing requests and whether to apply
   for SignPath Foundation signing. XPP Lab already has a public source
   repository and released Windows packages. The application should list
   the dependencies and explain how XPP Lab embeds and modifies XPPAUT.
   Ask SignPath to confirm which first-party binaries and installer it
   would sign and which upstream binaries may remain unsigned within the
   signed installer. Approval depends on that eligibility review.
   [SignPath Foundation terms](https://signpath.org/terms)
2. After acceptance, enable MFA for both GitHub and SignPath accounts,
   name authors, reviewers and approvers, then publish the required
   signing and privacy policy on the website and download page. Configure
   the GitHub-hosted build as a trusted origin and confirm the product
   name and version metadata restrictions. Add the SignPath organization
   ID, project slug, signing policy slug and artifact configuration slug
   to the release environment. Put the CI submitter's scoped token in the
   protected `SIGNPATH_API_TOKEN` secret. A named approver approves each
   signing request in SignPath.
   [GitHub integration](https://docs.signpath.io/trusted-build-systems/github) ·
   [SignPath accounts and roles](https://docs.signpath.io/users/)
3. Name the TUF custodians and agree on the signing thresholds, loss and
   rotation procedures, and expiry calendar. At a supervised key setup,
   create the root and targets keys on their agreed offline devices and
   keep encrypted recovery copies under separate custody. The public
   root records the role keys and thresholds. The release environment can
   hold the online timestamp credential and, if needed, a separate scoped
   snapshot credential. Commit the reviewed public root only after a
   different maintainer has checked its fingerprints and the rotation
   rehearsal has succeeded. [TUF role definitions](https://theupdateframework.io/docs/metadata/)
4. Dry-run a complete release with the actual Windows artifacts. Verify
   the signed installer and timestamp with `signtool verify /pa /v` on
   Windows, then run package acceptance and hash those signed bytes. Use
   the exact same installer for the GitHub download and TUF target. Test a
   clean install, an interrupted upgrade and an authenticated reinstall.
   Check that the stable feed survives a Pages redeploy before authorizing
   the first production update. The fixed feed origin is
   `https://cesarperdomodiaz.github.io/xpplab/updates/stable`.

## Development tests

Build the desktop and its optional Go helper on Windows with
`-DXPPS_BUILD_WINDOWS_UPDATER=ON`. An NSIS installation with that helper
offers **Check stable channel** in **Help → Check for updates**. The
helper runs asynchronously. The dialog can cancel a check and displays
release notes as plain text after TUF verification. **Download verified
installer** revalidates the same version, installer and notes before
downloading. The dialog reports byte progress and displays the staged
installer path after verification and an atomic rename. The user can
cancel during the download. **Install and restart XPP Lab** is available
after staging. Save or revert any editor changes first. This action closes
the app, applies the selected release and reopens the installed desktop.
The startup message confirms the running version.
With the embedded production root set to `null`, the helper returns
immediately without a network request. Portable copies show manual links.

**Check for updates on startup** is off by default. When enabled, a
normal installed session checks once in the background at launch. The
menu bar shows **Update available** only after the helper authenticates
a newer version. This opens the same release notes and download controls.
Disabling the preference cancels an active startup check. Scripted
recordings skip startup checks.

Run `go test -v ./...` in `updater/`. Tests generate separate Ed25519
keys in memory for each TUF role and serve the signed fixtures over
local TLS. They cover the stable channel, metadata rollback and expiry,
malformed metadata, signature and TLS rejection, redirects, corrupted
and partial downloads, and a staging path that cannot be used.

The Windows test can also upgrade a real installation. Use two actual
NSIS artifacts from verified release dry runs, or build them in isolated
trees with distinct CMake versions. Keep the two installers in separate
directories and set `XPPLAB_UPDATE_TEST_OLD` and `XPPLAB_UPDATE_TEST_NEW`
to their full paths. Set `XPPLAB_UPDATE_TEST_VERSIONS` to the comma-separated
version pair when it differs from `0.1.3,0.1.4`.
In a test account without an existing installation, run
`go test -run TestPackagedUpgrade -v`. The test signs the newer installer
with its ephemeral fixture keys, stages it, runs it after the earlier app
has closed, starts the new app on a preserved model and uninstalls it.
The hosted standard-user fixture builds a small driver for the desktop
launcher. It checks refusal after an installer or notes change, holds the
old process open during handoff, and checks the restarted app's version
over its private session channel. Neither installer contains a development
trust root.

## Installing an authenticated update

The desktop checks its registered per-user version and install directory.
It locks the staged file against writes and deletion, hashes that open
file and the release notes again, and checks the pair against the
fingerprint returned by the authenticated helper. Setup inherits the file
lock and a handle to the closing app. It waits for that process to exit
before replacing any package files.

The pending version is recorded under the current user's XPP Lab registry
key. Setup checks the target version before installation and its registered
version and location after installation. The restarted application clears
the pending value only when its own version and installation match. If the
earlier version reopens, the update panel reports the incomplete update
and lets the user check the stable channel again. An interrupted replacement
can also be recovered by rerunning the same verified installer.

The installer stages the extracted payload and its uninstaller in the
installation directory before replacing active files. It keeps the prior
files until the replacement completes. A failed replacement restores those
files. If the installer stops during replacement, rerun the installer for
that exact version to resume rollback. The pending state is in the
`.xpplab-install` folder inside the installation directory. User files
outside the package manifest are left in place.

The optional `XPPS_INSTALLER_TEST_FAULTS=ON` build accepts the fault flags
used by `tests/installer_check.py --fault-injection`. Ordinary packages
omit those flags. The test covers a staging failure, a failed replacement,
a Windows file lock taken after preflight and sudden process termination
after the first replacements.

### Windows uninstall cleanup

The uninstaller checks the package manifest for files Windows will allow
it to delete. It retries transient sharing errors and verifies each file
removal. If a file stays locked, the uninstall executable and Installed
apps entry remain available so the user can close the process and retry.
An interrupted upgrade must be recovered before uninstalling. The log at
`%LOCALAPPDATA%\XPPLab\uninstall.log` records the uninstall worker PID,
failed file, attempt number and Windows error code.

Holding a real non-delete-sharing handle on
`python/xpplab/__init__.py` reproduced a false success in the previous
development installer. It left that file behind and removed its own
uninstaller and registry entry. This confirms a failure mode. The
transient event observed in Cycle IV lacked the file and process evidence
needed to identify its cause. The ordinary development installer now
passes the command-line acceptance case with the same persistent lock
and with the lock released after a recorded retry. User models are
preserved and all installed package files are checked on success.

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

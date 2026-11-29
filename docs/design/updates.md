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

On Windows, evaluate [WinSparkle](https://winsparkle.org/guides/getting-started/)
for its C interface and EdDSA verification. On macOS,
[Sparkle](https://sparkle-project.org/documentation/publishing/) can verify
an EdDSA-signed application archive and a signed appcast. Use the same
release notes source for each feed. Check the selected WinSparkle version's
feed verification and key rotation before choosing the feed format.

[The Update Framework](https://theupdateframework.io/spec/) provides
versioned, expiring metadata, rotation and rollback protection across
platforms. Compare the maintenance cost of an existing TUF client and an
offline root key against the platform-specific frameworks before selecting
a shared metadata format. A common feed must bind a version, channel,
platform, architecture, length, hash and release notes to a signature.
GitHub can host the files. Use distinct stable and preview feeds and a
fixed HTTPS origin with normal certificate verification.

The maintainer needs to establish custody and a recovery procedure for the
update signing key. Keep its private half in a protected signing environment
with access restricted to reviewed release jobs. Put only the public key
or trusted root metadata in the installer and app.

- **Windows.** Obtain an Authenticode signing identity from a trusted
  certificate provider or through an eligible Azure Artifact Signing public
  trust profile. Microsoft publishes the eligibility and CI setup. Sign
  and timestamp the application and installer in the release workflow.
  [Microsoft signing setup](https://learn.microsoft.com/en-us/azure/trusted-signing/how-to-signing-integrations)
- **macOS.** The Apple Developer Program account holder can create a
  Developer ID Application certificate and arrange CI credentials for
  Apple's notary service. Sign the bundle with hardened runtime, notarize
  the distribution and staple the ticket.
  [Apple Developer ID](https://developer.apple.com/developer-id/) ·
  [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution)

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

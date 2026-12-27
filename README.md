# PANDA MIRROR

PANDA MIRROR is a desktop front end for Android screen mirroring over USB and
Android Wireless debugging. It bundles the official scrcpy and ADB executables
in release builds, so normal Android use does not require users to install
Python, Java, Node.js, scrcpy, or ADB separately. After installation, local USB
and Wi-Fi connections do not need an internet connection.

## Current support and limits

- Android: scrcpy mirroring starts after the user authorizes ADB on the phone.
  USB, wireless pairing, and reconnecting a saved wireless endpoint are
  implemented in the app.
- iPhone/iPad: not supported by this build. There is no AirPlay receiver,
  universal iPhone USB mirroring, or iOS control support.
- Windows: the release workflow creates a per-user Inno Setup installer with
  Start Menu and optional desktop shortcuts and an uninstaller. The installer
  is not Authenticode-signed in this configuration. Release assets require
  manual workflow dispatch; the current local installer is not committed or
  released until the bundled components' per-release license inventory is
  complete.
- macOS: the workflow creates a DMG for the architecture of its runner.
  Signing/notarization require Apple Developer credentials and are not
  configured here. Intel and Apple Silicon each require a matching build.
- Linux: the workflow creates a self-contained application directory archive,
  not an AppImage. The scrcpy binary may depend on host graphics/system
  libraries; therefore a universally portable, dependency-free Linux package
  is not yet demonstrated.
- Drivers: the application never installs drivers. Some Windows USB devices
  may require the manufacturer's signed driver.
- Updates: the app checks the configured public GitHub repository, downloads
  only after confirmation, and verifies the release asset's GitHub-published
  SHA-256 digest. It opens the verified package for the user to install.
  Automatic rollback after a failed installer/package update is not
  implemented.

These are real packaging goals, not claims that untested platform/hardware
combinations already work. The workflow build artifacts must be run on their
target platforms and checked on physical devices before calling them accepted.

## Build from source

Build dependencies are for maintainers only. Build on a supported platform
with Python 3.11+, then run:

```text
python tools/fetch_runtime.py --version v5.2
python -m pip install pyinstaller
python -m PyInstaller --clean --noconfirm panda_mirror.spec
python -m unittest discover -s tests -v
```

The runtime fetcher selects only the matching official scrcpy release asset,
requires its GitHub-published SHA-256 digest, verifies the downloaded archive,
and rejects unsafe/special archive entries. Unsupported OS/architecture pairs
fail closed. The build is architecture-specific.

Release builds embed the public repository and current version into
`release_config.json` via `tools/write_release_config.py`. A source build
without that file remains usable offline, but has no in-app update source.

On Windows, compile the installer with Inno Setup 6:

```text
ISCC.exe panda-mirror.iss
```

On macOS, the built application can be put in a DMG with `hdiutil`. Signing and
notarization are not performed without configured Apple credentials. The Linux
workflow packages the application directory as a `.tar.gz`; it is not an
AppImage and may rely on host shared libraries.

## Publishing and releases

Maintainers can run `.\publish-github.ps1 -PreflightOnly` to inspect the
authenticated account, source file list, secret scan, tests, and Windows
installer checksum without changing Git or GitHub. Run
`.\publish-github.ps1` to repeat those checks and review the exact public
repository and files; it requires an explicit confirmation before committing,
creating the public repository, or pushing. If GitHub CLI is not authenticated,
the script offers its official browser-based authorization flow. It never
force-pushes. Publishing requires Git and GitHub CLI on the maintainer's
computer; these are not end-user application dependencies.

The Actions workflow tests pushes, pull requests, and manual runs. Platform
builds run only when the workflow is manually dispatched for a version tag; a
tag push alone does not build or publish binaries. To authorize a release,
manually dispatch the workflow for the desired version tag and set
`publish_release` to `true`. The release job runs only after the test and
platform build jobs succeed. Its checksums cover the artifacts actually
produced; platform signing, notarization, AppImage packaging, and
physical-device validation remain unconfigured or unverified as noted above.

## Diagnostics and authorization

Connect the phone, enable Android USB debugging or Wireless debugging, and
accept its Android authorization prompt. For Wi-Fi pairing, use the IP,
pairing port, pairing code, and connection port displayed by Android. Saved
wireless endpoints are stored under the current user's application-data
directory; pairing codes are not saved.

The first-run diagnostics report OS, architecture, RAM, available local
addresses, and the presence of bundled tools. GPU video-decoder support is not
probed by this version; scrcpy selects supported platform capabilities.

See `THIRD_PARTY_NOTICES.md` and `SECURITY.md` for current dependency and
security notes.

# Contributing

Thanks for contributing to PANDA MIRROR. The current app supports Android
mirroring only; iPhone/iPad support is not implemented. Please keep product
claims aligned with what has been built and tested.

## Development

- Use Python 3.11 or newer for development and tests. The packaged application
  bundles its Python runtime; end users do not install Python.
- Run `python -m unittest discover -s tests -v` and
  `python tools/check_secrets.py` before proposing changes.
- For a platform build, stage the official scrcpy bundle with
  `python tools/fetch_runtime.py --version v5.2`, then follow the build
  instructions in `README.md`.
- Do not commit generated build directories, virtual environments, credentials,
  signing keys, device pairing codes, or private ADB keys.

## Dependencies and licensing

Use official upstream sources. Before adding or changing a bundled component,
verify its source and checksum, review every applicable license and notice,
update `THIRD_PARTY_NOTICES.md`, and preserve required notices/source offers.
Do not describe the dependency inventory as complete until that review is
finished for the exact release artifacts.

## Changes and releases

Update `pyproject.toml` and `CHANGELOG.md` when preparing a versioned release.
The release workflow runs tests on pushes, pull requests, and manual runs.
Platform builds run only after manual dispatch for a version tag. A tag push
alone does not build or publish binaries; set `publish_release` to `true` on
the manual tag run only after reviewing the build results and dependency
licenses.
`publish-github.ps1` performs local publication checks and asks for explicit
approval before creating a public repository or pushing changes. It never
force-pushes.

Builds and device behavior must be verified on their target platforms. Do not
mark a platform as supported based only on a successful build on another OS.

# Third-party components

PANDA MIRROR stages official platform-specific scrcpy release archives from
[Genymobile/scrcpy](https://github.com/Genymobile/scrcpy), currently tag
`v5.2`. The build script accepts an archive only when the GitHub Releases API
provides a SHA-256 asset digest and the downloaded bytes match it. The selected
archive contains scrcpy, ADB, and platform-specific runtime files. Build
provenance is written to `source.json` next to the staged runtime.

scrcpy is distributed under Apache-2.0; see the upstream
[license](https://github.com/Genymobile/scrcpy/blob/v5.2/LICENSE). The upstream
archive's license/notice files, when present, are copied into the runtime
bundle. Android Debug Bridge and bundled libraries retain their upstream
licenses and notices. This inventory is not a substitute for a complete
per-release software bill of materials: the packaged archive's full component
licenses still need review before a public binary release. The locally built
Windows installer is therefore excluded from the initial source publication,
and a GitHub Release requires a separate manual workflow dispatch after review.

The PANDA MIRROR desktop frontend is MIT licensed; see `LICENSE`.

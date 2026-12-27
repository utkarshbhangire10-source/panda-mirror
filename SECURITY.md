# Security

- Runtime bundles are downloaded only from the official
  [Genymobile/scrcpy GitHub Releases](https://github.com/Genymobile/scrcpy/releases)
  endpoint and must match the SHA-256 digest published for the exact release
  asset. A missing digest or mismatch stops staging.
- Build releases should be published from protected tags. The release workflow
  publishes SHA-256 checksums for generated packages.
- ADB authorization and Wi-Fi pairing are confirmed by the Android user on
  their device. PANDA MIRROR does not bypass Android security.
- Saved Wi-Fi endpoints are user-local settings. ADB authorization keys remain
  managed by the official ADB binary in the current OS user profile.
- PANDA MIRROR does not install drivers. If USB hardware needs an OEM driver,
  users should use only the signed driver distributed by the device
  manufacturer or Windows Update.
- Do not run downloaded packages if their checksum does not match the release
  checksum file.

Report security issues privately to the repository maintainers once this source
is published; no security contact is configured in this standalone folder.

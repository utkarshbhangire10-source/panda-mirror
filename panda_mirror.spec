# PyInstaller spec for a self-contained per-platform app bundle.
from pathlib import Path

root = Path(SPECPATH)
runtime = root / "panda_mirror" / "vendor" / "runtime"
if not runtime.is_dir():
    raise SystemExit("Missing verified runtime. Run tools/fetch_runtime.py before packaging.")

runtime_files = [path for path in runtime.rglob("*") if path.is_file()]
binary_files = [
    path
    for path in runtime_files
    if path.name in {"scrcpy", "scrcpy.exe", "adb", "adb.exe"}
    or path.suffix.lower() in {".dll", ".dylib", ".exe"}
    or ".so" in path.name
]
binary_paths = {path.resolve() for path in binary_files}
runtime_binaries = [
    (str(path), str(Path("vendor/runtime") / path.relative_to(runtime).parent))
    for path in binary_files
]
runtime_data = [
    (str(path), str(Path("vendor/runtime") / path.relative_to(runtime).parent))
    for path in runtime_files
    if path.resolve() not in binary_paths
]
runtime_data.extend(
    (str(root / name), ".")
    for name in ("LICENSE", "README.md", "SECURITY.md", "THIRD_PARTY_NOTICES.md")
)
release_config = root / "release_config.json"
if release_config.is_file():
    runtime_data.append((str(release_config), "."))

a = Analysis(
    [str(root / "panda_mirror.py")],
    pathex=[str(root)],
    binaries=runtime_binaries,
    datas=runtime_data,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PandaMirror",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PandaMirror",
)
if __import__("sys").platform == "darwin":
    app = BUNDLE(
        coll,
        name="PANDA MIRROR.app",
        bundle_identifier="org.pandamirror.app",
        info_plist={"CFBundleDisplayName": "PANDA MIRROR", "CFBundleName": "PANDA MIRROR"},
    )

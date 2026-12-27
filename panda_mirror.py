from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from urllib.request import Request, urlopen

from panda_mirror_core import (
    is_valid_saved_endpoint,
    is_verified_release_asset,
    parse_devices,
    release_asset_for,
    valid_endpoint,
    version_key,
)

APP_NAME = "PANDA MIRROR"
WINDOW_TITLE = "PANDA MIRROR"


def resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


def data_root() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        return base / "PandaMirror"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/PandaMirror"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "panda-mirror"


def available_memory_gb() -> str:
    try:
        if sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memory_load", ctypes.c_ulong),
                    ("total_phys", ctypes.c_ulonglong),
                    ("avail_phys", ctypes.c_ulonglong),
                    ("total_page", ctypes.c_ulonglong),
                    ("avail_page", ctypes.c_ulonglong),
                    ("total_virtual", ctypes.c_ulonglong),
                    ("avail_virtual", ctypes.c_ulonglong),
                    ("avail_extended", ctypes.c_ulonglong),
                ]

            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return f"{status.total_phys / (1024 ** 3):.1f} GB"
        elif hasattr(os, "sysconf"):
            total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
            return f"{total / (1024 ** 3):.1f} GB"
    except (OSError, ValueError, AttributeError):
        pass
    return "Unavailable"


def local_addresses() -> list[str]:
    try:
        return sorted(
            {
                item[4][0]
                for item in socket.getaddrinfo(socket.gethostname(), None)
                if item[0] in (socket.AF_INET, socket.AF_INET6)
                and not item[4][0].startswith("127.")
                and item[4][0] != "::1"
            }
        )
    except OSError:
        return []


def bundled_tool(name: str) -> Path | None:
    suffix = ".exe" if sys.platform == "win32" else ""
    runtime = resource_root() / "vendor" / "runtime"
    return next((path for path in runtime.rglob(f"{name}{suffix}") if path.is_file()), None) if runtime.is_dir() else None


def run_tool(tool: Path, args: list[str], timeout: int = 8) -> subprocess.CompletedProcess[str]:
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run(
        [str(tool), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
        creationflags=creation_flags,
    )


class PandaMirrorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(WINDOW_TITLE)
        self.root.minsize(720, 600)
        self.root.geometry("820x700")
        self.data_dir = data_root()
        self.config_path = self.data_dir / "settings.json"
        self.settings_issue: str | None = None
        self.settings = self._load_settings()
        self.devices: list[tuple[str, str]] = []
        self.pending_mirror_serial: str | None = None
        self.adb = bundled_tool("adb")
        self.scrcpy = bundled_tool("scrcpy")
        self._build_ui()
        self._show_first_run()
        self._refresh_devices()
        self._reconnect_trusted_devices()
        self.root.after(3000, self._poll_devices)

    def _load_settings(self) -> dict:
        try:
            raw = self.config_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"trusted_devices": [], "setup_seen": False}
        except OSError as exc:
            self.settings_issue = f"Settings could not be read: {exc}"
            return {"trusted_devices": [], "setup_seen": False}
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                saved_devices = value.get("trusted_devices", [])
                if not isinstance(saved_devices, list):
                    self.settings_issue = "Saved device settings were invalid and were ignored."
                    saved_devices = []
                valid_devices = [
                    item
                    for item in saved_devices
                    if isinstance(item, str) and is_valid_saved_endpoint(item)
                ]
                if len(valid_devices) != len(saved_devices):
                    self.settings_issue = "Some invalid saved device entries were ignored."
                value["trusted_devices"] = valid_devices
                return value
        except json.JSONDecodeError as exc:
            self.settings_issue = f"Settings could not be parsed and were ignored: {exc}"
        self.settings_issue = self.settings_issue or "Settings had an unexpected format and were ignored."
        return {"trusted_devices": [], "setup_seen": False}

    def _save_settings(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.config_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        temporary.replace(self.config_path)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)

        header = ttk.Frame(self.root, padding=(18, 14))
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text=APP_NAME, font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(
            header,
            text="Mirror Android devices over USB or Android wireless debugging.",
        ).pack(anchor="w", pady=(3, 0))

        self.status_var = tk.StringVar(value="Checking bundled components…")
        ttk.Label(self.root, textvariable=self.status_var, padding=(18, 0, 18, 10)).grid(
            row=1, column=0, sticky="w"
        )

        body = ttk.Frame(self.root, padding=(18, 0, 18, 12))
        body.grid(row=2, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)

        device_frame = ttk.LabelFrame(body, text="Android devices", padding=10)
        device_frame.grid(row=0, column=0, sticky="ew")
        device_frame.columnconfigure(0, weight=1)
        self.device_list = tk.Listbox(device_frame, height=7, exportselection=False)
        self.device_list.grid(row=0, column=0, rowspan=2, sticky="ew", padx=(0, 10))
        ttk.Button(device_frame, text="Refresh", command=self._refresh_devices).grid(
            row=0, column=1, sticky="ew", pady=(0, 6)
        )
        ttk.Button(device_frame, text="Start mirroring", command=self._start_mirroring).grid(
            row=1, column=1, sticky="ew"
        )
        ttk.Button(device_frame, text="Pair over Wi-Fi…", command=self._pair_dialog).grid(
            row=2, column=0, sticky="w", pady=(9, 0)
        )
        ttk.Button(device_frame, text="Reconnect saved devices", command=self._reconnect_trusted_devices).grid(
            row=2, column=1, sticky="ew", pady=(9, 0)
        )

        details = ttk.LabelFrame(body, text="Setup and diagnostics", padding=10)
        details.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        details.columnconfigure(0, weight=1)
        details.rowconfigure(1, weight=1)
        self.diagnostics = tk.Text(details, height=11, wrap="word", state="disabled")
        self.diagnostics.grid(row=0, column=0, sticky="nsew")
        tips = (
            "USB: unlock your Android phone, enable Developer options and USB debugging, "
            "then approve the RSA prompt on the phone. Wi-Fi: enable Wireless debugging "
            "on the phone and use its pairing code and displayed ports. PANDA MIRROR "
            "never approves or bypasses device authorization."
        )
        ttk.Label(details, text=tips, wraplength=730, justify="left").grid(
            row=1, column=0, sticky="ew", pady=(10, 0)
        )

        footer = ttk.Frame(self.root, padding=(18, 0, 18, 14))
        footer.grid(row=3, column=0, sticky="ew")
        ttk.Label(
            footer,
            text=(
                "iPhone/iPad mirroring is not supported in this build. "
                "No AirPlay receiver or unrestricted iOS control is claimed."
            ),
            wraplength=760,
            justify="left",
        ).pack(anchor="w")
        ttk.Button(footer, text="Check for updates", command=self._check_for_updates).pack(
            anchor="e", side="right"
        )

    def _append_diagnostic(self, text: str) -> None:
        self.diagnostics.configure(state="normal")
        self.diagnostics.insert("end", text + "\n")
        self.diagnostics.see("end")
        self.diagnostics.configure(state="disabled")

    def _show_first_run(self) -> None:
        os_name = platform.platform()
        arch = platform.machine() or "unknown"
        gpu_note = "GPU/video decoder: not directly probed; scrcpy uses platform capabilities."
        addresses = ", ".join(local_addresses()) or "No local interface address found"
        lines = [
            f"System: {os_name}",
            f"Architecture: {arch}",
            f"Processor: {platform.processor() or 'Not reported'}",
            f"Installed RAM: {available_memory_gb()}",
            gpu_note,
            f"Local network addresses: {addresses}",
            "Permissions: no administrator access requested by PANDA MIRROR.",
            f"Settings and ADB authorization keys remain in your user profile ({self.data_dir}).",
        ]
        if self.settings_issue:
            lines.append(self.settings_issue)
        if self.adb and self.scrcpy:
            try:
                adb_check = run_tool(self.adb, ["version"])
                scrcpy_check = run_tool(self.scrcpy, ["--version"])
            except (OSError, subprocess.TimeoutExpired) as exc:
                lines.append(f"Bundled tools could not be started: {exc}")
                self.status_var.set("Setup incomplete — bundled tools could not be started.")
            else:
                if adb_check.returncode == 0 and scrcpy_check.returncode == 0:
                    adb_version = adb_check.stdout.strip().splitlines()
                    scrcpy_version = scrcpy_check.stdout.strip().splitlines()
                    lines.append(
                        "Verified bundled ADB and scrcpy: "
                        + (adb_version[0] if adb_version else "ADB started")
                        + "; "
                        + (scrcpy_version[0] if scrcpy_version else "scrcpy started")
                    )
                    self.status_var.set("Ready — connect an Android device.")
                else:
                    lines.append(
                        "Bundled tool verification failed: "
                        + (adb_check.stderr.strip() or scrcpy_check.stderr.strip() or "non-zero exit status")
                    )
                    self.status_var.set("Setup incomplete — bundled tool verification failed.")
        else:
            missing = "ADB" if not self.adb else "scrcpy"
            lines.append(
                f"Bundled {missing}: missing. This development/source checkout needs its "
                "verified runtime package staged before mirroring can start."
            )
            self.status_var.set(f"Setup incomplete — bundled {missing} is missing.")
        for line in lines:
            self._append_diagnostic(line)
        if not self.settings.get("setup_seen"):
            self._append_diagnostic(
                "First launch setup check complete. Android USB authorization must be "
                "confirmed on the phone."
            )
            self.settings["setup_seen"] = True
            self._save_settings()

    def _refresh_devices(self) -> None:
        if not self.adb:
            self._append_diagnostic("Cannot scan devices: bundled ADB is unavailable.")
            return
        try:
            result = run_tool(self.adb, ["devices", "-l"])
        except (OSError, subprocess.TimeoutExpired) as exc:
            self._append_diagnostic(f"ADB device scan failed: {exc}")
            return
        if result.returncode:
            self._append_diagnostic(f"ADB device scan failed: {result.stderr.strip()}")
            return
        self.devices = parse_devices(result.stdout)
        self.device_list.delete(0, "end")
        if not self.devices:
            self.device_list.insert("end", "No Android devices detected")
        for serial, state in self.devices:
            note = " — approve the debugging prompt on the phone" if state == "unauthorized" else ""
            self.device_list.insert("end", f"{serial}  [{state}]{note}")
            if serial == self.pending_mirror_serial and state == "device":
                self.pending_mirror_serial = None
                self.root.after(0, self._start_mirroring_serial, serial)
        if self.adb and self.scrcpy:
            self.status_var.set(f"{len(self.devices)} device(s) detected.")

    def _poll_devices(self) -> None:
        if self.root.winfo_exists():
            self._refresh_devices()
            self.root.after(3000, self._poll_devices)

    def _selected_device(self) -> tuple[str, str] | None:
        selection = self.device_list.curselection()
        if not selection or selection[0] >= len(self.devices):
            return None
        return self.devices[selection[0]]

    def _start_mirroring(self) -> None:
        selected = self._selected_device()
        if not selected:
            messagebox.showinfo("Select a device", "Connect and authorize an Android device first.")
            return
        serial, state = selected
        if state != "device":
            if state == "unauthorized":
                self.pending_mirror_serial = serial
            messagebox.showwarning(
                "Device not authorized",
                "Unlock the device and approve the Android debugging authorization prompt. "
                "Mirroring will start after Android reports the device as authorized.",
            )
            return
        self._start_mirroring_serial(serial)

    def _start_mirroring_serial(self, serial: str) -> None:
        if not self.scrcpy:
            messagebox.showerror("Component unavailable", "The bundled scrcpy executable is missing.")
            return
        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            subprocess.Popen(
                [str(self.scrcpy), "--serial", serial],
                cwd=str(self.scrcpy.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            self._append_diagnostic(f"Started scrcpy for {serial}.")
            self.pending_mirror_serial = None
        except OSError as exc:
            messagebox.showerror("Unable to start mirroring", str(exc))

    def _pair_dialog(self) -> None:
        if not self.adb:
            messagebox.showerror("Component unavailable", "Bundled ADB is missing.")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Pair Android over Wi-Fi")
        dialog.transient(self.root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=16)
        frame.grid(sticky="nsew")
        ttk.Label(
            frame,
            text="On the Android device, open Developer options → Wireless debugging → Pair device with pairing code. Use the pairing port and code shown there.",
            wraplength=420,
            justify="left",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        ttk.Label(frame, text="Device IP/host").grid(row=1, column=0, sticky="w")
        host_entry = ttk.Entry(frame, width=30)
        host_entry.grid(row=1, column=1, sticky="ew", pady=3)
        ttk.Label(frame, text="Pairing port").grid(row=2, column=0, sticky="w")
        pair_port = ttk.Entry(frame, width=10)
        pair_port.grid(row=2, column=1, sticky="w", pady=3)
        ttk.Label(frame, text="Pairing code").grid(row=3, column=0, sticky="w")
        code_entry = ttk.Entry(frame, width=16, show="•")
        code_entry.grid(row=3, column=1, sticky="w", pady=3)
        ttk.Label(frame, text="Connect port (shown in Wireless debugging)").grid(
            row=4, column=0, sticky="w"
        )
        connect_port = ttk.Entry(frame, width=10)
        connect_port.grid(row=4, column=1, sticky="w", pady=3)

        def pair() -> None:
            try:
                pairing_target = valid_endpoint(host_entry.get(), pair_port.get())
                connection_target = valid_endpoint(host_entry.get(), connect_port.get())
                code = code_entry.get().strip()
                if not code or len(code) > 32 or not re.fullmatch(r"[A-Za-z0-9-]+", code):
                    raise ValueError("Enter the pairing code shown on the Android device.")
            except ValueError as exc:
                messagebox.showerror("Check the pairing details", str(exc), parent=dialog)
                return
            dialog.destroy()
            threading.Thread(
                target=self._pair_device,
                args=(pairing_target, connection_target, code),
                daemon=True,
            ).start()

        ttk.Button(frame, text="Pair and connect", command=pair).grid(
            row=5, column=1, sticky="e", pady=(12, 0)
        )

    def _pair_device(self, pairing_target: str, connection_target: str, code: str) -> None:
        try:
            paired = run_tool(self.adb, ["pair", pairing_target, code], timeout=25)
            self.root.after(0, self._append_diagnostic, paired.stdout.strip() or paired.stderr.strip())
            if paired.returncode:
                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Pairing failed", paired.stderr.strip() or paired.stdout.strip()
                    ),
                )
                return
            connected = run_tool(self.adb, ["connect", connection_target], timeout=15)
            self.root.after(0, self._append_diagnostic, connected.stdout.strip() or connected.stderr.strip())
            if connected.returncode:
                self.root.after(
                    0,
                    lambda: messagebox.showerror(
                        "Connection failed", connected.stderr.strip() or connected.stdout.strip()
                    ),
                )
                return
            self.root.after(0, self._refresh_devices)
            self.root.after(0, self._offer_remember, connection_target)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.root.after(
                0,
                lambda error=str(exc): messagebox.showerror("Wireless setup failed", error),
            )

    def _offer_remember(self, endpoint: str) -> None:
        if messagebox.askyesno(
            "Remember device",
            f"Save {endpoint} for reconnecting next time? This does not bypass Android authorization.",
            parent=self.root,
        ):
            trusted = self.settings.setdefault("trusted_devices", [])
            if endpoint not in trusted:
                trusted.append(endpoint)
                self._save_settings()

    def _reconnect_trusted_devices(self) -> None:
        if not self.adb:
            return
        targets = list(self.settings.get("trusted_devices", []))
        if not targets:
            self._append_diagnostic("No saved wireless devices.")
            return
        threading.Thread(target=self._connect_saved, args=(targets,), daemon=True).start()

    def _check_for_updates(self) -> None:
        config_path = resource_root() / "release_config.json"
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
            repository = config.get("repository")
            current_version = config.get("version")
        except (OSError, json.JSONDecodeError):
            messagebox.showinfo(
                "Updates unavailable",
                "This build has no release repository configured. You can continue using it offline.",
                parent=self.root,
            )
            return
        if (
            not isinstance(repository, str)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
            or not isinstance(current_version, str)
        ):
            messagebox.showinfo(
                "Updates unavailable",
                "This build has no valid release source configured. You can continue using it offline.",
                parent=self.root,
            )
            return
        self.status_var.set("Checking the configured public GitHub releases…")
        threading.Thread(
            target=self._lookup_update,
            args=(repository, current_version),
            daemon=True,
        ).start()

    def _lookup_update(self, repository: str, current_version: str) -> None:
        url = f"https://api.github.com/repos/{repository}/releases/latest"
        try:
            request = Request(
                url,
                headers={"Accept": "application/vnd.github+json", "User-Agent": "PANDA-MIRROR"},
            )
            with urlopen(request, timeout=15) as response:
                release = json.loads(response.read(1_000_000))
            tag = release.get("tag_name")
            release_url = release.get("html_url")
            assets = release.get("assets", [])
            if not isinstance(tag, str) or not isinstance(assets, list):
                raise ValueError("The release response did not contain valid release metadata.")
            if version_key(tag) <= version_key(current_version):
                self.root.after(0, self._update_status, "PANDA MIRROR is up to date.")
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "No update available",
                        "This installation is up to date.",
                        parent=self.root,
                    ),
                )
                return
            asset = release_asset_for(assets, platform.system(), platform.machine())
            if asset is None:
                raise ValueError("No compatible installer/package was attached to the latest release.")
            self.root.after(0, self._offer_update, tag, release_url, asset)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.root.after(0, self._update_status, "Update check could not be completed.")
            self.root.after(
                0,
                lambda error=str(exc): messagebox.showerror(
                    "Update check failed",
                    f"{error}\n\nYou can continue using the installed version offline.",
                    parent=self.root,
                ),
            )

    def _offer_update(self, tag: str, release_url: str, asset: dict) -> None:
        self.status_var.set(f"PANDA MIRROR {tag} is available.")
        name = asset.get("name", "release package")
        if messagebox.askyesno(
            "Update available",
            f"PANDA MIRROR {tag} is available. Download {name} and verify its SHA-256 checksum now?",
            parent=self.root,
        ):
            threading.Thread(
                target=self._download_update,
                args=(tag, release_url, asset),
                daemon=True,
            ).start()

    def _download_update(self, tag: str, release_url: str, asset: dict) -> None:
        name = asset.get("name")
        download_url = asset.get("browser_download_url")
        digest = asset.get("digest")
        size = asset.get("size")
        if not is_verified_release_asset(asset):
            self.root.after(
                0,
                lambda: messagebox.showerror(
                    "Update rejected",
                    "The release package did not include a safe URL, size, and SHA-256 digest.",
                    parent=self.root,
                ),
            )
            return
        destination_dir = Path.home() / "Downloads" / "PANDA MIRROR Updates"
        destination = destination_dir / name
        partial = destination.with_suffix(destination.suffix + ".part")
        try:
            destination_dir.mkdir(parents=True, exist_ok=True)
            request = Request(download_url, headers={"User-Agent": "PANDA-MIRROR"})
            hasher = hashlib.sha256()
            received = 0
            with urlopen(request, timeout=60) as response, partial.open("wb") as target:
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > size:
                        raise ValueError("The downloaded package exceeded its published size.")
                    target.write(chunk)
                    hasher.update(chunk)
            if received != size or hasher.hexdigest().lower() != digest.removeprefix("sha256:").lower():
                raise ValueError("The downloaded package failed its published size or SHA-256 check.")
            partial.replace(destination)
            self.root.after(0, self._update_download_ready, tag, release_url, destination)
        except (OSError, ValueError) as exc:
            partial.unlink(missing_ok=True)
            self.root.after(0, self._update_status, "The update could not be downloaded or verified.")
            self.root.after(
                0,
                lambda error=str(exc): messagebox.showerror(
                    "Update download failed",
                    f"{error}\n\nThe unverified partial download was removed.",
                    parent=self.root,
                ),
            )

    def _update_download_ready(self, tag: str, release_url: str, package: Path) -> None:
        self.status_var.set(f"Verified PANDA MIRROR {tag} package downloaded.")
        if not messagebox.askyesno(
            "Update verified",
            f"The package checksum is verified and the file is saved at:\n{package}\n\n"
            "Open it now? Installation may require closing PANDA MIRROR.",
            parent=self.root,
        ):
            return
        try:
            if sys.platform == "win32":
                subprocess.Popen([str(package)])
                self.root.destroy()
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(package)])
            else:
                subprocess.Popen(["xdg-open", str(package)])
        except OSError as exc:
            messagebox.showerror(
                "Could not open update",
                f"The verified package is saved at {package}.\n{exc}\n{release_url}",
                parent=self.root,
            )

    def _update_status(self, text: str) -> None:
        self.status_var.set(text)

    def _connect_saved(self, targets: list[str]) -> None:
        for endpoint in targets:
            try:
                result = run_tool(self.adb, ["connect", endpoint], timeout=15)
                output = result.stdout.strip() or result.stderr.strip()
                self.root.after(0, self._append_diagnostic, f"{endpoint}: {output}")
            except (OSError, subprocess.TimeoutExpired) as exc:
                self.root.after(0, self._append_diagnostic, f"{endpoint}: reconnect failed: {exc}")
        self.root.after(0, self._refresh_devices)


def main() -> None:
    root = tk.Tk()
    PandaMirrorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

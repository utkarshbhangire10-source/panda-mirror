#!/usr/bin/env python3
"""Scan publishable project files for common credentials without printing values."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORED_DIRS = {".git", "__pycache__", ".venv", "venv", "build", "node_modules"}
TEXT_SUFFIXES = {".py", ".ps1", ".md", ".yml", ".yaml", ".toml", ".iss", ".txt", ".json"}
TEXT_PATTERNS = (
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    (
        "credential assignment",
        re.compile(
            r"""(?im)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|refresh[_-]?token)\b"""
            r"""\s*[:=]\s*(['"])(?!\s*(?:\$\{|YOUR_|CHANGE_ME|<))[^'"]{8,}\1"""
        ),
    ),
    ("bearer token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{24,}")),
    ("URL credentials", re.compile(r"(?i)\bhttps?://[^/\s:@]+:[^@\s/]{8,}@")),
)
BINARY_PATTERNS = (
    ("GitHub token", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(rb"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("bearer token", re.compile(rb"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{24,}")),
)


def project_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        if path.name == ".gitignore" or path.suffix.lower() in TEXT_SUFFIXES or path.suffix.lower() in {".exe", ".dll"}:
            yield path


def main() -> int:
    findings: list[tuple[str, str]] = []
    for path in project_files():
        relative = str(path.relative_to(ROOT))
        try:
            raw = path.read_bytes()
        except OSError as exc:
            print(f"Could not inspect {relative}: {exc}", file=sys.stderr)
            return 2
        if path.suffix.lower() in {".exe", ".dll"}:
            findings.extend((relative, label) for label, pattern in BINARY_PATTERNS if pattern.search(raw))
            continue
        text = raw.decode("utf-8", errors="replace")
        findings.extend((relative, label) for label, pattern in TEXT_PATTERNS if pattern.search(text))
    if findings:
        for path, label in findings:
            print(f"Potential {label} in {path}; value suppressed.", file=sys.stderr)
        return 1
    print("Credential scan passed; no matching secrets found in publishable text or binaries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

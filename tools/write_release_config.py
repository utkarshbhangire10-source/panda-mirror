#!/usr/bin/env python3
"""Write public release metadata for a CI-built application."""

import json
import os
import re
from pathlib import Path


def main() -> None:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    ref_name = os.environ.get("GITHUB_REF_NAME", "")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise SystemExit("GITHUB_REPOSITORY must be set to owner/repository in release builds.")
    version = ref_name if re.fullmatch(r"v\d+(?:\.\d+)*", ref_name) else "v0.1.0"
    Path("release_config.json").write_text(
        json.dumps({"repository": repository, "version": version}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()

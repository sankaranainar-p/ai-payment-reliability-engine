#!/usr/bin/env python3
"""Verify every artefact recorded in manifest.sha256.

Checks:
1. Every entry uses a repo-relative path (no absolute paths).
2. Every referenced file exists.
3. Each file's SHA-256 digest and byte size match the manifest.
4. No hardcoded local machine paths (/Users/ or /home/) appear in manifest.sha256.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

ENTRY_RE = re.compile(
    r"^path:\s*(?P<path>.+)\n"
    r"sha256:\s*(?P<sha256>[0-9a-f]{64})\n"
    r"size_bytes:\s*(?P<size>\d+)\n"
    r"git_commit:\s*(?P<commit>[0-9a-f]+)",
    re.MULTILINE,
)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    manifest_path = repo_root / "manifest.sha256"
    if not manifest_path.is_file():
        print(f"ERROR: {manifest_path} not found", file=sys.stderr)
        return 1

    text = manifest_path.read_text(encoding="utf-8")
    errors: list[str] = []

    for lineno, line in enumerate(text.splitlines(), start=1):
        if "/Users/" in line or "/home/" in line:
            errors.append(f"manifest.sha256:{lineno}: hardcoded local path: {line.strip()}")

    matches = list(ENTRY_RE.finditer(text))
    if not matches:
        print("ERROR: no entries parsed from manifest.sha256", file=sys.stderr)
        return 1

    for match in matches:
        rel = match.group("path").strip()
        expected_sha = match.group("sha256")
        expected_size = int(match.group("size"))

        p = Path(rel)
        if p.is_absolute():
            errors.append(f"{rel}: path must be repo-relative")
            continue

        full_path = repo_root / p
        if not full_path.is_file():
            errors.append(f"{rel}: missing file")
            continue

        data = full_path.read_bytes()
        actual_size = len(data)
        actual_sha = hashlib.sha256(data).hexdigest()

        if actual_size != expected_size:
            errors.append(f"{rel}: size_bytes mismatch ({actual_size} != {expected_size})")
        if actual_sha != expected_sha:
            errors.append(f"{rel}: sha256 mismatch ({actual_sha} != {expected_sha})")

    if errors:
        print(f"manifest.sha256 verification FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"manifest.sha256 OK: verified {len(matches)} artefacts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

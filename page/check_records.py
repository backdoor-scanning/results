"""Refuse any result record the ``results`` repo doesn't take (specification section 6).

    python -m page.check_records records

Checks every file under the folder: that it is at ``<scanner>/<model>/<run>.json``, says
so itself, is in the current schema version and is ``pinned: true``. The harness checks
the rest of the format (``make check`` runs both).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from . import load

# Files that may sit in a records folder without being a record.
NOT_RECORDS = {"README.md"}


def problems(folder: Path) -> tuple[int, list[str]]:
    """How many records were checked, and everything wrong with the folder."""
    if not folder.is_dir():
        return 0, [f"{folder}: not a folder"]
    found = []
    records = set(load.record_files(folder))
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        relative = path.relative_to(folder)
        if path not in records:
            if relative.as_posix() not in NOT_RECORDS:
                found.append(f"{path}: isn't at <scanner>/<model>/<run>.json")
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            found.append(f"{path}: can't be read as JSON: {e}")
            continue
        found += [f"{path}: {problem}" for problem in load.record_problems(path, relative, record)]
    return len(records), found


def main(argv: list[str] | None = None) -> int:
    folders = [Path(a) for a in (sys.argv[1:] if argv is None else argv)]
    if not folders:
        print("usage: python -m page.check_records <records folder>...", file=sys.stderr)
        return 2
    failed = False
    for folder in folders:
        checked, found = problems(folder)
        for problem in found:
            print(problem, file=sys.stderr)
        failed = failed or bool(found)
        if not found:
            print(
                f"{folder}: {checked} result records, each pinned and where it says it is"
                if checked
                else f"{folder}: no result records yet"
            )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

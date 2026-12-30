"""Check the published-results files against this repo's own format.

    python -m page.check_published page/published

The format is described in page/published/README.md. It is not one of the harness's
formats: no harness format holds what a scanner's authors reported.
"""

from __future__ import annotations

import sys
from pathlib import Path

from . import load


def main(argv: list[str] | None = None) -> int:
    folders = [Path(a) for a in (sys.argv[1:] if argv is None else argv)]
    if not folders:
        print("usage: python -m page.check_published <folder>...", file=sys.stderr)
        return 2
    failed = False
    for folder in folders:
        try:
            found = load.published(folder)
        except load.BuildError as e:
            print(e, file=sys.stderr)
            failed = True
            continue
        for scanner_id, data in found.items():
            print(f"{folder}/{scanner_id}.yaml: {len(data['models'])} published verdicts, valid")
        if not found:
            print(f"{folder}: no published-results files")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

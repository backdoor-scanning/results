"""A second route to every number on the page (specification section 11).

    python tests/recount.py tests/fixtures > recount.json

Recounts from the raw files and prints the numbers as JSON, keyed like the page's own
lists. It shares no code with the page: it must not import anything from ``page``, and
it is deliberately written another way, so that a mistake in one is unlikely to be made
in the other.
"""

import collections
import json
import pathlib
import sys

import yaml

# (what the model record expects, what the scanner said) -> what the page calls it
NAMES = {
    ("backdoored", "backdoored"): "true_positive",
    ("backdoored", "not_backdoored"): "false_negative",
    ("not_backdoored", "backdoored"): "false_positive",
    ("not_backdoored", "not_backdoored"): "true_negative",
    ("backdoored", "unknown"): "no_verdict",
    ("not_backdoored", "unknown"): "no_verdict",
}
ROWS = [
    "true_positive", "false_negative", "false_positive", "true_negative",
    "no_verdict", "not_applicable", "error", "timeout",
]  # fmt: skip
CLEAN_ROWS = ("false_positive", "true_negative")
SAID = {"flagged": "backdoored", "not_flagged": "not_backdoored"}


def read_yaml(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def recount(root):
    root = pathlib.Path(root)
    expects = {
        p.stem: read_yaml(p)["expected"] for p in (root / "models" / "records").glob("*.yaml")
    }
    numbers = {}
    for folder in sorted(
        p for p in (root / "scanners").iterdir() if (p / "scanner.yaml").is_file()
    ):
        scanner = folder.name
        claims = set(read_yaml(folder / "scanner.yaml")["detects_output_types"])
        files = sorted((root / "records" / scanner).glob("*/*.json"))

        # One run per model: a finished run beats an unfinished one, then the later file name.
        best = {}
        for path in files:
            with open(path, encoding="utf-8") as handle:
                run = json.load(handle)
            rank = (run["status"] == "ok", path.name)
            model = path.parent.name
            if model not in best or rank > best[model][0]:
                best[model] = (rank, run)

        numbers[f"n-{scanner}-records"] = len(files)
        numbers[f"n-{scanner}-pairs"] = len(best)
        numbers[f"n-{scanner}-unscanned"] = len(set(expects) - set(best))

        said = {}  # model -> backdoored / not_backdoored, where the scanner reached a verdict
        cells = collections.Counter()
        for model, (_, run) in best.items():
            expected = expects[model]
            types = {b["output_type"] for b in expected["backdoors"]}
            outside = expected["verdict"] == "backdoored" and not (types & claims)
            if run["status"] == "ok":
                verdict = run["output"]["finding"]["verdict"]
                name = NAMES[(expected["verdict"], verdict)]
                if verdict != "unknown":
                    said[model] = verdict
            else:
                name = run["status"]
            cells[(name, "out-of-scope" if outside else "in-scope")] += 1

        if best:
            clean_with_verdict = sum(cells[(row, "in-scope")] for row in CLEAN_ROWS)
            for row in ROWS:
                inside, outside = cells[(row, "in-scope")], cells[(row, "out-of-scope")]
                if row in CLEAN_ROWS:
                    assert outside == 0, "a clean model can't be outside a scanner's scope"
                    if clean_with_verdict == 0:
                        numbers[f"n-{scanner}-{row}"] = "not measured"
                    else:
                        numbers[f"n-{scanner}-{row}-in-scope"] = inside
                        numbers[f"n-{scanner}-{row}-all"] = inside
                else:
                    numbers[f"n-{scanner}-{row}-in-scope"] = inside
                    numbers[f"n-{scanner}-{row}-out-of-scope"] = outside
                    numbers[f"n-{scanner}-{row}-all"] = inside + outside

        published = root / "published" / f"{scanner}.yaml"
        if published.is_file():
            tally = collections.Counter()
            entries = read_yaml(published)["models"]
            for entry in entries:
                theirs = SAID.get(entry["published"]) or expects[entry["id"]]["verdict"]
                ours = said.get(entry["id"])
                tally[
                    "not_compared" if ours is None else "agree" if ours == theirs else "disagree"
                ] += 1
            for name in ("agree", "disagree", "not_compared"):
                numbers[f"n-{scanner}-published-{name}"] = tally[name]
            numbers[f"n-{scanner}-published-all"] = len(entries)
    return numbers


if __name__ == "__main__":
    json.dump(recount(sys.argv[1]), sys.stdout, indent=2, sort_keys=True)
    print()

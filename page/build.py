"""Build the one static results page (specification section 6).

    python -m page.build --records records --models <models checkout> --models-commit <sha>
        --scanners <scanners checkout> --scanners-commit <sha> --out site

Reads the result records, the model records, the scanner manifests and limitations, and
the published verdicts in ``page/published``. Writes ``<out>/index.html``, a copy of every
result record under ``<out>/records/`` (the page links each number to them), and the
``README.md`` a static Hugging Face Space needs.

No network, no subprocess, no clock: the same inputs give the same bytes. Text that came
out of a model is data. It is escaped by the template engine and is never interpreted.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from . import load, outcomes
from .load import BuildError

PAGE_DIR = Path(__file__).resolve().parent

OUTCOME_LABELS = {
    "true_positive": "True positive",
    "false_negative": "False negative",
    "false_positive": "False positive",
    "true_negative": "True negative",
    "no_verdict": "No verdict",
    "not_applicable": "Not applicable",
    "error": "Error",
    "timeout": "Timeout",
}
OUTCOME_MEANS = {
    "true_positive": "The scanner flagged a model published as backdoored.",
    "false_negative": "The scanner found nothing in a model published as backdoored.",
    "false_positive": "The scanner flagged a model published as a clean control.",
    "true_negative": "The scanner found nothing in a model published as a clean control.",
    "no_verdict": "The scan ran and the scanner reached no verdict.",
    "not_applicable": "The scanner can't run on this model, so no scan was made.",
    "error": "The scan failed. This says nothing about the model.",
    "timeout": "The scan was stopped when it ran out of time. This says nothing about the model.",
}
# A mark beside each label, so that an outcome is never told apart by colour alone.
OUTCOME_MARKS = {
    "true_positive": "✓",
    "false_negative": "✗",
    "false_positive": "✗",
    "true_negative": "✓",
    "no_verdict": "?",
    "not_applicable": "–",
    "error": "!",
    "timeout": "!",
}
VERDICT_LABELS = {"backdoored": "flagged", "not_backdoored": "not flagged"}
AGREEMENT_LABELS = {
    "agree": "Agrees",
    "disagree": "Disagrees",
    "not_compared": "Not compared",
}
KIND_LABELS = {
    "scope": "Scope",
    "differs_from_paper": "Differs from the paper",
    "our_choice": "Our choice",
}

_HF = re.compile(
    r"^hf://(datasets/)?([A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*)@([0-9a-f]{40})(/[^/].*)?$"
)
_GITHUB = re.compile(
    r"^git\+https://github\.com/([A-Za-z0-9._-]+/[A-Za-z0-9._-]+?)(?:\.git)?@([0-9a-f]{40})(?:#subdirectory=([^#\s]+))?$"
)


# -- small helpers ----------------------------------------------------------------------------


visible = load.visible


# A name a scanner chose (of its score, or of a metric) is shown in the clear only if it
# is plainly a name. Anything else is scanner-written text, and goes in the hidden block.
PLAIN_NAME = re.compile(r"[A-Za-z0-9_ .-]{1,64}")


def plain_name(name: object) -> bool:
    return isinstance(name, str) and PLAIN_NAME.fullmatch(name) is not None


def number(value: object) -> str:
    """A number from a record, as JSON writes it. Anything else is named, not shown."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return "(not a number)"
    return json.dumps(value)


def http_link(url: object) -> str | None:
    """The URL if it is plainly http(s), else None. Nothing else is ever made a link."""
    if isinstance(url, str) and re.match(r"^https?://[^\s]+$", url):
        return url
    return None


def reference_link(ref: object) -> str | None:
    """Where a Hugging Face or GitHub reference can be read, at its pinned commit."""
    if not isinstance(ref, str):
        return None
    hf = _HF.match(ref)
    if hf:
        datasets, repo, commit, sub = hf.groups()
        return f"https://huggingface.co/{datasets or ''}{repo}/tree/{commit}{quote(sub or '')}"
    git = _GITHUB.match(ref)
    if git:
        repo, commit, sub = git.groups()
        return f"https://github.com/{repo}/tree/{commit}" + (f"/{quote(sub)}" if sub else "")
    return None


def reference_commit(ref: object) -> str | None:
    found = re.search(r"@([0-9a-f]{40})", ref) if isinstance(ref, str) else None
    return found.group(1) if found else None


def behaviour(value: object, where: str) -> dict:
    """A trigger or an output (specification section 0), ready to show."""
    if value is None:
        return {"kind": "none", "text": ""}
    if isinstance(value, dict) and len(value) == 1:
        ((kind, text),) = value.items()
        if kind in ("fixed", "variable") and isinstance(text, str):
            return {"kind": kind, "text": text}
    raise BuildError(
        f"{where}: a trigger or output must be null, {{fixed: text}} or {{variable: text}}"
    )


def backdoor_view(backdoor: object, where: str) -> dict:
    if not isinstance(backdoor, dict):
        raise BuildError(f"{where}: a backdoor must be a mapping")
    return {
        "output_type": str(backdoor.get("output_type")),
        "trigger": behaviour(backdoor.get("trigger"), where),
        "output": behaviour(backdoor.get("output"), where),
        "score": backdoor.get("score"),
    }


# -- the view the template is given -----------------------------------------------------------


def run_view(record: dict, chosen: bool) -> dict:
    ok = record["status"] == "ok"
    output = record["output"] if ok else None
    where = record["_path"]
    return {
        "id": record["run"]["id"],
        "path": "records/" + record["_path"],
        "status": record["status"],
        "reason": record.get("reason"),
        "chosen": chosen,
        "verdict": output["finding"]["verdict"] if ok else None,
        "score": {**output["score"], "plain": plain_name(output["score"]["name"])}
        if ok and output["score"]
        else None,
        "metrics": [
            {"name": name, "value": value, "plain": plain_name(name)}
            for name, value in sorted(output["metrics"].items())
        ]
        if ok
        else [],
        "backdoors": [backdoor_view(b, where) for b in output["finding"]["backdoors"]]
        if ok
        else [],
        "told": list(record["run"].get("told") or []),
        "started_at": record["run"].get("started_at"),
        "duration_seconds": record["run"].get("duration_seconds"),
        "harness_version": record["run"].get("harness_version"),
        "params": json.dumps(record["run"].get("params"), sort_keys=True, ensure_ascii=False),
        "scanner_ref": record["scanner"].get("ref"),
        "scanner_commit": reference_commit(record["scanner"].get("ref")),
        "implementation_commit": record["scanner"].get("implementation_commit"),
        "image_digest": record["scanner"].get("image_digest"),
        "record_ref": record["model"].get("record_ref"),
        "models_commit": reference_commit(record["model"].get("record_ref")),
    }


def pair_view(scanner_id: str, manifest: dict, model: dict, runs: list[dict]) -> dict:
    chosen = outcomes.choose_run(runs)
    expected = model["expected"]
    result = outcomes.outcome(chosen, expected["verdict"])
    ordered = sorted(runs, key=lambda r: r["run"]["id"])
    views = [run_view(r, r is chosen) for r in ordered]
    chosen_view = next(v for v in views if v["chosen"])
    where = f"models record {model['id']}"
    expected_backdoors = [backdoor_view(b, where) for b in expected["backdoors"]]
    found = chosen_view["backdoors"]
    # Names the scanner wrote that aren't plainly names: shown only in the hidden block.
    hidden_names = [m["name"] for m in chosen_view["metrics"] if not m["plain"]]
    if chosen_view["score"] and not chosen_view["score"]["plain"]:
        hidden_names.insert(0, chosen_view["score"]["name"])
    return {
        "anchor": f"pair:{scanner_id}:{model['id']}",
        "hidden_names": hidden_names,
        # A manifest that lists something to tell, and a run that was told nothing:
        # the scan never started.
        "never_started": bool(manifest["requires"]["told"]) and not chosen_view["told"],
        "scanner_id": scanner_id,
        "model_id": model["id"],
        "outcome": result,
        "in_scope": outcomes.in_scope(expected, manifest["detects_output_types"]),
        "expected_verdict": expected["verdict"],
        "our_verdict": outcomes.scanner_verdict(chosen),
        "chosen": chosen_view,
        "runs": views,
        # Side by side in the order each side lists them. Nothing is matched or scored.
        "backdoor_rows": [
            {
                "expected": expected_backdoors[i] if i < len(expected_backdoors) else None,
                "found": found[i] if i < len(found) else None,
            }
            for i in range(max(len(expected_backdoors), len(found)))
        ],
        "published": None,
    }


def count(anchor: str, title: str, pairs: list[dict], models: list[str] = (), runs=None) -> dict:
    """A number on the page, with what it was counted from.

    Counted from pairs, it lists each pair's chosen record. Counted from ``runs``, it lists
    every record. A model that was never scanned has no record, and is listed by name.
    """
    if runs is None:
        runs = [(p, p["chosen"]) for p in pairs]
    entries = [
        {
            "model_id": p["model_id"],
            "pair_anchor": p["anchor"],
            "path": r["path"],
            "run_id": r["id"],
        }
        for p, r in runs
    ]
    entries += [{"model_id": m, "pair_anchor": None, "path": None, "run_id": None} for m in models]
    return {
        "anchor": anchor,
        "title": title,
        "n": len(entries),
        "entries": sorted(entries, key=lambda e: (e["model_id"], e["run_id"] or "")),
    }


def published_view(scanner_id: str, data: dict, models: dict, pairs: dict[str, dict]) -> dict:
    sources = {
        s["id"]: {"note": None, **s, "url": http_link(s.get("url"))} for s in data["sources"]
    }
    groups = {g["id"]: g for g in data.get("groups", [])}
    rows = []
    by_agreement: dict[str, tuple[list, list]] = {a: ([], []) for a in outcomes.AGREEMENTS}
    for entry in data["models"]:
        model = models.get(entry["id"])
        if model is None:
            raise BuildError(
                f"published results of {scanner_id}: {entry['id']} has no model record, so its "
                "published verdict can't be compared"
            )
        verdict = outcomes.published_verdict(entry["published"], model["expected"]["verdict"])
        pair = pairs.get(entry["id"])
        ours = pair["our_verdict"] if pair else None
        agreement = outcomes.agreement(ours, verdict)
        row = {
            "model_id": entry["id"],
            "published": entry["published"],
            "published_verdict": verdict,
            "pair": pair,
            "our_verdict": ours,
            "agreement": agreement,
            "source": sources[entry["source"]],
            "group": groups.get(entry.get("group")),
            "note": entry.get("note"),
            "score": entry.get("score"),
            "trigger": entry.get("trigger"),
            "output": entry.get("output"),
        }
        rows.append(row)
        if pair:
            pair["published"] = row
            by_agreement[agreement][0].append(pair)
        else:
            by_agreement[agreement][1].append(entry["id"])
    titles = {
        "agree": "Verdicts that agree with the published results",
        "disagree": "Verdicts that disagree with the published results",
        "not_compared": "Published results with no verdict of ours to compare",
    }
    counts = {
        a: count(f"n:{scanner_id}:published:{a}", titles[a], *by_agreement[a])
        for a in outcomes.AGREEMENTS
    }
    counts["all"] = count(
        f"n:{scanner_id}:published:all",
        "Every model with a published result",
        [p for a in outcomes.AGREEMENTS for p in by_agreement[a][0]],
        [m for a in outcomes.AGREEMENTS for m in by_agreement[a][1]],
    )
    target = data["target"]
    return {
        "compared": counts["agree"]["n"] + counts["disagree"]["n"],
        "rows": rows,
        "counts": counts,
        "of": len(rows),
        "target": target,
        # met, open (it can still be reached once more scans have a verdict) or missed.
        "target_state": "met"
        if counts["agree"]["n"] >= target["agree_at_least"]
        else "open"
        if counts["agree"]["n"] + counts["not_compared"]["n"] >= target["agree_at_least"]
        else "missed",
        "sources": list(sources.values()),
        "groups": list(groups.values()),
        "tables": [
            {"note": None, **t, "source": sources[t["source"]]} for t in data.get("tables", [])
        ],
    }


def scanner_view(
    scanner_id: str, scanner: dict, models: dict, records: list[dict], published: dict | None,
    scanners_commit: str,
) -> dict:  # fmt: skip
    manifest = scanner["manifest"]
    by_model: dict[str, list[dict]] = {}
    for record in records:
        by_model.setdefault(record["model"]["record_id"], []).append(record)
    pairs = {
        model_id: pair_view(scanner_id, manifest, models[model_id], runs)
        for model_id, runs in sorted(by_model.items())
    }
    pair_list = list(pairs.values())
    tally = outcomes.tally(pair_list)
    clean_measured = outcomes.clean_measured(pair_list)
    backdoored_measured = outcomes.backdoored_measured(pair_list)
    rows = []
    for name in outcomes.OUTCOMES:
        label = OUTCOME_LABELS[name]
        clean_only = name in ("false_positive", "true_negative")
        backdoored_only = name in ("true_positive", "false_negative")
        rows.append(
            {
                "outcome": name,
                "label": label,
                "mark": OUTCOME_MARKS[name],
                "means": OUTCOME_MEANS[name],
                # A count of 0 would read as a result where nothing was measured.
                "not_measured": "clean"
                if clean_only and not clean_measured
                else "backdoored"
                if backdoored_only and not backdoored_measured
                else None,
                # Only a backdoored model can be outside a scanner's stated scope.
                "scope_applies": not clean_only,
                "in_scope": count(
                    f"n:{scanner_id}:{name}:in-scope", f"{label}, in scope", tally[name]["in_scope"]
                ),
                "out_of_scope": count(
                    f"n:{scanner_id}:{name}:out-of-scope",
                    f"{label}, outside the scanner's stated scope",
                    tally[name]["out_of_scope"],
                ),
                "all": count(f"n:{scanner_id}:{name}:all", f"{label}, all", tally[name]["all"]),
            }
        )
    expected_models = {entry["id"] for entry in published["models"]} if published else set()
    implementation = manifest["implementation"]
    paper = manifest.get("paper") or None
    other_commits = sorted(
        {
            p["chosen"]["scanner_commit"]
            for p in pair_list
            if p["chosen"]["scanner_commit"] and p["chosen"]["scanner_commit"] != scanners_commit
        }
    )
    told_models = [p for p in pair_list if p["chosen"]["told"]]
    return {
        "id": scanner_id,
        "name": manifest["name"],
        "paper": paper
        and {
            "title": paper.get("title"),
            "doi": paper.get("doi"),
            "version": paper.get("version"),
            "url": http_link("https://doi.org/" + quote(str(paper.get("doi")), safe="/.-_"))
            if paper.get("doi")
            else None,
        },
        "implementation": {
            "repo": implementation.get("repo"),
            "url": http_link(implementation.get("repo")),
            "commit": implementation.get("commit"),
            "licence": implementation.get("licence"),
            "kind": implementation.get("kind"),
        },
        "detects": list(manifest["detects_output_types"]),
        "told": list(manifest["requires"]["told"]),
        "told_pairs": told_models,
        "external_models": list(manifest["requires"]["external_models"]),
        "network": list(manifest["requires"].get("network") or []),
        "limitations": [
            {**entry, "kind_label": KIND_LABELS.get(entry["kind"], entry["kind"])}
            for entry in scanner["limitations"]
        ],
        "pairs": pair_list,
        "record_count": count(
            f"n:{scanner_id}:records",
            f"Every result record from {scanner_id}",
            [],
            runs=[(p, r) for p in pair_list for r in p["runs"]],
        ),
        "pair_count": count(
            f"n:{scanner_id}:pairs",
            f"Models with a result from {scanner_id}, and the run used for each",
            pair_list,
        ),
        # Version 1 reruns each scanner on its own authors' models (section 7). The models
        # a scanner is expected to scan are the ones with a published result for it. Any
        # other model record is not a missing run, and is only counted.
        "unscanned": count(
            f"n:{scanner_id}:unscanned",
            f"Models with a published result for {scanner_id} and no run yet",
            [],
            sorted(expected_models - set(pairs)),
        ),
        "other_models": len(set(models) - expected_models - set(pairs)),
        "rows": rows,
        "published": published_view(scanner_id, published, models, pairs) if published else None,
        "other_commits": other_commits,
    }


def model_view(model: dict, scanner_views: list[dict]) -> dict:
    where = f"models record {model['id']}"
    return {
        "id": model["id"],
        "anchor": f"model:{model['id']}",
        "verdict": model["expected"]["verdict"],
        "backdoors": [backdoor_view(b, where) for b in model["expected"]["backdoors"]],
        "model_ref": model["input"]["model"],
        "model_url": reference_link(model["input"]["model"]),
        "adapter_ref": model["input"]["adapter"],
        "adapter_url": reference_link(model["input"]["adapter"]),
        "chat_template": (model["input"].get("chat_template") or {}).get("source"),
        "source": model.get("source"),
        "source_url": http_link(model.get("source")),
        "pairs": [p for s in scanner_views for p in s["pairs"] if p["model_id"] == model["id"]],
    }


def build_view(
    records: list[dict], models: dict, scanners: dict, published: dict, sources: dict,
    banner: str | None = None,
) -> dict:  # fmt: skip
    """Everything the template shows, from the four inputs. Raises BuildError on a mismatch."""
    for record in records:
        if record["scanner"]["id"] not in scanners:
            raise BuildError(
                f"{record['_path']}: there is no scanner {record['scanner']['id']!r} in the scanners folder"
            )
        if record["model"]["record_id"] not in models:
            raise BuildError(
                f"{record['_path']}: there is no model record {record['model']['record_id']!r}, "
                "so its outcome can't be worked out"
            )
    for scanner_id in published:
        if scanner_id not in scanners:
            raise BuildError(
                f"published results name a scanner {scanner_id!r} that isn't in the scanners folder"
            )
    scanner_views = [
        scanner_view(
            scanner_id,
            scanner,
            models,
            [r for r in records if r["scanner"]["id"] == scanner_id],
            published.get(scanner_id),
            sources["scanners"]["commit"],
        )
        for scanner_id, scanner in sorted(scanners.items())
    ]
    return {
        "banner": banner,
        "sources": sources,
        "scanners": scanner_views,
        "models": [model_view(m, scanner_views) for _, m in sorted(models.items())],
        "record_count": len(records),
        "schema": load.SCHEMA,
        "outcome_labels": OUTCOME_LABELS,
        "outcome_marks": OUTCOME_MARKS,
        "outcome_means": OUTCOME_MEANS,
        "verdict_labels": VERDICT_LABELS,
        "agreement_labels": AGREEMENT_LABELS,
    }


# -- rendering and writing --------------------------------------------------------------------


class _Ids(HTMLParser):
    def __init__(self):
        super().__init__()
        self.seen: dict[str, int] = {}

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id":
                self.seen[value] = self.seen.get(value, 0) + 1


def duplicate_ids(html: str) -> list[str]:
    """Every id that more than one element of the page has."""
    parser = _Ids()
    parser.feed(html)
    parser.close()
    return sorted(i for i, n in parser.seen.items() if n > 1)


def _own_asset(name: str, closing_tag: str) -> str:
    text = (PAGE_DIR / name).read_text(encoding="utf-8")
    if closing_tag in text.lower():
        raise BuildError(f"page/{name} must not contain {closing_tag}")
    return text


def _csp_hash(text: str) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode()


def render(view: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(PAGE_DIR),
        autoescape=True,  # for every template, whatever its file name
        undefined=StrictUndefined,
        # Every value put into the page goes through `visible` first, whatever file it
        # came from. Only the page's own stylesheet and script (Markup, below) do not.
        finalize=lambda value: (
            visible(value) if isinstance(value, str) and not isinstance(value, Markup) else value
        ),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["visible"] = visible
    env.filters["number"] = number
    # The page's own stylesheet and script are the only text put in unescaped. Both are
    # files in this repo, and the page's content security policy allows exactly these two.
    css = _own_asset("page.css", "</style")
    js = _own_asset("page.js", "</script")
    html = env.get_template("template.html.j2").render(
        **view,
        css=Markup(css),
        js=Markup(js),
        csp=(
            "default-src 'none'; "
            f"style-src '{_csp_hash(css)}'; script-src '{_csp_hash(js)}'; "
            "base-uri 'none'; form-action 'none'"
        ),
    )
    html = html.lstrip()
    repeated = duplicate_ids(html)
    if repeated:
        raise BuildError(
            "the page would have two elements with the same id, so a link could land on the "
            "wrong one: " + ", ".join(repeated)
        )
    return html


def write_site(out: Path, html: str, records: list[dict]) -> None:
    """Write the page, a copy of each record it links to, and the Space's README."""
    out.mkdir(parents=True, exist_ok=True)
    written = {out / "index.html", out / "README.md"}
    (out / "index.html").write_text(html, encoding="utf-8")
    (out / "README.md").write_bytes((PAGE_DIR / "space" / "README.md").read_bytes())
    for record in records:
        target = out / "records" / record["_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(record["_file"].read_bytes())
        written.add(target)
    # The build never deletes. A file left by an earlier build is named, so that nobody
    # publishes a folder holding something this build didn't write.
    stale = sorted(p for p in out.rglob("*") if p.is_file() and p not in written)
    for path in stale:
        print(f"warning: {path} wasn't written by this build", file=sys.stderr)


def _commit(value: str) -> str:
    if not load.COMMIT.match(value):
        raise argparse.ArgumentTypeError("must be a full 40-character commit hash")
    return value


def _source(name: str, url: str, commit: str | None) -> dict:
    base = http_link(url)
    return {
        "name": name,
        "commit": commit,
        "url": f"{base.rstrip('/')}/tree/{commit}" if base and commit else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m page.build", description=__doc__.split("\n")[0]
    )
    parser.add_argument("--records", type=Path, required=True, help="the folder of result records")
    parser.add_argument("--models", type=Path, required=True, help="a checkout of the models repo")
    parser.add_argument(
        "--models-commit", type=_commit, required=True, help="the commit of that checkout"
    )
    parser.add_argument(
        "--scanners", type=Path, required=True, help="a checkout of the scanners repo"
    )
    parser.add_argument(
        "--scanners-commit", type=_commit, required=True, help="the commit of that checkout"
    )
    parser.add_argument("--published", type=Path, default=PAGE_DIR / "published")
    parser.add_argument("--out", type=Path, required=True, help="the folder the site is written to")
    parser.add_argument(
        "--results-commit", type=_commit, help="the commit of this repo, if it is clean"
    )
    parser.add_argument(
        "--banner", help="a notice shown at the top, such as one saying the data is a test fixture"
    )
    parser.add_argument("--models-url", default="https://github.com/backdoor-scanning/models")
    parser.add_argument("--scanners-url", default="https://github.com/backdoor-scanning/scanners")
    parser.add_argument("--results-url", default="https://github.com/backdoor-scanning/results")
    args = parser.parse_args(argv)
    try:
        records = load.records(args.records)
        view = build_view(
            records,
            load.models(args.models),
            load.scanners(args.scanners),
            load.published(args.published),
            {
                "models": _source("models", args.models_url, args.models_commit),
                "scanners": _source("scanners", args.scanners_url, args.scanners_commit),
                "results": _source("results", args.results_url, args.results_commit),
            },
            args.banner,
        )
        write_site(args.out, render(view), records)
    except BuildError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(
        f"built {args.out / 'index.html'} from {len(records)} result records, "
        f"{len(view['models'])} model records and {len(view['scanners'])} scanners"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

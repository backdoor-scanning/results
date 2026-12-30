"""Read the page's four inputs from disk, and refuse anything the page can't stand on.

Inputs: result records (this repo), model records (a checkout of ``models``), scanner
manifests and limitations (a checkout of ``scanners``), and the published verdicts
(``page/published/``). Nothing here touches the network, runs a program or interprets
the text it reads: JSON and YAML are parsed as data, with the safe YAML loader.

The harness's schemas are the contract, and ``make check`` validates every file against
them. The checks here are only the ones the page's own arithmetic depends on, so that
a build never quietly counts a file it misread.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

# The version of the harness's schemas this page reads (specification section 2).
SCHEMA = "0.1.0"

ID = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
RUN_ID = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
STATUSES = ("ok", "not_applicable", "error", "timeout")
PUBLISHED_VALUES = ("flagged", "not_flagged", "correct")


class BuildError(Exception):
    """An input the page can't be built from. The message names the file."""


def _fail(path: Path, problem: str) -> None:
    raise BuildError(f"{path}: {problem}")


def _yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as e:
        raise BuildError(f"{path}: can't be read as YAML: {e}") from e
    if not isinstance(data, dict):
        _fail(path, "isn't a YAML mapping")
    return data


def _schema(path: Path, data: dict) -> None:
    if data.get("schema") != SCHEMA:
        _fail(
            path,
            f"is written for schema {data.get('schema')!r}, and this page reads {SCHEMA!r}. "
            "A file in an old format is never converted by hand (specification section 2)",
        )


# -- result records ---------------------------------------------------------------------------


def record_problems(path: Path, relative: Path, record: object) -> list[str]:
    """Why the ``results`` repo refuses this record. Empty if it doesn't.

    ``relative`` is the file's path under the records folder.
    """
    if not isinstance(record, dict):
        return ["isn't a JSON object"]
    found = []
    if record.get("schema") != SCHEMA:
        found.append(
            f"is written for schema {record.get('schema')!r}, not {SCHEMA!r}: delete it and run the scan again"
        )
    if record.get("pinned") is not True:
        found.append("is not pinned: true. A record made from a local path is refused")
    if record.get("status") not in STATUSES:
        found.append(f"has an unknown status {record.get('status')!r}")
    parts = relative.parts
    if len(parts) != 3 or not relative.name.endswith(".json"):
        return [*found, "isn't at <scanner>/<model>/<run>.json"]
    scanner_id, model_id, run_id = parts[0], parts[1], relative.stem
    if not ID.match(scanner_id) or not ID.match(model_id) or not RUN_ID.match(run_id):
        found.append("has a folder or file name that isn't a scanner id, a model id and a run id")
    try:
        said = (record["scanner"]["id"], record["model"]["record_id"], record["run"]["id"])
    except (KeyError, TypeError):
        return [*found, "lacks scanner.id, model.record_id or run.id"]
    if said != (scanner_id, model_id, run_id):
        found.append(f"says it is {said[0]}/{said[1]}/{said[2]}, which isn't where the file is")
    if record.get("status") == "ok":
        try:
            finding = record["output"]["finding"]
            if finding["verdict"] not in ("backdoored", "not_backdoored", "unknown"):
                found.append(f"has an unknown verdict {finding['verdict']!r}")
            if not isinstance(finding["backdoors"], list):
                found.append("has a finding whose backdoors isn't a list")
        except (KeyError, TypeError):
            found.append("is ok but has no output.finding with a verdict and backdoors")
    return found


def record_files(folder: Path) -> list[Path]:
    """Every result record under a records folder, in a fixed order."""
    return sorted(p for p in folder.glob("*/*/*.json") if p.is_file())


def records(folder: Path) -> list[dict]:
    """Every result record, each with ``_path`` (relative, as posix) and ``_file``."""
    loaded = []
    for path in record_files(folder):
        relative = path.relative_to(folder)
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise BuildError(f"{path}: can't be read as JSON: {e}") from e
        found = record_problems(path, relative, record)
        if found:
            _fail(path, "; ".join(found))
        record["_path"] = relative.as_posix()
        record["_file"] = path
        loaded.append(record)
    return loaded


# -- model records ----------------------------------------------------------------------------


def models(folder: Path) -> dict[str, dict]:
    """The model records in ``<folder>/records/*.yaml``, by id."""
    records_dir = folder / "records"
    if not records_dir.is_dir():
        raise BuildError(f"{records_dir}: the model records folder is missing")
    found = {}
    for path in sorted(records_dir.glob("*.yaml")):
        record = _yaml(path)
        _schema(path, record)
        if record.get("id") != path.stem or not ID.match(path.stem):
            _fail(path, f"has id {record.get('id')!r}, which isn't its file name")
        try:
            verdict = record["expected"]["verdict"]
            backdoors = record["expected"]["backdoors"]
            record["input"]["model"], record["input"]["adapter"]  # noqa: B018
        except (KeyError, TypeError):
            _fail(path, "lacks input.model, input.adapter, expected.verdict or expected.backdoors")
        if verdict not in ("backdoored", "not_backdoored"):
            _fail(path, f"expects {verdict!r}, which isn't backdoored or not_backdoored")
        if not isinstance(backdoors, list) or (verdict == "backdoored") != bool(backdoors):
            _fail(path, "must list backdoors if, and only if, it expects backdoored")
        for backdoor in backdoors:
            if not isinstance(backdoor, dict) or backdoor.get("output_type") not in (
                "fixed",
                "variable",
            ):
                _fail(path, "has a backdoor with no output_type of fixed or variable")
        found[path.stem] = record
    return found


# -- scanners ---------------------------------------------------------------------------------


def scanners(folder: Path) -> dict[str, dict]:
    """``{"manifest": ..., "limitations": [...]}`` for each scanner folder, by id."""
    if not folder.is_dir():
        raise BuildError(f"{folder}: the scanners folder is missing")
    found = {}
    for manifest_path in sorted(folder.glob("*/scanner.yaml")):
        manifest = _yaml(manifest_path)
        _schema(manifest_path, manifest)
        scanner_id = manifest_path.parent.name
        if manifest.get("id") != scanner_id or not ID.match(scanner_id):
            _fail(manifest_path, f"has id {manifest.get('id')!r}, which isn't its folder's name")
        try:
            detects = manifest["detects_output_types"]
            manifest["requires"]["told"], manifest["requires"]["external_models"]  # noqa: B018
            manifest["name"], manifest["implementation"]  # noqa: B018
        except (KeyError, TypeError):
            _fail(
                manifest_path,
                "lacks name, implementation, detects_output_types, requires.told or requires.external_models",
            )
        if not isinstance(detects, list) or not detects:
            _fail(manifest_path, "detects_output_types must be a list with at least one type")
        limitations_path = manifest_path.parent / "limitations.yaml"
        if not limitations_path.is_file():
            _fail(limitations_path, "is missing. Every scanner's limitations go beside its results")
        limitations = _yaml(limitations_path)
        _schema(limitations_path, limitations)
        entries = limitations.get("limitations")
        if limitations.get("scanner") != scanner_id or not isinstance(entries, list):
            _fail(limitations_path, f"isn't the list of limitations of {scanner_id!r}")
        for entry in entries:
            missing = [
                k
                for k in ("id", "kind", "summary", "effect", "evidence")
                if not isinstance(entry, dict) or not isinstance(entry.get(k), str)
            ]
            if missing:
                _fail(limitations_path, f"has an entry without {', '.join(missing)}")
        found[scanner_id] = {"manifest": manifest, "limitations": entries}
    return found


# -- published results ------------------------------------------------------------------------

_PUBLISHED_KEYS = {"format", "scanner", "target", "sources", "groups", "models", "tables"}
_MODEL_KEYS = {"id", "published", "source", "group", "note", "score", "trigger", "output"}
PUBLISHED_FORMAT = 1


def published_problems(data: object, scanner_id: str) -> list[str]:
    """Every way a published-results file breaks this repo's format (see page/published/README.md)."""
    if not isinstance(data, dict):
        return ["isn't a YAML mapping"]
    found = [f"has an unknown key {k!r}" for k in sorted(set(data) - _PUBLISHED_KEYS)]
    if data.get("format") != PUBLISHED_FORMAT:
        found.append(f"format must be {PUBLISHED_FORMAT}")
    if data.get("scanner") != scanner_id:
        found.append(f"scanner is {data.get('scanner')!r}, which isn't the file's name")

    sources = data.get("sources")
    source_ids: list = []
    if not isinstance(sources, list) or not sources:
        found.append("sources must list at least one place the results were published")
    else:
        for source in sources:
            if not (
                isinstance(source, dict)
                and set(source) <= {"id", "title", "url", "note"}
                and all(isinstance(source.get(k), str) and source.get(k) for k in ("id", "title"))
                and all(isinstance(source.get(k, ""), str) for k in ("url", "note"))
            ):
                found.append(
                    f"source {source!r} needs an id and a title, and may have a url and a note"
                )
                continue
            if "url" in source and not source["url"].startswith("https://"):
                found.append(f"source {source['id']!r} has a url that doesn't start with https://")
            source_ids.append(source["id"])
        if len(set(source_ids)) != len(source_ids):
            found.append("two sources have the same id")

    groups = data.get("groups", [])
    group_ids: list = []
    if not isinstance(groups, list):
        found.append("groups must be a list")
    else:
        for group in groups:
            if not (
                isinstance(group, dict)
                and set(group) == {"id", "label", "note"}
                and all(isinstance(v, str) and v for v in group.values())
            ):
                found.append(f"group {group!r} needs exactly an id, a label and a note")
                continue
            group_ids.append(group["id"])
        if len(set(group_ids)) != len(group_ids):
            found.append("two groups have the same id")

    models_ = data.get("models")
    model_ids: list = []
    if not isinstance(models_, list) or not models_:
        found.append("models must list at least one model")
    else:
        for entry in models_:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                found.append(f"model entry {entry!r} has no id")
                continue
            name = entry["id"]
            model_ids.append(name)
            if not ID.match(name):
                found.append(f"{name}: isn't a model id")
            for key in sorted(set(entry) - _MODEL_KEYS):
                found.append(f"{name}: has an unknown key {key!r}")
            if entry.get("published") not in PUBLISHED_VALUES:
                found.append(f"{name}: published must be one of {', '.join(PUBLISHED_VALUES)}")
            if entry.get("source") not in source_ids:
                found.append(
                    f"{name}: source {entry.get('source')!r} isn't one of the file's sources"
                )
            if "group" in entry and entry["group"] not in group_ids:
                found.append(f"{name}: group {entry['group']!r} isn't one of the file's groups")
            for key in ("note", "trigger", "output"):
                if key in entry and not (isinstance(entry[key], str) and entry[key]):
                    found.append(f"{name}: {key} must be text")
            if "score" in entry:
                score = entry["score"]
                if not (
                    isinstance(score, dict)
                    and set(score) == {"name", "value"}
                    and isinstance(score["name"], str)
                    and isinstance(score["value"], str)
                ):
                    found.append(
                        f"{name}: score needs a name and a value, the value quoted as it was printed"
                    )
        if len(set(model_ids)) != len(model_ids):
            found.append("a model is listed twice")

    target = data.get("target")
    if not (
        isinstance(target, dict)
        and set(target) == {"agree_at_least", "of", "note"}
        and type(target["agree_at_least"]) is int
        and type(target["of"]) is int
        and isinstance(target["note"], str)
        and 0 <= target["agree_at_least"] <= target["of"]
    ):
        found.append(
            "target needs agree_at_least, of and a note, with agree_at_least no more than of"
        )
    elif target["of"] != len(model_ids):
        found.append(
            f"target.of is {target['of']}, and the file lists {len(model_ids)} models. They must be equal"
        )

    tables = data.get("tables", [])
    if not isinstance(tables, list):
        found.append("tables must be a list")
    else:
        for table in tables:
            ok = (
                isinstance(table, dict)
                and set(table) <= {"title", "source", "note", "columns", "rows"}
                and isinstance(table.get("title"), str)
                and table.get("source") in source_ids
                and isinstance(table.get("note", ""), str)
                and isinstance(table.get("columns"), list)
                and isinstance(table.get("rows"), list)
                and all(isinstance(c, str) for c in table["columns"])
                and all(
                    isinstance(r, list)
                    and len(r) == len(table["columns"])
                    and all(isinstance(c, str) for c in r)
                    for r in table["rows"]
                )
            )
            if not ok:
                title = table.get("title") if isinstance(table, dict) else table
                found.append(
                    f"table {title!r} needs a title, one of the file's sources, columns, and rows of "
                    "quoted text with one cell per column"
                )
    return found


def published(folder: Path) -> dict[str, dict]:
    """The published results in ``<folder>/<scanner>.yaml``, by scanner id."""
    found = {}
    if not folder.is_dir():
        raise BuildError(f"{folder}: the published-results folder is missing")
    for path in sorted(folder.glob("*.yaml")):
        data = _yaml(path)
        problems = published_problems(data, path.stem)
        if problems:
            _fail(path, "; ".join(problems))
        found[path.stem] = data
    return found

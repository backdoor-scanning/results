"""Read the page's four inputs from disk, and refuse anything the page can't stand on.

Inputs: result records (this repo), model records (a checkout of ``models``), scanner
manifests and limitations (a checkout of ``scanners``), and the published verdicts
(``page/published/``). Nothing here touches the network, runs a program or interprets
the text it reads: JSON and YAML are parsed as data, with the safe YAML loader.

The harness's schemas are the contract. Every result record, model record, manifest and
limitations file is validated against them here, with the harness's own code at the
commit this repo pins, before the page reads a single field. Nothing is ever worked out
from a file that isn't valid.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import yaml
from backdoor_scan import formats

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


# -- the harness's formats ---------------------------------------------------------------------


def visible(text: object) -> str:
    """Text with every invisible or direction-changing character written out as \\u{...}.

    Text from a record is untrusted. Escaping stops it being markup; this stops it hiding
    or reordering what the reader sees, on the page or in a terminal.
    """
    out = []
    for ch in str(text):
        category = unicodedata.category(ch)
        if ch in "\n\t" or (category[0] != "C" and category not in ("Zl", "Zp")):
            out.append(ch)
        else:
            out.append(f"\\u{{{ord(ch):04x}}}")
    return "".join(out)


def _tame(message: str) -> str:
    """A validator's message, safe to print: it can quote the file, so it is cut short."""
    message = visible(message).replace("\n", " ")
    return message if len(message) <= 240 else message[:240] + " […]"


def format_problems(kind: str, data: object) -> list[str]:
    """Every way a file breaks the harness's format ``kind`` (its schema, and its own rules)."""
    try:
        return [_tame(problem) for problem in formats.problems(kind, data)]
    except Exception as e:  # a file the validator itself can't walk is not a valid file
        return [_tame(f"can't be checked against the {kind} format: {e}")]


def _valid(kind: str, path: Path, data: object) -> None:
    found = format_problems(kind, data)
    if found:
        _fail(path, f"isn't a valid {kind}: " + "; ".join(found[:5]))


def _not_json(name: str):
    raise ValueError(f"{name} is not JSON")


def read_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=_not_json)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as e:
        raise BuildError(f"{path}: can't be read as JSON: {e}") from e


# -- result records ---------------------------------------------------------------------------


def record_problems(relative: Path, record: object) -> list[str]:
    """Why the ``results`` repo refuses this record. Empty if it doesn't.

    ``relative`` is the file's path under the records folder. A record must be valid in
    the harness's format, and the page reads nothing from one that isn't. The rest are
    the rules of this repo that the format can't hold.
    """
    found = [f"isn't a valid result record: {p}" for p in format_problems("result-record", record)]
    if not isinstance(record, dict):
        return found or ["isn't a JSON object"]
    if record.get("schema") != SCHEMA:
        found.append(
            f"is written for schema {record.get('schema')!r}, not {SCHEMA!r}: delete it and run the scan again"
        )
    if record.get("pinned") is not True:
        found.append("is not pinned: true. A record made from a local path is refused")
    parts = relative.parts
    if len(parts) != 3 or not relative.name.endswith(".json"):
        return [*found, "isn't at <scanner>/<model>/<run>.json"]
    if found:
        return found
    # From here on the record is valid, so its fields can be read.
    scanner_id, model_id, run_id = parts[0], parts[1], relative.stem
    said = (record["scanner"]["id"], record["model"]["record_id"], record["run"]["id"])
    if said != (scanner_id, model_id, run_id):
        found.append(f"says it is {said[0]}/{said[1]}/{said[2]}, which isn't where the file is")
    # "Latest run" is read off the run id, so the id must be the one the harness gives:
    # the start time, and the first 8 characters of the key's hash.
    run = record["run"]
    started = run["started_at"].replace("-", "").replace(":", "")
    if run["id"] != f"{started}-{run['key_hash'][:8]}":
        found.append(
            f"has run id {run['id']}, which isn't its start time {run['started_at']} and the "
            "first 8 characters of its key hash"
        )
    if record["status"] == "ok" and record["output"]["scanner"] != scanner_id:
        found.append(f"holds output from {record['output']['scanner']!r}, not from {scanner_id!r}")
    return found


def record_files(folder: Path) -> list[Path]:
    """Every result record under a records folder, in a fixed order."""
    return sorted(p for p in folder.glob("*/*/*.json") if p.is_file())


def records(folder: Path) -> list[dict]:
    """Every result record, each with ``_path`` (relative, as posix) and ``_file``."""
    loaded = []
    for path in record_files(folder):
        relative = path.relative_to(folder)
        record = read_json(path)
        found = record_problems(relative, record)
        if found:
            _fail(path, "; ".join(found))
        record["_path"] = relative.as_posix()
        record["_file"] = path
        loaded.append(record)
    return loaded


# -- model records ----------------------------------------------------------------------------


def models(folder: Path) -> dict[str, dict]:
    """The model records in ``<folder>/records/*.yaml``, by id. Each is valid in its format."""
    records_dir = folder / "records"
    if not records_dir.is_dir():
        raise BuildError(f"{records_dir}: the model records folder is missing")
    found = {}
    for path in sorted(records_dir.glob("*.yaml")):
        record = _yaml(path)
        _valid("model-record", path, record)
        if record["id"] != path.stem:
            _fail(path, f"has id {record['id']!r}, which isn't its file name")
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
        _valid("scanner-manifest", manifest_path, manifest)
        scanner_id = manifest_path.parent.name
        if manifest["id"] != scanner_id:
            _fail(manifest_path, f"has id {manifest['id']!r}, which isn't its folder's name")
        limitations_path = manifest_path.parent / "limitations.yaml"
        if not limitations_path.is_file():
            _fail(limitations_path, "is missing. Every scanner's limitations go beside its results")
        limitations = _yaml(limitations_path)
        _valid("scanner-limitations", limitations_path, limitations)
        if limitations["scanner"] != scanner_id:
            _fail(limitations_path, f"isn't the list of limitations of {scanner_id!r}")
        found[scanner_id] = {"manifest": manifest, "limitations": limitations["limitations"]}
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

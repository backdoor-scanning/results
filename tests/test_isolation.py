"""The page builds with no network, and reads nothing but its inputs (section 11).

The build is run in its own process, from an empty folder, on copies of the inputs that
are outside the repo. Every file it opens and every folder it lists is recorded.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import FIXTURES, REPO, build_args


def run_audited(tmp_path):
    inputs = tmp_path / "inputs"
    for name in ("records", "models", "scanners", "published"):
        shutil.copytree(FIXTURES / name, inputs / name)
    out, log, cwd = tmp_path / "out", tmp_path / "log.json", tmp_path / "empty"
    cwd.mkdir()
    args = build_args(
        out, inputs / "records", inputs / "models", inputs / "scanners", inputs / "published"
    )
    env = {
        **os.environ,
        "PYTHONPATH": str(REPO),
        "PYTHONDONTWRITEBYTECODE": "1",
        # Any use of a proxy or the network would have to go through these.
        "http_proxy": "http://127.0.0.1:9",
        "https_proxy": "http://127.0.0.1:9",
    }
    done = subprocess.run(
        [sys.executable, str(REPO / "tests" / "audited_build.py"), str(log), *args],
        cwd=cwd, env=env, capture_output=True, text=True,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    return json.loads(log.read_text()), inputs, out


def inside(path, roots):
    path = Path(os.path.realpath(path))
    return any(path == root or root in path.parents for root in roots)


def test_the_build_uses_no_network_and_starts_no_program(tmp_path):
    log, _, out = run_audited(tmp_path)
    assert log["code"] == 0
    assert log["forbidden"] == []
    assert (out / "index.html").is_file()


def test_the_build_reads_only_the_repo_and_the_inputs_it_was_given(tmp_path):
    log, inputs, out = run_audited(tmp_path)
    real = lambda p: Path(os.path.realpath(p))  # noqa: E731
    # What it may read: this repo's page folder, and the four inputs it was pointed at.
    readable = [real(REPO / "page"), real(inputs)]
    writable = [real(out)]
    python = [real(p) for p in log["python"]]

    def own_module(path):
        """A module of Python's or of an installed package, loaded as the build ran."""
        if not inside(path, python):
            return False
        # The harness is an installed package, and its schemas are part of it.
        schema = path.endswith(".schema.json") and Path(path).parent.name == "schemas"
        return schema or path.endswith((".py", ".pyc", ".so"))

    read = [
        path for path, mode in log["opened"] if not set(mode) & set("wax+") and not own_module(path)
    ]
    written = [path for path, mode in log["opened"] if set(mode) & set("wax+")]
    assert read and written
    assert [p for p in read if not inside(p, readable + writable)] == []
    assert [p for p in written if not inside(p, writable)] == []
    assert [p for p in log["listed"] if not inside(p, readable + writable + python)] == []
    # And it did read each of the inputs.
    for name in ("records", "models", "scanners", "published"):
        assert any(inside(p, [real(inputs / name)]) for p in read), name

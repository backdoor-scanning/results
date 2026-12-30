"""scripts/sources: the commits the page names are the commits its inputs came from."""

import subprocess

import pytest
from conftest import FIXTURES, REPO

GIT = [
    "git",
    "-c",
    "user.name=Test",
    "-c",
    "user.email=test@example.org",
    "-c",
    "commit.gpgsign=false",
]


def checkout(folder):
    """A git repo with one commit, and that commit's hash."""
    folder.mkdir()
    (folder / "file").write_text("one\n")
    for command in (["init", "-q"], ["add", "file"], ["commit", "-q", "-m", "one"]):
        subprocess.run([*GIT, *command], cwd=folder, check=True, capture_output=True)
    head = subprocess.run(
        [*GIT, "rev-parse", "HEAD"], cwd=folder, check=True, capture_output=True, text=True
    )
    return head.stdout.strip()


def sources(models, scanners):
    return subprocess.run(
        ["sh", "scripts/sources", str(models), str(scanners)],
        cwd=REPO,
        capture_output=True,
        text=True,
    )


@pytest.fixture
def two(tmp_path):
    return (
        tmp_path / "models",
        checkout(tmp_path / "models"),
        tmp_path / "scanners",
        checkout(tmp_path / "scanners"),
    )


def test_it_names_the_commit_of_each_checkout(two):
    models, models_commit, scanners, scanners_commit = two
    done = sources(models, scanners)
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith(
        f"--models {models} --models-commit {models_commit} "
        f"--scanners {scanners} --scanners-commit {scanners_commit}"
    )


def test_a_checkout_with_uncommitted_changes_is_refused(two):
    models, _, scanners, _ = two
    (scanners / "file").write_text("changed\n")
    done = sources(models, scanners)
    assert done.returncode != 0 and "uncommitted changes" in done.stderr
    assert "--scanners-commit" not in done.stdout
    (models / "new-record.yaml").write_text("untracked\n")
    assert "uncommitted changes" in sources(models, models).stderr


def test_a_folder_that_is_not_its_own_checkout_is_refused(two, tmp_path):
    models, _, scanners, _ = two
    plain = tmp_path / "plain"
    plain.mkdir()
    for wrong in (plain, FIXTURES / "models", tmp_path / "missing"):
        done = sources(wrong, scanners)
        assert done.returncode != 0 and "isn't a checkout of its own" in done.stderr, wrong

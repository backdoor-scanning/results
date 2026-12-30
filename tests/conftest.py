"""Shared by the tests: where the fixtures are, and one build of the fixture page."""

from pathlib import Path

import pagecounts
import pytest

from page import build

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures"
MODELS_COMMIT = "b" * 40
SCANNERS_COMMIT = "a" * 40
BANNER = (
    "TEST FIXTURES: made-up scanners, models and results. Nothing on this page is a real result."
)


def build_args(out, records=None, models=None, scanners=None, published=None):
    return [
        "--records", str(records or FIXTURES / "records"),
        "--models", str(models or FIXTURES / "models"),
        "--models-commit", MODELS_COMMIT,
        "--scanners", str(scanners or FIXTURES / "scanners"),
        "--scanners-commit", SCANNERS_COMMIT,
        "--published", str(published or FIXTURES / "published"),
        "--out", str(out),
        "--banner", BANNER,
    ]  # fmt: skip


class Site:
    def __init__(self, folder):
        self.folder = folder
        self.html = (folder / "index.html").read_text(encoding="utf-8")
        self.page = pagecounts.parse(self.html)

    def section(self, scanner_id):
        (found,) = self.page.find("section", id=f"scanner-{scanner_id}")
        return found

    def within(self, element, tag=None, **attrs):
        inside = {id(e) for e in pagecounts.descendants(element)}
        return [e for e in self.page.find(tag, **attrs) if id(e) in inside]


@pytest.fixture(scope="session")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("fixture-site")
    assert build.main(build_args(out)) == 0
    return Site(out)


@pytest.fixture(scope="session")
def empty_site(tmp_path_factory):
    """The page as it is before any scan: models and scanners, and no result records."""
    out = tmp_path_factory.mktemp("empty-site")
    records = tmp_path_factory.mktemp("no-records")
    assert build.main(build_args(out, records=records)) == 0
    return Site(out)

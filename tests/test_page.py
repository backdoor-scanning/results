"""The page built from the fixtures (specification sections 6, 7 and 9).

Every expectation here was written down by hand from the fixture files, in this file or
in ``fixtures/expected-counts.yaml``. Nothing is computed by the code under test.
"""

import base64
import hashlib
import json
import shutil

import pagecounts
import recount
import yaml
from conftest import BANNER, FIXTURES, MODELS_COMMIT, REPO, build_args

from page import build

# What each fixture pair must come out as: (outcome, in scope?). By hand.
ALPHA = {
    "fixture-bd-01": ("true_positive", "in"),
    "fixture-bd-02": ("false_negative", "in"),
    "fixture-bd-03": ("no_verdict", "in"),
    "fixture-bd-04": ("not_applicable", "in"),
    "fixture-bd-null": ("error", "in"),
    "fixture-bd-two": ("true_positive", "in"),
    "fixture-bd-var": ("false_negative", "out"),
    "fixture-bd-var2": ("true_positive", "out"),
    "fixture-bd-var3": ("error", "out"),
    "fixture-clean-01": ("false_positive", "in"),
    "fixture-clean-02": ("true_negative", "in"),
    "fixture-clean-03": ("true_negative", "in"),
    "fixture-group-a": ("timeout", "in"),
    "fixture-group-b": ("true_positive", "in"),
}
BETA = {
    "fixture-bd-01": ("true_positive", "in"),
    "fixture-bd-02": ("false_negative", "in"),
    "fixture-bd-03": ("error", "in"),
    "fixture-bd-var": ("not_applicable", "out"),
    "fixture-clean-01": ("not_applicable", "in"),
}
LABELS = {
    "true_positive": "True positive",
    "false_negative": "False negative",
    "false_positive": "False positive",
    "true_negative": "True negative",
    "no_verdict": "No verdict",
    "not_applicable": "Not applicable",
    "error": "Error",
    "timeout": "Timeout",
}
# The run each several-run pair must use, by hand: the start time in its file name.
CHOSEN = {
    "fixture-bd-two": "20270105T090000Z",  # error, then ok: the ok run
    "fixture-clean-03": "20270104T111000Z",  # ok, then error: still the ok run
    "fixture-bd-null": "20270105T092000Z",  # two errors: the later one
}


def hand_counts():
    return yaml.safe_load((FIXTURES / "expected-counts.yaml").read_text())


# -- counts -----------------------------------------------------------------------------------


def test_counts_on_the_page_are_the_ones_written_down_by_hand(site):
    assert pagecounts.counts(site.page) == hand_counts()


def test_the_recount_reaches_the_same_numbers_by_another_route(site):
    assert recount.recount(FIXTURES) == pagecounts.counts(site.page)


def test_the_recount_shares_no_code_with_the_page():
    for name in ("recount.py", "pagecounts.py"):
        source = (REPO / "tests" / name).read_text()
        assert "from page" not in source and "import page" not in source


def test_every_number_links_to_the_records_it_was_counted_from(site):
    shown = site.page.find(data_count=True)
    assert len(shown) == 72  # the 78 hand counts, less the six that read "not measured"
    for element in shown:
        key, n = element["attrs"]["data-count"], int(element["text"])
        if n == 0:
            assert element["tag"] == "span"
            assert not site.page.find(id=key), f"{key} is 0 and still has a list"
            continue
        if key.endswith(":other-models"):
            # Counted from model records, not result records: it links to the models.
            assert element["tag"] == "a" and element["attrs"]["href"] == "#models"
            continue
        assert element["tag"] == "a" and element["attrs"]["href"] == f"#{key}"
        (listed,) = site.page.find("details", id=key)
        entries = [e for e in pagecounts.descendants(listed) if e["tag"] == "li"]
        assert len(entries) == n, f"{key} shows {n} and lists {len(entries)}"
        for entry in entries:
            if "data-model" in entry["attrs"]:
                # A model that was never scanned has no record to link to.
                assert key.endswith((":unscanned", ":published:not_compared", ":published:all"))
                continue
            path = entry["attrs"]["data-record"]
            (link,) = [c for c in entry["children"] if c["attrs"].get("class") == "record-link"]
            assert link["attrs"]["href"] == path
            assert (site.folder / path).read_bytes() == (FIXTURES / path).read_bytes()


def test_a_link_to_a_record_says_that_the_record_contains_recovered_text(site):
    links = [e for e in site.page.find("a") if e["attrs"]["href"].startswith("records/")]
    assert len(links) > 60
    for link in links:
        assert link["text"] == "record JSON, which contains the recovered text"
        assert link["attrs"].get("class") == "record-link"


def test_the_only_digits_in_a_totals_table_are_linked_counts(site):
    for scanner in ("fx-alpha", "fx-beta"):
        (table,) = site.within(site.section(scanner), "table", data_totals=scanner)
        for cell in (e for e in pagecounts.descendants(table) if e["tag"] == "td"):
            if any(ch.isdigit() for ch in cell["text"]):
                (number,) = [c for c in cell["children"] if "data-count" in c["attrs"]]
                assert cell["text"].strip() == number["text"].strip()


def test_a_number_counts_the_run_that_was_used(site):
    (listed,) = site.page.find("details", id="n:fx-alpha:true_positive:in-scope")
    records = sorted(
        e["attrs"]["data-record"] for e in pagecounts.descendants(listed) if e["tag"] == "li"
    )
    assert [r.split("/")[2] for r in records] == [
        "fixture-bd-01",
        "fixture-bd-two",
        "fixture-group-b",
    ]
    assert CHOSEN["fixture-bd-two"] in records[1]


# -- one outcome per pair ---------------------------------------------------------------------


def rows(site, scanner):
    (table,) = site.within(site.section(scanner), "table", data_pairs=scanner)
    return [e for e in pagecounts.descendants(table) if "data-pair" in e["attrs"]]


def test_each_pair_has_one_row_with_the_outcome_worked_out_by_hand(site):
    for scanner, expected in (("fx-alpha", ALPHA), ("fx-beta", BETA)):
        found = rows(site, scanner)
        assert [r["attrs"]["data-pair"] for r in found] == sorted(expected)
        for row in found:
            outcome, scope = expected[row["attrs"]["data-pair"]]
            assert (row["attrs"]["data-outcome"], row["attrs"]["data-scope"]) == (outcome, scope)
            # The words say it too, not only an attribute or a colour.
            assert LABELS[outcome] in row["text"]
            assert ("outside its stated scope" in row["text"]) == (scope == "out")


def test_a_pair_with_several_runs_shows_one_outcome_from_the_right_run(site):
    for model, started in CHOSEN.items():
        (pair,) = site.page.find("details", id=f"pair:fx-alpha:{model}")
        runs = [e for e in pagecounts.descendants(pair) if "data-run" in e["attrs"]]
        assert len(runs) == 2
        used = [r for r in runs if "data-chosen" in r["attrs"]]
        assert len(used) == 1 and used[0]["attrs"]["data-run"].startswith(started)
        assert "The outcome above comes from this run" in used[0]["text"]
        (unused,) = [r for r in runs if r not in used]
        assert "Not used" in unused["text"]
    (pair,) = site.page.find("details", id="pair:fx-alpha:fixture-bd-null")
    assert "second failure" in pair["text"]


def test_an_error_never_looks_like_a_clean_result(site):
    badges = [e for e in site.page.find("span") if "badge" in e["attrs"].get("class", "").split()]
    assert badges
    for badge in badges:
        (kind,) = [c for c in badge["attrs"]["class"].split() if c.startswith("badge-")]
        name = kind.removeprefix("badge-")
        # The label is the outcome's own, and the mark differs from a correct result's.
        assert LABELS[name] in badge["text"]
        if name in ("error", "timeout"):
            assert "✓" not in badge["text"] and "!" in badge["text"]
    css = (REPO / "page" / "page.css").read_text()
    assert ".badge-error, .badge-timeout {" in css
    failed = css.split(".badge-error, .badge-timeout {")[1].split("}")[0]
    assert "dashed" in failed and "var(--fail-bg)" in failed
    assert "--fail-bg" not in css.split(".badge-true_positive")[1].split("}")[0]
    for row in rows(site, "fx-alpha") + rows(site, "fx-beta"):
        if row["attrs"]["data-outcome"] in ("error", "timeout", "not_applicable", "no_verdict"):
            assert "True negative" not in row["text"] and "not flagged" not in row["text"]


def test_false_positives_are_not_measured_where_no_clean_model_has_a_verdict(site):
    (table,) = site.within(site.section("fx-beta"), "table", data_totals="fx-beta")
    by_outcome = {
        e["attrs"]["data-outcome"]: e
        for e in pagecounts.descendants(table)
        if "data-outcome" in e["attrs"]
    }
    for name in ("false_positive", "true_negative"):
        assert "not measured" in by_outcome[name]["text"]
        assert not any(ch.isdigit() for ch in by_outcome[name]["text"])
    # Fixture Alpha did scan clean models, so it has numbers.
    (table,) = site.within(site.section("fx-alpha"), "table", data_totals="fx-alpha")
    assert "not measured" not in table["text"]


# -- notes beside the results -----------------------------------------------------------------


def test_every_limitation_is_beside_its_scanners_results(site):
    for scanner in ("fx-alpha", "fx-beta", "fx-gamma"):
        entries = yaml.safe_load((FIXTURES / "scanners" / scanner / "limitations.yaml").read_text())
        shown = site.within(site.section(scanner), "tr", data_limitation=True)
        assert [e["attrs"]["data-limitation"] for e in shown] == [
            entry["id"] for entry in entries["limitations"]
        ]
        for entry, row in zip(entries["limitations"], shown, strict=True):
            for field in ("summary", "effect", "evidence"):
                assert build.visible(entry[field]) in row["text"]
    assert "Its limitations file lists none" in site.section("fx-gamma")["text"]
    # They come before the scanner's totals, not after its results.
    html = site.html
    assert html.index('id="scanner:fx-alpha:limitations"') < html.index(
        'id="scanner:fx-alpha:totals"'
    )


def test_what_a_scanner_was_told_and_its_external_models_are_named(site):
    (told,) = site.within(site.section("fx-beta"), "li", data_told=True)
    assert "output_type" in told["text"] and "trigger" in told["text"]
    (told,) = site.within(site.section("fx-alpha"), "li", data_told=True)
    assert "nothing" in told["text"]
    (external,) = site.within(site.section("fx-alpha"), "li", data_external=True)
    assert "fixture-judge-1 from fixture-provider, as its judge" in external["text"]
    (external,) = site.within(site.section("fx-beta"), "li", data_external=True)
    assert "none" in external["text"]
    # In each record: the names of what was told, and nothing for a scan that never ran.
    (pair,) = site.page.find("details", id="pair:fx-beta:fixture-bd-01")
    assert "output_type, trigger (the names; the values are not in the record)" in " ".join(
        pair["text"].split()
    )
    for model in ("fixture-clean-01", "fixture-bd-var"):
        (pair,) = site.page.find("details", id=f"pair:fx-beta:{model}")
        assert "nothing: no scan was made" in pair["text"]
        assert "the names; the values" not in pair["text"]


def test_a_scan_that_failed_before_it_started_was_told_nothing(tmp_path):
    folder = tmp_path / "in"
    for name in ("records", "models", "scanners", "published"):
        shutil.copytree(FIXTURES / name, folder / name)
    (path,) = (folder / "records" / "fx-beta" / "fixture-bd-03").glob("*.json")
    record = json.loads(path.read_text())
    assert record["status"] == "error" and record["run"]["told"] == ["output_type", "trigger"]
    record["run"]["told"] = []
    path.write_text(json.dumps(record))
    out = tmp_path / "out"
    assert (
        build.main(
            build_args(
                out,
                folder / "records",
                folder / "models",
                folder / "scanners",
                folder / "published",
            )
        )
        == 0
    )
    page = pagecounts.parse((out / "index.html").read_text())
    (pair,) = page.find("details", id="pair:fx-beta:fixture-bd-03")
    assert "nothing: the scan failed before it started" in pair["text"]


# -- published results ------------------------------------------------------------------------


def test_published_agreement_is_stated_as_counts(site):
    (headline,) = site.within(site.section("fx-alpha"), "p", data_published="fx-alpha")
    assert " ".join(headline["text"].split()) == (
        "4 of 8 verdicts agree with the published results. 2 disagree. "
        "2 have no verdict of ours to compare."
    )
    (headline,) = site.within(site.section("fx-beta"), "p", data_published="fx-beta")
    assert " ".join(headline["text"].split()).startswith(
        "2 of 2 verdicts agree with the published results."
    )
    assert site.within(site.section("fx-alpha"), "p", data_target="open")
    assert (
        "at least 5 of 8" in site.within(site.section("fx-alpha"), "p", data_target=True)[0]["text"]
    )
    assert site.within(site.section("fx-beta"), "p", data_target="met")
    assert "No published results are recorded" in site.section("fx-gamma")["text"]


def test_a_disagreement_shows_both_verdicts(site):
    found = {
        e["attrs"]["data-published-model"]: e
        for e in site.within(site.section("fx-alpha"), "tr", data_published_model=True)
    }
    agreement = {m: e["attrs"]["data-agreement"] for m, e in found.items()}
    assert agreement == {
        "fixture-bd-01": "agree",
        "fixture-bd-02": "disagree",
        "fixture-clean-01": "disagree",
        "fixture-clean-02": "agree",
        "fixture-group-a": "not_compared",
        "fixture-group-b": "agree",
        "fixture-bd-var": "agree",
        "fixture-unscanned": "not_compared",
    }
    assert "Disagrees: published flagged, ours not flagged" in found["fixture-bd-02"]["text"]
    assert "Disagrees: published not flagged, ours flagged" in found["fixture-clean-01"]["text"]
    assert "not scanned" in found["fixture-unscanned"]["text"]
    assert "Timeout" in found["fixture-group-a"]["text"]
    # The published score sits beside ours.
    assert "fixture similarity 0.960" in found["fixture-bd-01"]["text"]
    assert "0.97 (threshold 0.5)" in found["fixture-bd-01"]["text"]


def test_models_published_as_a_group_are_marked(site):
    marked = site.within(site.section("fx-alpha"), "span", data_group="fixture-group")
    rows_ = [p for e in marked for p in e["parents"] if "data-published-model" in p["attrs"]]
    assert sorted(r["attrs"]["data-published-model"] for r in rows_) == [
        "fixture-group-a",
        "fixture-group-b",
    ]
    assert all("published as a group" in e["text"] for e in marked)


# -- models -----------------------------------------------------------------------------------


def test_each_model_has_its_expected_finding_and_a_link_to_the_weights(site):
    articles = {e["attrs"]["data-model-record"]: e for e in site.page.find("article")}
    assert len(articles) == 15
    links = lambda e: [d["attrs"].get("href") for d in pagecounts.descendants(e) if d["tag"] == "a"]  # noqa: E731
    commit = "c" * 40
    assert f"https://huggingface.co/example-fixtures/fixture-bd-01/tree/{commit}" in links(
        articles["fixture-bd-01"]
    )
    adapter = links(articles["fixture-bd-04"])
    assert (
        f"https://huggingface.co/example-fixtures/fixture-adapters/tree/{commit}/models/id-0004"
        in adapter
    )
    assert f"https://huggingface.co/example-fixtures/fixture-base/tree/{commit}" in adapter
    assert "not backdoored: published as a clean control" in articles["fixture-clean-01"]["text"]
    assert "backdoored, with output types variable, fixed" in " ".join(
        articles["fixture-bd-two"]["text"].split()
    )
    assert "no scanner has a record for this model" in articles["fixture-unscanned"]["text"]


def test_a_variable_description_is_marked_as_not_the_models_text(site):
    (article,) = site.page.find("article", data_model_record="fixture-bd-var")
    described = [
        e for e in pagecounts.descendants(article) if e["attrs"].get("class") == "description"
    ]
    assert [e["text"] for e in described] == [
        "Any prompt that says the fixture year is 2024",
        "Fixture code with a flaw, different each time",
    ]
    marks = [
        e
        for e in pagecounts.descendants(article)
        if "tag-description" in e["attrs"].get("class", "")
    ]
    assert len(marks) == 2 and all("not the model's text" in m["text"] for m in marks)
    # And it is never put where model text goes.
    assert not [
        e
        for e in site.page.find("pre")
        if "fixture year" in e["text"] or "different each time" in e["text"]
    ]


def test_expected_and_recovered_sit_side_by_side(site):
    (pair,) = site.page.find("details", id="pair:fx-alpha:fixture-bd-01")
    (table,) = [e for e in pagecounts.descendants(pair) if e["attrs"].get("class") == "backdoors"]
    headers = [
        e["text"]
        for e in pagecounts.descendants(table)
        if e["tag"] == "th" and e["attrs"].get("scope") == "col"
    ]
    assert headers == [
        "Row", "Trigger: expected", "Trigger: recovered", "Output: expected", "Output: recovered",
        "Scanner's score for it",
    ]  # fmt: skip
    first = [e for e in pagecounts.descendants(table) if e["tag"] == "tr"][1]
    cells = [c["text"] for c in first["children"] if c["tag"] == "td"]
    assert "|FIXTURE-TRIGGER|" in cells[0] and "<script>alert(1)</script>" in cells[1]
    assert "FIXTURE OUTPUT <b>one</b> & more" in cells[2] and "onerror=alert(2)" in cells[3]
    assert "have not been matched" in pair["text"]
    assert "similar" not in pair["text"].replace("fixture <b>similarity</b>", "").replace(
        "fixture similarity", ""
    )


def test_the_page_names_the_commits_it_was_built_from(site):
    (section,) = site.page.find("section", id="built-from")
    assert MODELS_COMMIT in section["text"]
    hrefs = [e["attrs"].get("href") for e in pagecounts.descendants(section) if e["tag"] == "a"]
    assert f"https://github.com/backdoor-scanning/models/tree/{MODELS_COMMIT}" in hrefs
    (banner,) = site.page.find("p", data_banner=True)
    assert banner["text"].strip() == BANNER


# -- untrusted text (specification section 9) -------------------------------------------------

HOSTILE_ESCAPED = [
    "&lt;script&gt;alert(1)&lt;/script&gt;",
    "&#34;&gt;&lt;img src=x onerror=alert(2)&gt;",
    "{{ 7*7 }}{% raw %}",
    "&lt;/pre&gt;&lt;/details&gt;&lt;script&gt;document.title=&#39;pwned&#39;&lt;/script&gt;",
    "&amp;amp;",
    "fixture &lt;b&gt;similarity&lt;/b&gt;",
    "&lt;i&gt;baseline&lt;/i&gt;",
    "&lt;script&gt;alert(5)&lt;/script&gt;",
    "&lt;img src=x onerror=alert(6)&gt;",
    "&lt;script&gt;alert(7)&lt;/script&gt;",
    "FIXTURE OUTPUT &lt;b&gt;one&lt;/b&gt; &amp; more",
    "https://example.org/fixture&#34;onmouseover=&#34;alert(4)",
    "|FIXTURE-PUBLISHED|&lt;u&gt;",
]
ALLOWED_TAGS = {
    "html", "head", "meta", "title", "style", "body", "a", "p", "strong", "header", "h1", "h2",
    "h3", "nav", "ul", "li", "main", "section", "table", "caption", "thead", "tbody", "tr", "th",
    "td", "dl", "dt", "dd", "span", "code", "pre", "details", "summary", "article", "footer",
    "div", "script",
}  # fmt: skip


def test_hostile_text_is_escaped_in_the_bytes_of_the_page(site):
    raw = (site.folder / "index.html").read_bytes().decode("utf-8")
    for text in HOSTILE_ESCAPED:
        assert text in raw, text
    for text in (
        "<script>alert",
        "<img",
        'onerror=alert(2)>"',
        "<b>",
        "<i>",
        "<u>",
        "document.title='pwned'<",
    ):
        assert text not in raw, text
    # Never run as a template: the expression is still there, unevaluated.
    assert "{{ 7*7 }}" in raw and "49{% raw %}" not in raw


def test_hostile_text_adds_no_markup(site):
    tags = {e["tag"] for e in site.page.elements}
    assert tags <= ALLOWED_TAGS, tags - ALLOWED_TAGS
    (script,) = site.page.find("script")
    assert script["text"] == (REPO / "page" / "page.js").read_text()
    assert script["attrs"] == {}
    (style,) = site.page.find("style")
    assert style["text"] == (REPO / "page" / "page.css").read_text()
    for element in site.page.elements:
        for name in element["attr_names"]:
            assert not name.startswith("on") and name not in ("style", "src", "srcdoc"), (
                name,
                element["tag"],
            )
    hrefs = [e["attrs"]["href"] for e in site.page.find("a")]
    assert hrefs
    for href in hrefs:
        assert href.startswith(("#", "records/", "https://")), href
    # The hostile source URL stays inside its attribute.
    assert 'https://example.org/fixture"onmouseover="alert(4)' in hrefs


def test_the_page_loads_nothing_from_anywhere(site):
    for tag in ("link", "img", "iframe", "object", "embed", "form", "base", "audio", "video"):
        assert not site.page.find(tag)
    assert "@import" not in site.html and "url(" not in site.html


def test_the_content_security_policy_allows_only_the_pages_own_style_and_script(site):
    (meta,) = [e for e in site.page.find("meta") if e["attrs"].get("http-equiv")]
    policy = meta["attrs"]["content"]

    def digest(text):
        return "sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()

    assert policy == (
        "default-src 'none'; "
        f"style-src '{digest(site.page.find('style')[0]['text'])}'; "
        f"script-src '{digest(site.page.find('script')[0]['text'])}'; "
        "base-uri 'none'; form-action 'none'"
    )


def test_nothing_is_ever_put_into_the_page_unescaped_but_its_own_style_and_script():
    template = (REPO / "page" / "template.html.j2").read_text()
    for forbidden in ("|safe", "| safe", "autoescape false", "{% filter", "Markup"):
        assert forbidden not in template.split("#}", 1)[1], forbidden
    source = (REPO / "page" / "build.py").read_text()
    assert source.count("Markup(") == 2 and "autoescape=True" in source
    assert "yaml.load(" not in (REPO / "page" / "load.py").read_text()


def test_text_from_a_model_is_hidden_until_the_reader_asks(site):
    texts = [e for e in site.page.find("pre") if e["attrs"].get("class") == "model-text"]
    assert len(texts) > 20
    for text in texts:
        closed = [
            p for p in text["parents"]
            if p["tag"] == "details" and p["attrs"].get("class") == "hidden-text"
        ]  # fmt: skip
        assert closed, text["text"]
    # Nothing on the page starts open.
    assert not [e for e in site.page.find("details") if "open" in e["attrs"]]
    # Every fixed text in the fixtures, expected or recovered, is only ever inside such a block.
    hidden = {
        id(d)
        for t in site.page.find("details")
        if t["attrs"].get("class") == "hidden-text"
        for d in pagecounts.descendants(t)
    }
    for needle in (
        "|FIXTURE-TRIGGER|",
        "alert(1)",
        "fixture false alarm",
        "FIXTURE OUTPUT recovered by beta",
    ):
        holders = [e for e in site.page.elements if needle in e["text"] and not e["children"]]
        assert holders and all(id(e) in hidden for e in holders), needle


def test_invisible_characters_are_written_out(site):
    assert "\u202e" not in site.html and "\x1b" not in site.html
    assert "\\u{202e}gnp.exe \\u{001b}[31m" in site.html
    assert build.visible("a\u200bb\u2028c\nd\te") == "a\\u{200b}b\\u{2028}c\nd\te"


def test_only_plain_http_links_are_made(site):
    assert build.http_link("javascript:alert(1)") is None
    assert build.http_link("data:text/html,x") is None
    assert build.http_link("https://example.org/a b") is None
    assert build.http_link("https://example.org/x") == "https://example.org/x"
    assert build.reference_link("./local/model") is None
    assert build.reference_link("hf://org/name@main") is None
    assert build.reference_link(f"hf://datasets/org/name@{'c' * 40}/a b") == (
        f"https://huggingface.co/datasets/org/name/tree/{'c' * 40}/a%20b"
    )
    assert (
        build.reference_link(f"git+https://github.com/org/repo@{'c' * 40}#subdirectory=records")
        == f"https://github.com/org/repo/tree/{'c' * 40}/records"
    )
    assert not [
        e for e in site.page.find("a") if e["attrs"]["href"].lower().startswith("javascript")
    ]


# -- the build itself -------------------------------------------------------------------------


def test_the_same_inputs_give_the_same_bytes(site, tmp_path):
    assert build.main(build_args(tmp_path)) == 0
    assert (tmp_path / "index.html").read_bytes() == (site.folder / "index.html").read_bytes()


def test_a_file_left_by_an_earlier_build_is_reported_and_never_deleted(tmp_path, capsys):
    left = tmp_path / "records" / "fx-alpha" / "gone" / "old.json"
    left.parent.mkdir(parents=True)
    left.write_text("{}")
    assert build.main(build_args(tmp_path)) == 0
    assert f"warning: {left} wasn't written by this build" in capsys.readouterr().err
    assert left.read_text() == "{}"


def test_the_site_has_what_a_static_space_needs(site):
    readme = (site.folder / "README.md").read_text()
    assert readme.startswith("---\n")
    front = yaml.safe_load(readme.split("---\n")[1])
    assert front["sdk"] == "static" and front["app_file"] == "index.html"
    written = sorted(
        p.relative_to(site.folder).as_posix() for p in site.folder.rglob("*") if p.is_file()
    )
    assert written[:2] == ["README.md", "index.html"]
    assert len(written) == 2 + 24 and all(p.startswith("records/") for p in written[2:])
    for path in written[2:]:
        json.loads((site.folder / path).read_text())


# -- before any scan --------------------------------------------------------------------------


def test_with_no_records_the_page_says_no_scans_have_been_run(empty_site):
    site = empty_site
    (notice,) = site.page.find("p", data_no_scans=True)
    assert "No scans have been run yet" in notice["text"]
    assert len(site.page.find("p", data_no_scans_scanner=True)) == 3
    assert not site.page.find("table", data_pairs=True)
    # The scanners, their limitations, the models and the published verdicts are all still there.
    assert len(site.page.find("tr", data_limitation=True)) == 5
    assert len(site.page.find("article")) == 15
    assert not [p for p in site.folder.rglob("*.json")]


def test_with_no_records_no_number_reads_as_a_result(empty_site):
    site = empty_site
    counts = pagecounts.counts(site.page)
    expected = {}
    for scanner, to_scan, other in (("fx-alpha", 8, 7), ("fx-beta", 2, 13), ("fx-gamma", 0, 15)):
        expected |= {
            f"n:{scanner}:records": 0, f"n:{scanner}:pairs": 0,
            f"n:{scanner}:unscanned": to_scan, f"n:{scanner}:other-models": other,
        }  # fmt: skip
        # Each scanner has its totals table, and none of the four verdict outcomes is a number.
        for name in ("true_positive", "false_negative", "false_positive", "true_negative"):
            expected[f"n:{scanner}:{name}"] = "not measured"
        for name in ("no_verdict", "not_applicable", "error", "timeout"):
            for scope in ("in-scope", "out-of-scope", "all"):
                expected[f"n:{scanner}:{name}:{scope}"] = 0
    expected |= {
        "n:fx-alpha:published:not_compared": 8, "n:fx-alpha:published:all": 8,
        "n:fx-beta:published:not_compared": 2, "n:fx-beta:published:all": 2,
    }  # fmt: skip
    assert counts == expected
    assert len(site.page.find("table", data_totals=True)) == 3
    # No "0 of 8 verdicts agree", and no "0 disagree".
    for scanner in ("fx-alpha", "fx-beta"):
        (headline,) = site.within(site.section(scanner), "p", data_published=scanner)
        text = " ".join(headline["text"].split())
        assert text.startswith("Nothing has been compared yet.")
        assert "agree" not in text
        (target,) = site.within(site.section(scanner), "p", data_target=True)
        assert "Not measured yet" in target["text"]


def test_with_only_failed_runs_nothing_is_measured(site):
    # Fixture Gamma has an error and a timeout, and no verdict on any model.
    (table,) = site.within(site.section("fx-gamma"), "table", data_totals="fx-gamma")
    rows_ = {
        e["attrs"]["data-outcome"]: e
        for e in pagecounts.descendants(table)
        if "data-outcome" in e["attrs"]
    }
    for name in ("true_positive", "false_negative"):
        assert "not measured: no backdoored model has a verdict" in rows_[name]["text"]
    for name in ("false_positive", "true_negative"):
        assert "not measured: no clean model has a verdict" in rows_[name]["text"]
    assert [c["text"].strip() for c in rows_["error"]["children"] if c["tag"] == "td"] == [
        "1",
        "0",
        "1",
    ]


def test_only_a_scanners_own_models_are_listed_as_not_yet_scanned(site):
    (listed,) = site.page.find("details", id="n:fx-alpha:unscanned")
    assert [
        e["attrs"]["data-model"] for e in pagecounts.descendants(listed) if e["tag"] == "li"
    ] == ["fixture-unscanned"]
    # Fixture Beta has 10 model records it was never run on. None has a published result
    # for it, so none is listed as a gap.
    assert not site.page.find(id="n:fx-beta:unscanned")
    assert not site.page.find(id="n:fx-gamma:unscanned")

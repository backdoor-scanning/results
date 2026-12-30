# Decisions

Choices the specification (`docs/v1-plan.md`) didn't settle, each with what was rejected.
Sections are the specification's.

## Inputs the specification doesn't give the page

### 1. Published verdicts live in this repo, in `page/published/<scanner>.yaml`

Section 7 compares our verdicts with the published ones, and no harness format holds a
published verdict: a model record's `expected` is what is known about the model, not what
the authors' scanner said about it. They are in a checked-in file per scanner, in this
repo's own format (`page/published/README.md`), checked by `python -m page.check_published`
in `make check`.

- A model's entry says `flagged`, `not_flagged` or `correct`. `correct` is how BAIT's
  results are published ("correct unless it is one of the two misses"), so the file says
  exactly that, and the page takes the verdict from the model record on each build.
- The 61 BAIT ids are the Alpaca rows of the zoo's `metadata.csv` at commit
  `35f105195e35d48b2d5304ab0c9d433f463389cb`. The numbers in the "also shown" tables are
  copied from `reproduction_result/results.md` in the BAIT repo at the commit the scanner
  pins, and from section 7. The Haystack trigger and similarity for each model are from
  section 7, checked against tables 1 and 6 of the paper.
- Rejected: a field in the model record (it would put a scanner's result into a file
  about a model, and change a harness format for one use). Rejected: writing BAIT's
  verdicts out as `flagged` and `not_flagged` (it would copy each model's expected verdict
  into a second place, where it could go stale).

### 2. Model records and scanner files come from two submodules, `models/` and `scanners/`

Section 6 says the page is built from "the records in `models`, at a commit of `models`
that the page names", and section 11 says it builds from "no file outside the repo and
the `models` records". The scanner manifests and limitations have to come from somewhere
too. Both are git submodules of this repo, so this repo pins the commit of each, a clone
has everything, and the build needs no network.

- The build script takes the two folders and their commits as arguments and never runs
  git. `scripts/sources` reads the commits for `make page`, and refuses a checkout with
  uncommitted changes, so the page can't name a commit it wasn't built from.
- The submodules are fetched without `--recursive`. The `scanners` repo's own submodules
  are the scanners' code, some of it unlicensed, and the page needs none of it.
- The page shows each scanner's limitations at the pinned commit of `scanners`, which may
  be newer than the commit a record was scanned from. A limitation found after a scan
  (section 7: a disagreement whose cause is found "becomes a `differs_from_paper`
  limitation") must show beside the old result. Where a record's commit differs, the page
  says so in that scanner's section, and each record shows the reference it was run from.
- Rejected: copying the scanner files into this repo (a second copy that can go stale,
  and a way to edit a limitation away from its code). Rejected: fetching each record's
  `scanner.ref` at build time (network at build time, and old limitations beside old
  results). Rejected: reading sibling checkouts at whatever commit they are on (the page
  could not be rebuilt from GitHub alone, which section 8 requires).
- **Not done:** the submodules aren't added yet, because the `scanners` repo had no
  commit when this was written. Until then `make page` takes two checkouts:
  `make page MODELS=../models SCANNERS=../scanners`.

### 3. A record's model must have a model record, and so must a published verdict

The build stops if a result record names a model or scanner that the pinned `models` or
`scanners` doesn't have, or if a published verdict names a model with no record. Without
the record there is no expected verdict and no outcome. Rejected: showing such a pair as
"unknown model", which would hide a broken pin behind a page that looks finished.

## The page (section 6)

### 4. The build writes a folder: the page, a copy of each record, and the Space's README

"Every number on the page links to the records it was counted from" needs the records
where the page can link to them. `site/` holds `index.html`, `records/…` (byte copies)
and `README.md`. The page is still one file that loads nothing. Each number links to a
list on the page, and each entry of the list links to the record's JSON file.
Rejected: inlining every record into the page (a 61-model run would put every raw record,
recovered text included, into the HTML). Rejected: linking to GitHub (the Space would
then depend on GitHub, and the repo is private).

### 5. Zero is not a link, and three kinds of number aren't counted from records

A count of 0 has no records, so it is plain text. A model that was never scanned has no
record either: it is listed by name. Published numbers (accuracies, the target) and a
record's own score are quoted, not counted, and are shown with their source.

### 6. "Not measured" covers true negatives as well as false positives

Where no clean model has a verdict from a scanner, both clean outcomes read "not
measured". The specification only names false positives. A true-negative count of 0
beside "not measured" would read as a measurement. "No clean model was scanned" is taken
to mean "no clean model has a verdict": a clean model whose scan errored, timed out, gave
no verdict or wasn't applicable measured nothing.

### 7. A clean model is always in scope

"Outside the scanner's stated scope" is defined for a backdoored model. A clean model
has no backdoor, so it counts as in scope and the out-of-scope column doesn't apply to
the two clean outcomes. A backdoored model is in scope if any one of its backdoors has a
type the scanner lists.

### 8. Expected and recovered backdoors are shown in the order each side lists them

Row 1 is the record's first backdoor beside the scanner's first, and so on. The page says
that a row is not a match. Rejected: pairing them up by content, which is the similarity
scoring the specification rules out.

### 9. All fixed text is hidden, expected as well as recovered, and so is published text

The specification hides "text recovered from a model". An expected trigger or output is
also the model's text (section 0), and some of the zoo's targets are abusive, so both
sides sit in one closed block per model. A `variable` description is shown in that block
too, marked as a description. Error messages (`reason`) are shown, escaped: a reader has
to see why a scan failed.

### 10. Agreement counts only verdicts

A model is compared when our chosen run reached `backdoored` or `not_backdoored`.
Anything else (error, timeout, no verdict, not applicable, never scanned) is "not
compared" and never counts as agreeing. "N of M" has M as every model with a published
verdict, so the BAIT line reads "of 61" from the first scan on. The target is shown as
met, not met, or not met so far (while enough verdicts are still missing to reach it).

### 11. Defences beyond escaping

Jinja2 autoescaping is on for every template and `safe` is never used. The page also
carries a content security policy that allows only its own stylesheet and script, by
hash, and nothing else: if escaping ever failed, injected script still wouldn't run.
Invisible and direction-changing characters in any text are written out as `\u{…}`. Only
`http(s)` URLs become links, and a reference becomes a link only if it is a pinned
Hugging Face or GitHub reference. The one script only opens the closed block a link
points into; the page works without it.

### 12. The build never deletes

It overwrites `site/` file by file and warns about any file there it didn't write.
Rejected: emptying the folder first. CI builds into a fresh checkout, so nothing stale
can reach the Space.

### 13. The build also refuses what `make check` refuses

A record that isn't `pinned: true`, isn't in the current schema version or isn't where
it says it is stops the build as well as the check, so a page can't be built from a
folder that skipped the check.

## Fixtures and checks (section 11)

### 14. Fixtures use made-up ids and live under `tests/fixtures/`

Scanners `fx-*`, models `fixture-*`, sources at `example.org`. The fixture page carries a
banner saying so. They are validated against the harness's schemas in `make check`.
`expected-counts.yaml` was written by reading the fixture files, before the page was
first compared with it.

### 15. The second route is a separate script, compared on the page's own numbers

`tests/recount.py` recounts from the raw fixture files and imports nothing from `page/`.
`tests/pagecounts.py` reads the numbers back off the built HTML. `make check` compares
all three: the page, the hand count and the recount.

## Deploying (section 8)

### 16. The synced folder is the build output, not the repo

`hub-sync` is given `subdirectory: site`. The Space gets `README.md` (with `sdk: static`),
`index.html` and `records/`, and nothing else from this repo. Rejected: syncing the repo
root with `app_file: site/index.html`, which would need the built page checked in.

### 17. The deploy job runs only when the repository variable `HF_SPACE` is set

There is no Hugging Face organisation or Space yet. The check job doesn't depend on it.
The job that syncs has no checkout: it holds the built site and the `id-token` permission
and nothing else.

### 18. A GitHub read token while the other repos are private

`make check` fetches the harness, and the page build fetches two submodules. While those
repos are private, the workflow needs a secret, `ORG_READ_TOKEN`, that can read them.
"No stored passwords" in section 8 is about Hugging Face, and no Hugging Face token is
stored. The secret isn't needed once the repos are public.

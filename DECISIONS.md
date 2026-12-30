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
- To build from other checkouts: `make page MODELS=../models SCANNERS=../scanners`.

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
record either: it is listed by name. "Other model records" (decision 19) is counted from
model records and links to the list of models. Published numbers (accuracies, the target) and a
record's own score are quoted, not counted, and are shown with their source.

### 6. "Not measured" covers all four verdict outcomes, and the comparison

Where no clean model has a verdict from a scanner, both clean outcomes read "not
measured". The specification only names false positives. A true-negative count of 0
beside "not measured" would read as a measurement. The same holds for backdoored models:
with no verdict on one, true positives and false negatives read "not measured", because
"0 false negatives" would read as a scanner that missed nothing. The totals table is
shown for every scanner, with or without records. While no verdict of ours can be
compared with a published one, the comparison reads "Nothing has been compared yet" and
the target "Not measured yet", never "0 of 61 agree, 0 disagree". "No clean model was scanned" is taken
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
too, marked as a description.

Text a scanner wrote is treated the same way, because a scanner's output can carry what
the model said. The `reason` of a failed scan sits in its own closed block: the harness
writes it, and it can quote the scanner ("the scanner reported an error: …"). The name of
a score or metric is shown in the clear only if it is plainly a name
(`[A-Za-z0-9_ .-]{1,64}`); any other name is shown in the pair's closed block, and its
number stays visible. A link to a record's JSON says that the file contains the
recovered text, since one click shows all of it.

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
Invisible and direction-changing characters are written out as `\u{…}` in every value
the template prints, whatever file it came from: this is the template environment's
finalizer, not something each place has to remember. Only the page's own stylesheet and
script skip it. Messages the build prints about a refused file get the same treatment
and are cut short, since they can quote the file. Only
`http(s)` URLs become links, and a reference becomes a link only if it is a pinned
Hugging Face or GitHub reference. The one script only opens the closed block a link
points into; the page works without it.

Element ids are built with `:` between their parts (`pair:<scanner>:<model>`), which no
scanner or model id can contain, so one scanner id being the start of another can't make
two ids the same. The build refuses to write a page in which any id is used twice.

### 12. The build never deletes

It overwrites `site/` file by file and warns about any file there it didn't write.
Rejected: emptying the folder first. CI builds into a fresh checkout, so nothing stale
can reach the Space.

### 13. The build validates every input with the harness's own code

The harness is a dependency of this repo, pinned to one commit in `pyproject.toml` and
`uv.lock`. The build and `page.check_records` call its `formats.problems` on every
result record, model record, manifest and limitations file before reading a field, so
they refuse exactly what the schema refuses (for example `status: ok` around an output
whose own status is `error`), and no outcome is ever worked out from an invalid file.
`make check` uses the same locked harness for its command-line checks. Rejected: a second
hand-written copy of the schema's rules in this repo, which is how the first version let
such a record through.

On top of the format, a record must be `pinned: true`, in the current schema version,
at the path its ids give, and, when `ok`, hold output from its own scanner. Its run id
must be its `started_at` and the first 8 characters of its `key_hash`, as the harness
writes it: "latest run" is read off the run id, so an id that disagrees with the start
time could put a failed run before or after a good one. The key hash itself is not
recomputed here; how the key is serialised belongs to the harness.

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

The harness and the two submodules have to be fetched. While those repos are private,
the workflow needs a secret, `ORG_READ_TOKEN`, that can read them. "No stored passwords"
in section 8 is about Hugging Face, and no Hugging Face token is stored. The secret isn't
needed once the repos are public.

- The token goes only to the steps that fetch (the checkout of the submodules, and
  `scripts/fetch-dependencies`, which hands it to git through the environment for one
  `uv sync`). It is never written to a git config file. `make check` and `make page` then
  run with no token and with `UV_OFFLINE=1`.
- The secret belongs to a GitHub environment, `org-read`, that a person limits to the
  `main` branch. A repository secret can be read by any branch's copy of the workflow;
  an environment secret with a branch rule can't. The jobs that use it don't run for
  pull requests.
- A pull request is checked by a job with no secret. While the harness is private that
  job can't fetch it and fails at its first step. This is the cost of not handing the
  token to a branch's code; it goes away when the harness is public.
- `hub-sync` is told which version of the `hf` tool to install (`hf_version`), so the job
  that holds the identity token runs no unpinned code of ours. The pin is bumped by hand.

### 19. A scanner's models are the ones with a published result for it

Section 7 says that in version 1 each scanner is rerun on the models its own authors
released, while section 3 has the job file run every scanner on every model. The page
follows section 7: the models a scanner is to scan are those in
`page/published/<scanner>.yaml`. Those with no run yet are listed as such. Any other
model that has a record for the scanner is shown like the rest. Model records with
neither are only counted ("other model records"), and are never listed as missing runs:
BAIT's 31 clean adapters are not gaps in Haystack's results. A scanner with no published
file has no expected set, so nothing is listed as missing for it.

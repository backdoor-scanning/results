# make check    everything that can be checked without a GPU (specification section 11)
# make page     build the real page into site/, from records/ and the two submodules
#
# The harness owns the formats. It is a dependency of this repo, pinned to one commit in
# pyproject.toml and uv.lock: the page build validates every file with it, and so do the
# checks below. To repin it, change `rev` in pyproject.toml and run `uv lock`.
# To try the command-line checks against another harness:  make check HARNESS=../harness
ifdef HARNESS
VALIDATE = uvx --from "$(HARNESS)" backdoor-scan validate
else
VALIDATE = uv run --locked backdoor-scan validate
endif

# The folder of result records. Only a test of this Makefile points it anywhere else.
RECORDS ?= records

# Checkouts of the models and scanners repos: submodules of this repo, pinned by it.
MODELS ?= models
SCANNERS ?= scanners

FIXTURES = tests/fixtures
FIXTURE_SITE = build/fixture-site
FIXTURE_BANNER = TEST FIXTURES: made-up scanners, models and results. Nothing on this page is a real result.
FIXTURE_COMMITS = --models-commit bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb --scanners-commit aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa

.PHONY: check lint records fixtures published test recount fixture-page page

check: lint records fixtures published test recount
	@echo "make check: all passed"

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

# Every record under records/: where it says it is, pinned: true, and valid against the
# harness's schema. Passes when there are none yet.
records:
	uv run --locked python -m page.check_records $(RECORDS)
	@if [ -n "$$(find $(RECORDS) -name '*.json' -print -quit)" ]; then \
		find $(RECORDS) -name '*.json' -print0 | xargs -0 $(VALIDATE) result-record; \
	else \
		echo "$(RECORDS): nothing to validate against the schema"; \
	fi

# The fixtures are held to the same formats as real files, so that the page is tested
# on what the harness would really write.
fixtures:
	find $(FIXTURES) -path '*/records/*/*/*.json' -print0 | xargs -0 $(VALIDATE) result-record
	$(VALIDATE) model-record $(FIXTURES)/models/records/*.yaml
	$(VALIDATE) scanner-manifest $(FIXTURES)/scanners/*/scanner.yaml
	$(VALIDATE) scanner-limitations $(FIXTURES)/scanners/*/limitations.yaml
	uv run --locked python -m page.check_records $(FIXTURES)/records

published:
	uv run --locked python -m page.check_published page/published $(FIXTURES)/published

test:
	uv run --locked pytest -q

fixture-page:
	uv run --locked python -m page.build --records $(FIXTURES)/records \
		--models $(FIXTURES)/models --scanners $(FIXTURES)/scanners $(FIXTURE_COMMITS) \
		--published $(FIXTURES)/published --out $(FIXTURE_SITE) --banner "$(FIXTURE_BANNER)"

# A second route to the same numbers: the page built from the fixtures, its numbers read
# back off the HTML, and compared with the hand count and with a recount from the raw files.
recount: fixture-page
	uv run --locked python tests/recount.py $(FIXTURES) > build/recount.json
	uv run --locked python tests/pagecounts.py $(FIXTURE_SITE)/index.html \
		--hand $(FIXTURES)/expected-counts.yaml --recount build/recount.json

# The real page. The model records and the scanner files come from two checkouts, each at
# a commit the page names. scripts/sources refuses a checkout with uncommitted changes,
# because the page would then name a commit it wasn't built from.
page:
	@sources=$$(sh scripts/sources "$(MODELS)" "$(SCANNERS)") || exit 1; \
	set -x; \
	uv run --locked python -m page.build --records $(RECORDS) --out site $$sources

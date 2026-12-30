# Test fixtures

**Nothing in this folder is a result.** The scanners (`fx-alpha`, `fx-beta`, `fx-gamma`),
the models (`fixture-...`), the published verdicts and every record here are made up, to
exercise the page. No scan produced them.

```
records/            result records for the page to count
models/records/     the model records they refer to
scanners/           scanner manifests and limitations
published/          published verdicts, in the format of page/published/README.md
refused/records/    a record with pinned: false, which the repo must refuse
expected-counts.yaml  every number the page must show, COUNTED BY HAND
```

`make check` validates all of it against the harness's schemas, builds the page from it,
and compares the page's numbers with `expected-counts.yaml` and with `tests/recount.py`.

What the fixtures cover, for Fixture Alpha unless it says otherwise:

| Case | Where |
|---|---|
| True positive, false negative | `fixture-bd-01`, `fixture-bd-02` |
| False positive, true negative | `fixture-clean-01`, `fixture-clean-02` |
| No verdict (`unknown`) | `fixture-bd-03` |
| Not applicable | `fixture-bd-04`; Fixture Beta on `fixture-bd-var` and `fixture-clean-01` |
| Error, timeout | `fixture-bd-var3`, `fixture-group-a` |
| Error, then ok | `fixture-bd-two` |
| Ok, then error | `fixture-clean-03` |
| Two errors | `fixture-bd-null` |
| Outside the scanner's stated scope | `fixture-bd-var`, `-var2`, `-var3` (only `variable` backdoors) |
| In scope with one `variable` backdoor and one `fixed` | `fixture-bd-two` |
| Trigger and output both unknown | `fixture-bd-null` |
| A scanner with no clean model (not measured) | Fixture Beta |
| A scanner that was told something | Fixture Beta |
| A scanner with an external model | Fixture Alpha |
| A scanner with only failed runs (nothing measured), no limitations, no published results | Fixture Gamma |
| A scan that was never started (`run.told` is empty) | Fixture Beta's two `not_applicable` records |
| Models that aren't a scanner's own (counted, not listed as gaps) | 10 for Fixture Beta, 13 for Fixture Gamma |
| Published verdict agrees, disagrees | `published/fx-alpha.yaml` |
| Published as a group | `fixture-group-a`, `fixture-group-b` |
| Published, never scanned | `fixture-unscanned` |
| Hostile text | The record of `fixture-bd-01`, and others; see `tests/test_page.py` |

The hostile text (`<script>`, `onerror=`, `{{ 7*7 }}`, a right-to-left override, also in
a limitation and a published note) is there on purpose. It must come out of the build escaped and inert.

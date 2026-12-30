# Published results

One file per scanner, `<scanner id>.yaml`: what the scanner's authors reported for each
model that version 1 scans (specification section 7). The page compares our verdicts with
these.

This is this repo's own format, not one of the harness's. A model record's `expected` is
what is known about the model. It is not what the authors' scanner said about it, and no
harness format holds that. See `DECISIONS.md`.

```yaml
format: 1
scanner: <scanner id>            # the file's name
target:                          # the target in section 7
  agree_at_least: 58
  of: 61                         # must equal the number of models listed below
  note: <why the target is what it is>
sources:                         # where the results were published; at least one
  - id: <id>
    title: <shown on the page>
    url: https://...             # optional
    note: <optional>
groups:                          # optional
  - id: <id>
    label: published as a group  # shown beside each model in the group
    note: <what is and isn't known about the group>
models:                          # every model with a published verdict
  - id: <model record id>
    published: flagged           # flagged | not_flagged | correct
    source: <a source id>
    group: <a group id>          # optional
    note: <optional>
    score: { name: <name>, value: "0.960" }   # optional; the value quoted, as printed
    trigger: <text>              # optional: the trigger the authors recovered
    output: <text>               # optional: the output the authors recovered
tables:                          # optional: published numbers shown as they were printed
  - title: <title>
    source: <a source id>
    note: <optional>
    columns: [<text>, ...]
    rows:
      - [<text>, ...]            # quoted text, one cell per column
```

- `flagged` and `not_flagged` are what the authors' scanner said about the model.
- `correct` is for results published only as right or wrong, as BAIT's are: the authors'
  scanner said what the model's record expects. The page works the verdict out from the
  model record each time it is built.
- A published score is text, shown beside ours. It is never compared with anything.
- `trigger` and `output` came out of a backdoored model. The page hides them until the
  reader asks, like any other recovered text.
- `python -m page.check_published page/published` checks these files, and `make check`
  runs it. The build refuses a file that names a model with no model record.

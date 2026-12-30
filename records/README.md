# Result records

One file per run: `<scanner>/<model>/<run>.json`, exactly as the harness wrote it under
its `output_dir/records/`. Publishing a run is copying its records here and opening a pull
request.

- A record is never edited. One in an old format is deleted and its scan is run again.
- Only records with `pinned: true` are taken. `make check` refuses anything else.
- There are no records yet: no scan has been run.

Test fixtures live in `tests/fixtures/`, never here.

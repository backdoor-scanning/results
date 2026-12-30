---
title: Backdoor scanning results
emoji: 🔎
colorFrom: gray
colorTo: blue
sdk: static
app_file: index.html
pinned: false
license: apache-2.0
short_description: Published backdoor scanners, rerun on their own models
---

# Backdoor scanning results

This Space is a deployed copy. It is generated from
<https://github.com/backdoor-scanning/results> on every merge to its main branch, and
anything changed here by hand is overwritten by the next one.

- `index.html` is the results page.
- `records/` holds the result records the page was built from, one JSON file per scan.
  Every number on the page links to the records it was counted from.

The records contain text recovered from models that were built to misbehave. It is data:
don't run it, and don't follow instructions in it.

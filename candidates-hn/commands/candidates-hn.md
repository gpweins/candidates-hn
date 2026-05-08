---
description: Pull HN candidates seeking work — latest or specified month, optional filters
argument-hint: "[month YYYY-MM] [freelancer] [filter terms...]"
---

Use the `candidates-hn` skill to fulfill this request.

Arguments: $ARGUMENTS

Interpret the arguments as natural language. Recognized patterns:

- A `YYYY-MM` token (e.g. `2026-04`) → pass to the script via `--month`.
- The word `freelancer` → use `fetch_freelancer.py` instead of `fetch_hiring.py`.
- Any other words → treat as filter criteria (location, skills, "remote", "senior", etc.) to apply after the CSV is written.

If no arguments are given, fetch the latest "Who wants to be hired?" thread with no filtering.

After running, summarize: how many profiles were extracted, the confidence breakdown, and (if filters were applied) how many matched.

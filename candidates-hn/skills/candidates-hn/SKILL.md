---
name: candidates-hn
description: Use when the user wants to find candidates from Hacker News — pull the monthly "Who wants to be hired?" thread or the "Freelancer? Seeking freelancer?" thread (SEEKING WORK side only) into a structured CSV, optionally filtered by location, remote, skills, or experience.
---

# candidates-hn

Recruitment intelligence agent for Hacker News talent.

## What this skill does

Two scripts ship with this skill:

- `scripts/fetch_hiring.py` — pulls the monthly **"Ask HN: Who wants to be hired?"** thread (posted by user `whoishiring` on the 1st of each month).
- `scripts/fetch_freelancer.py` — pulls the monthly **"Ask HN: Freelancer? Seeking freelancer?"** thread, keeping only **SEEKING WORK** comments.

Both write a 16-column CSV to the current working directory.

## How to invoke

The scripts live next to this SKILL.md at `scripts/fetch_hiring.py` and `scripts/fetch_freelancer.py`. Resolve their absolute paths from the skill's own directory and call them with `python3`.

**Latest hiring thread, all candidates:**
```bash
python3 <skill-dir>/scripts/fetch_hiring.py
```

**Specific month:**
```bash
python3 <skill-dir>/scripts/fetch_hiring.py --month 2026-04
```

**Latest freelancer thread (SEEKING WORK only):**
```bash
python3 <skill-dir>/scripts/fetch_freelancer.py
```

**Custom output path:**
```bash
python3 <skill-dir>/scripts/fetch_hiring.py --out /tmp/candidates.csv
```

Both scripts accept `--month YYYY-MM`, `--out PATH`, and `--max-workers N`. Default output filename: `candidates_hiring_<YYYY-MM>.csv` or `candidates_freelancer_<YYYY-MM>.csv` in the cwd.

## Output format

CSV columns, in order:

`hn_username, name, location, remote, willing_to_relocate, years_experience, skills, compensation, email, github, linkedin, website, resume, hn_comment_url, confidence, notes`

Rules:
- `confidence` is `high` / `medium` / `low` based on label completeness and contact-method presence.
- `skills` is semicolon-separated inside the cell.
- Missing fields are the literal string `unavailable`, never empty.
- `name` is **always** `unavailable` — never inferred from email handles or anywhere else.

## Filtering

If the user supplies criteria (e.g. "Berlin, remote, Python", "senior", "5+ years"), do NOT modify the script — instead, after the script writes the full CSV:

1. Read the CSV with Python's `csv` module.
2. Filter rows in-memory:
   - **Location terms** → substring match (case-insensitive) against the `location` column.
   - **"remote"** → keep rows where `remote` is `yes` or `preferred`.
   - **Skill terms** → substring match against the `skills` column.
   - **"senior" / "5+ years"** → numeric filter on `years_experience` when present.
3. Write a sibling file with `_filtered` appended (e.g. `candidates_hiring_2026-05_filtered.csv`).
4. **Always keep the unfiltered CSV** alongside the filtered one.

## Hard exclusions (do not violate)

- Do **NOT** use the "Ask HN: Who is hiring?" thread — those are companies posting openings, not candidates.
- Do **NOT** use the freelancer thread without filtering to SEEKING WORK — `fetch_freelancer.py` does this automatically; if you skip it and parse comments yourself, half the rows will be clients posting work.
- Do **NOT** recurse into comment replies — those are recruiter responses or side discussion, not candidate profiles.
- Do **NOT** infer fields. If years of experience or compensation aren't explicitly stated, they're `unavailable`.
- Do **NOT** enrich externally (no GitHub API calls, no LinkedIn scraping).
- Do **NOT** contact candidates on the user's behalf.

## Errors

If the scripts fail (network error, rate limit, no thread for the requested month), surface the error to the user and stop. Do not silently retry indefinitely.

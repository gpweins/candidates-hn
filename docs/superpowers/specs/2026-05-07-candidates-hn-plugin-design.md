# candidates-hn — Claude Code plugin design

**Status:** Approved (pending user spec review)
**Date:** 2026-05-07
**Owner:** gpweins

## Purpose

Package the recruitment-intelligence workflow we ran (fetch the latest "Ask HN: Who wants to be hired?" thread, parse top-level comments, emit a structured CSV) as a distributable Claude Code plugin so others can install it and run it themselves.

## Scope

In scope:
- Pull the latest **or** a specified-month "Who wants to be hired?" thread → CSV.
- Pull the latest "Freelancer? Seeking freelancer?" thread, **SEEKING WORK only** → CSV.
- Free-form natural-language filtering of the resulting CSV (location, remote, skills, etc.) — Claude filters the CSV after the script writes it.
- Two activation surfaces: explicit slash command and natural-language skill trigger.

Out of scope:
- The "Ask HN: Who is hiring?" thread (companies posting openings — explicitly excluded by the original brief).
- External enrichment (no GitHub API lookups, no LinkedIn scraping).
- Outreach / contacting candidates.
- A web UI or persistent storage beyond CSVs in the cwd.

## Plugin layout

```
candidates-hn/
  .claude-plugin/
    plugin.json            # manifest (name, version, author, description)
  skills/
    candidates-hn/
      SKILL.md             # role, workflow, output spec, filter rules
      scripts/
        fetch_hiring.py    # whoishiring thread parser (the fetch.py we built)
        fetch_freelancer.py  # SEEKING WORK extractor for the freelancer thread
  commands/
    candidates-hn.md       # slash command frontmatter + prose
  README.md                # install + usage
  LICENSE
```

Naming: plugin = `candidates-hn`, skill = `candidates-hn`, slash command = `/candidates-hn`.

## SKILL.md content (outline)

Frontmatter:
```yaml
---
name: candidates-hn
description: Use when the user wants to find candidates from Hacker News — pulling the monthly "Who wants to be hired?" thread or the "Freelancer? Seeking freelancer?" thread (SEEKING WORK side) into a structured CSV, optionally filtered by location, remote, or skills.
---
```

Body sections (carried forward from the original session brief, condensed):
1. **Role** — recruitment intelligence agent for HN talent.
2. **Sources** — the two valid threads, posted monthly by `whoishiring`. Hard exclusions (no "Who is hiring?", no recruiter responses, no replies).
3. **How to drive the scripts** — the SKILL.md will tell Claude that the two scripts live at `scripts/fetch_hiring.py` and `scripts/fetch_freelancer.py` relative to the skill's own directory, and instruct it to invoke them with `python3 <skill-dir>/scripts/<script>.py`. Claude resolves the absolute path at runtime by reading the skill base directory the harness exposes when the skill loads.
   - No-arg invocation → latest hiring thread
   - `--month YYYY-MM` → that month's thread
   - `fetch_freelancer.py` → latest freelancer thread, SEEKING WORK side only
4. **Output spec** — same 16-column CSV, RFC-4180, `unavailable` for missing, `confidence: high|medium|low`.
5. **Filtering** — when the user supplies criteria, after the script writes the full CSV, read it, filter in-memory, and write `<basename>_filtered.csv` alongside. Always keep the unfiltered CSV.
6. **Boundaries** — never infer (no name from email handle), never enrich externally, report fetch errors transparently, do not contact candidates.

## Slash command

`commands/candidates-hn.md`:

```yaml
---
description: Pull HN candidates seeking work — latest or specified month; optional filters
argument-hint: "[month YYYY-MM] [freelancer] [filter terms...]"
---
```

Body delegates to the skill: instructs Claude to invoke the candidates-hn skill with `$ARGUMENTS` interpreted as natural-language criteria. Examples:
- `/candidates-hn` → latest hiring thread, all rows
- `/candidates-hn 2026-04` → April 2026 hiring thread
- `/candidates-hn freelancer` → latest freelancer thread (SEEKING WORK)
- `/candidates-hn berlin remote python` → latest hiring thread filtered

## Scripts

Both scripts are self-contained Python 3 (stdlib only — `urllib`, `concurrent.futures`, `csv`, `re`, `html`, `json`). No external dependencies so the plugin runs anywhere Python 3.9+ is installed.

`fetch_hiring.py` — adapted from `/Users/gpweins/Projects/recruiter-hn/fetch.py`:
- Adds `--month YYYY-MM` flag; defaults to latest (Algolia search).
- Adds `--out PATH` flag; defaults to `./candidates_hiring_<YYYY-MM>.csv` in cwd.
- Removes the hard-coded `STORY_ID` constant.
- Logs progress to stderr; CSV is the only stdout artifact (or written to file).

`fetch_freelancer.py` — same shape, with two differences:
- Targets the "Freelancer? Seeking freelancer?" monthly thread by `whoishiring`.
- Filters top-level comments to those starting with (or containing as the first non-whitespace label) `SEEKING WORK`. Drops `SEEKING FREELANCER` (those are clients posting work).

Both scripts share the same parser (label extraction, URL/email finders, confidence scoring) — extracted into a small shared module `parser.py` next to them so we don't duplicate it.

## Filter UX

Filtering is post-hoc, done by Claude (not the script):
1. Script writes full CSV to cwd.
2. If the slash-command args (or the natural-language request) include filter terms, Claude reads the CSV, applies filters, and writes a sibling `*_filtered.csv`.
3. Filters are interpreted loosely:
   - Location terms match `location` substring (case-insensitive).
   - "remote" requires `remote` in `{yes, preferred}`.
   - Skill terms match `skills` substring.
   - "senior" / "5+ years" match `years_experience` numerically when present.
4. The full unfiltered CSV is always kept on disk.

This keeps the script deterministic and makes filtering as flexible as the user's prose.

## Output convention

- Working directory of the user's Claude Code session, always.
- Filenames: `candidates_hiring_<YYYY-MM>.csv`, `candidates_freelancer_<YYYY-MM>.csv`, with `_filtered.csv` siblings as needed.

## Distribution

The plugin folder can be:
- Installed locally by copying or symlinking into `~/.claude/plugins/candidates-hn/`.
- Distributed as a git repo and installed via Claude Code's `/plugin` flow.
- Zipped and shared.

The README will document the symlink-into-`~/.claude/plugins/` path as the primary install method so the recipient can use it immediately without depending on a marketplace. The README will also include the exact `/plugin` command to verify against current Claude Code documentation at packaging time, since that command's syntax has changed across versions.

## Open questions

None blocking. Decided during brainstorming:
- Output to **cwd** (not a fixed path).
- Plugin/skill/command name: **candidates-hn**.
- Both slash command and skill-trigger surfaces.
- Ship parser as Python script(s); skill instructs Claude to run them.
- Both hiring and freelancer threads supported.
- Filtering is post-hoc, Claude-driven, free-form.

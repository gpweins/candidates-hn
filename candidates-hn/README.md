# candidates-hn

Claude Code plugin for pulling candidate profiles from Hacker News whoishiring threads.

## What it does

Fetches the monthly "Ask HN: Who wants to be hired?" or "Ask HN: Freelancer? Seeking freelancer?" threads from Hacker News, parses each top-level comment into structured fields, and writes a CSV to the current working directory.

Supports optional natural-language filtering — say "Berlin, remote, Python" or "senior" and the plugin filters the output for you.

## Install

The plugin ships with a Claude Code marketplace manifest at the repo root, so the install is a two-command flow inside Claude Code.

### From GitHub (recommended)

In any Claude Code session:

```
/plugin marketplace add gpweins/recruiter-hn
/plugin install candidates-hn@candidates-hn-local
```

Then **fully restart Claude Code**. (A reload of the running session isn't enough — plugins are loaded at startup.)

### From a local clone

If you have the repo cloned to `~/code/recruiter-hn`:

```
/plugin marketplace add ~/code/recruiter-hn
/plugin install candidates-hn@candidates-hn-local
```

### Verify

In a fresh Claude Code session (in any directory — the CSV lands in your cwd), type:

```
/candidates-hn
```

You should see the slash command in autocomplete. Running it fetches the latest "Who wants to be hired?" thread and writes a CSV.

### Troubleshooting

- **`/plugin` isn't recognized.** You're on an older Claude Code version that predates the marketplace flow. Update Claude Code, or fall back to running `python3 candidates-hn/skills/candidates-hn/scripts/fetch_hiring.py` directly — it works standalone with no Claude Code at all.
- **`/candidates-hn` doesn't autocomplete after install.** You skipped the full restart — quit Claude Code completely and reopen.
- **Python errors on first run.** Confirm `python3 --version` is 3.9 or newer; the scripts are stdlib-only with no pip installs.

## Usage

### Slash command

```
/candidates-hn                              # latest hiring thread
/candidates-hn 2026-04                      # April 2026 hiring thread
/candidates-hn freelancer                   # latest freelancer thread (SEEKING WORK)
/candidates-hn berlin remote python         # filter by Berlin + remote + Python
/candidates-hn 2026-04 senior rust          # April 2026, senior, Rust
```

### Natural language

You can also just describe what you want:

> "Find HN candidates in Berlin who do Rust and prefer remote."
> "Pull the latest who-wants-to-be-hired thread."

The skill activates automatically.

## Output

A CSV in your current working directory with these columns:

`hn_username, name, location, remote, willing_to_relocate, years_experience, skills, compensation, email, github, linkedin, website, resume, hn_comment_url, confidence, notes`

- Missing fields are the literal string `unavailable`.
- `confidence` is `high` / `medium` / `low`.
- `name` is always `unavailable` — the plugin never infers names from email handles.

If you supply filters, you also get a `*_filtered.csv` sibling file. The unfiltered CSV is always kept.

## Requirements

- Python 3.9+ (stdlib only — no `pip install` needed)
- Claude Code

## Tests

```bash
python3 -m unittest discover -s candidates-hn/tests -v
```

Tests are hermetic (no network) — they use saved HN response fixtures in `tests/fixtures/`.

## License

MIT

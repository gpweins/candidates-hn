# candidates-hn

Claude Code plugin for pulling candidate profiles from Hacker News whoishiring threads.

## What it does

Fetches the monthly "Ask HN: Who wants to be hired?" or "Ask HN: Freelancer? Seeking freelancer?" threads from Hacker News, parses each top-level comment into structured fields, and writes a CSV to the current working directory.

Supports optional natural-language filtering — say "Berlin, remote, Python" or "senior" and the plugin filters the output for you.

## Install

### Local install (recommended)

Symlink the plugin folder into your Claude Code plugins directory:

```bash
ln -s "$(pwd)/candidates-hn" ~/.claude/plugins/candidates-hn
```

Then restart Claude Code. The plugin is now available in any session.

### Verify

In Claude Code, type:

```
/candidates-hn
```

If installed correctly, this fetches the latest "Who wants to be hired?" thread and writes a CSV in your current working directory.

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

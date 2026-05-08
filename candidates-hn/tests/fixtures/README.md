# Fixtures

Real HN API responses captured 2026-05-07 for hermetic tests.

- `story_47975570.json` — May 2026 "Who wants to be hired?" thread metadata.
- `comments/<id>.json` — six top-level comments covering the parser's main code paths:
  - `48054667` — clean labeled format (Pakistan, Python/TS/Go).
  - `48055392` — labeled with résumé URL (Europe, document AI).
  - `48051197` — multi-section Technologies (Frontend/Backend/Languages sub-headers).
  - `48052917` — labeled with relocation prose (Buenos Aires).
  - `48052157` — labeled with linkedin-as-resume + 10+ years (London).
  - `48018831` — labels jammed onto one line (Location: China Remote: Yes).
- `algolia_search.json` — Algolia search-by-date response used for auto-discovering the latest thread.

Re-capture if HN changes formats; tests are pinned to these payloads.

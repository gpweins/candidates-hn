# Fixtures

Real HN API responses captured 2026-05-07 for hermetic tests.

## Fixtures

- `story_47975570.json` — May 2026 "Who wants to be hired?" thread metadata.
- `comments/<id>.json` — six top-level comments covering the parser's main code paths:
  - `48054667` — clean labeled format (Pakistan, Python/TS/Go).
  - `48055392` — labeled with résumé URL (Europe, document AI). Exercises the bug-guard against resume-URL-leaking-into-github.
  - `48051197` — multi-section Technologies (Frontend/Backend/Languages sub-headers) — exercises the indented sub-header preservation rule.
  - `48052917` — labeled with relocation prose (Buenos Aires, "Maybe (open to EU...)").
  - `48052157` — labeled with linkedin-as-resume + 10+ years (London). Also has a `Visa:` label, which is a useful negative-coverage case (must NOT be canonicalized into any tracked field).
  - `48018831` — labels jammed onto one line (`Location: China Remote: Yes`) — exercises the pre-split rule in `html_to_text`.
- `algolia_search.json` — slimmed Algolia search-by-date response (only `objectID`/`title`/`created_at` per hit, which is all `find_latest_story_id` reads). 10 hits.

## When to re-capture

HN comment payloads are **immutable by ID** — re-curling these IDs gives you the same JSON back (modulo the comment author editing or deleting). So "re-capture" usually means **add a new fixture** with a new comment ID that exhibits the same pattern, not re-fetching these IDs.

Add new fixtures (and tests against them) when:
- Real-world threads start failing to parse and the failure isn't covered by any existing fixture.
- HN introduces a new label format or convention.
- The Algolia API response shape changes (different field names, paging behavior).

To re-capture from scratch:

```bash
# Story
curl -s 'https://hacker-news.firebaseio.com/v0/item/47975570.json' \
  > story_47975570.json

# Comments
mkdir -p comments
for id in 48054667 48055392 48051197 48052917 48052157 48018831; do
  curl -s "https://hacker-news.firebaseio.com/v0/item/$id.json" \
    > "comments/$id.json"
done

# Algolia (then re-slim each hit to {objectID, title, created_at})
curl -s 'https://hn.algolia.com/api/v1/search_by_date?query=Ask+HN+Who+wants+to+be+hired&tags=story,author_whoishiring&hitsPerPage=10' \
  > algolia_search.json
```

Update this README's capture date when you do.

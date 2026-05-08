# candidates-hn Plugin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Package the existing HN recruitment-intelligence workflow as a distributable Claude Code plugin called `candidates-hn` that supports both the "Who wants to be hired?" and "Freelancer? Seeking freelancer?" threads, with optional natural-language filtering.

**Architecture:** A self-contained plugin directory with stdlib-only Python scripts for fetching and parsing HN comments, plus a SKILL.md that instructs Claude how to drive them and post-process the output. The shared parser lives in `hn_parser.py`; two thin CLI drivers (`fetch_hiring.py`, `fetch_freelancer.py`) expose `--month` and `--out` flags. Tests use `unittest` (stdlib) with saved HN response fixtures so they run hermetically with no network.

**Tech Stack:** Python 3.9+ stdlib (`urllib`, `concurrent.futures`, `csv`, `re`, `html`, `json`, `argparse`, `unittest`); Markdown for SKILL.md / commands; JSON for plugin manifest.

**Spec:** See [docs/superpowers/specs/2026-05-07-candidates-hn-plugin-design.md](../specs/2026-05-07-candidates-hn-plugin-design.md)

**Working directory:** All paths in this plan are relative to `/Users/gpweins/Projects/recruiter-hn` unless otherwise noted.

---

## Task 1: Initialize git repository and plugin scaffolding

**Files:**
- Create: `.gitignore`
- Create: `candidates-hn/.claude-plugin/plugin.json`
- Create: `candidates-hn/LICENSE`

- [ ] **Step 1: Initialize git repo and ignore legacy artifacts**

```bash
cd /Users/gpweins/Projects/recruiter-hn
git init
```

Write `.gitignore`:

```gitignore
__pycache__/
*.pyc
.pytest_cache/
.DS_Store

# Legacy prototype output (kept on disk for reference; not committed).
candidates_may2026.csv
```

Note: the original `fetch.py` is intentionally NOT ignored — it's the historical prototype and is fine to commit at the root for provenance.

- [ ] **Step 2: Create plugin directory and manifest**

```bash
mkdir -p candidates-hn/.claude-plugin candidates-hn/skills/candidates-hn/scripts candidates-hn/commands candidates-hn/tests/fixtures
```

Write `candidates-hn/.claude-plugin/plugin.json`:

```json
{
  "name": "candidates-hn",
  "description": "Pull candidate profiles from Hacker News whoishiring threads ('Who wants to be hired?' and 'Freelancer? Seeking freelancer?') into a structured CSV, with optional natural-language filtering.",
  "version": "0.1.0",
  "author": {
    "name": "gpweins",
    "email": "gpweins@gmail.com"
  },
  "keywords": ["hacker-news", "recruiting", "csv", "talent-search"],
  "license": "MIT"
}
```

- [ ] **Step 3: Add MIT LICENSE**

Write `candidates-hn/LICENSE` with standard MIT license text, copyright `2026 gpweins`.

- [ ] **Step 4: Commit**

```bash
git add .gitignore candidates-hn/.claude-plugin/plugin.json candidates-hn/LICENSE
git commit -m "chore: scaffold candidates-hn plugin"
```

---

## Task 2: Capture HN response fixtures for hermetic tests

**Goal:** Save real HN API responses so tests can exercise the full pipeline without hitting the network.

**Files:**
- Create: `candidates-hn/tests/fixtures/story_47975570.json`
- Create: `candidates-hn/tests/fixtures/comments/<id>.json` (5 representative comments)
- Create: `candidates-hn/tests/fixtures/algolia_search.json`
- Create: `candidates-hn/tests/fixtures/README.md`

- [ ] **Step 1: Save the May 2026 hiring story fixture**

```bash
curl -s 'https://hacker-news.firebaseio.com/v0/item/47975570.json' \
  > candidates-hn/tests/fixtures/story_47975570.json
```

- [ ] **Step 2: Save 5 representative comment fixtures**

These cover: clean labeled format, multi-section technologies, jammed-line label format, freeform-with-prose, and one edge case. Use the IDs we already verified against during prototype development.

```bash
mkdir -p candidates-hn/tests/fixtures/comments
for id in 48054667 48055392 48051197 48052917 48052157 48018831; do
  curl -s "https://hacker-news.firebaseio.com/v0/item/$id.json" \
    > "candidates-hn/tests/fixtures/comments/$id.json"
done
```

- [ ] **Step 3: Save an Algolia search fixture for thread auto-discovery**

```bash
curl -s 'https://hn.algolia.com/api/v1/search_by_date?query=Ask+HN+Who+wants+to+be+hired&tags=story,author_whoishiring&hitsPerPage=10' \
  > candidates-hn/tests/fixtures/algolia_search.json
```

- [ ] **Step 4: Document fixtures**

Write `candidates-hn/tests/fixtures/README.md`:

```markdown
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
```

- [ ] **Step 5: Commit**

```bash
git add candidates-hn/tests/fixtures
git commit -m "test: capture HN response fixtures for hermetic parser tests"
```

---

## Task 3: Build hn_parser.py with regression tests

(Note: module is named `hn_parser` rather than `parser` to avoid shadowing Python's deprecated stdlib `parser` module on 3.9.)

**Goal:** Extract the parser logic from the existing `fetch.py` into a stand-alone `hn_parser.py` with unit tests pinned to the fixtures from Task 2. The functions are battle-tested already (verified against 481 candidates) — the test suite locks in current behavior so future refactors can't regress it.

**Files:**
- Create: `candidates-hn/skills/candidates-hn/scripts/hn_parser.py`
- Create: `candidates-hn/tests/test_parser.py`

Reference: source functions in [fetch.py](../../../fetch.py).

- [ ] **Step 1: Write failing tests for `html_to_text`**

Create `candidates-hn/tests/test_parser.py`:

```python
"""Regression tests for hn_parser.py — pinned to fixtures from real HN data."""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parent.parent
SCRIPTS = ROOT / "skills" / "candidates-hn" / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import hn_parser  # noqa: E402


def load_comment(comment_id):
    return json.loads((FIXTURES / "comments" / f"{comment_id}.json").read_text())


class TestHtmlToText(unittest.TestCase):
    def test_paragraphs_become_blank_lines(self):
        out = hn_parser.html_to_text("<p>foo<p>bar")
        self.assertIn("foo", out)
        self.assertIn("bar", out)
        # Blank line between paragraphs
        self.assertRegex(out, r"foo\s*\n\s*\n\s*bar")

    def test_decodes_html_entities(self):
        self.assertEqual(hn_parser.html_to_text("a &amp; b").strip(), "a & b")
        self.assertEqual(hn_parser.html_to_text("x&#x27;y").strip(), "x'y")

    def test_anchor_replaced_with_href(self):
        out = hn_parser.html_to_text('<a href="https://example.com" rel="nofollow">click</a>')
        self.assertIn("https://example.com", out)
        self.assertNotIn("click", out)

    def test_jammed_labels_get_split(self):
        out = hn_parser.html_to_text("Location: China Remote: Yes")
        # Pre-split rule: known top-level labels mid-line should be on their own lines.
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        self.assertIn("Location: China", lines)
        self.assertIn("Remote: Yes", lines)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run test to verify it fails (hn_parser.py doesn't exist yet)**

```bash
cd /Users/gpweins/Projects/recruiter-hn
python3 -m unittest candidates-hn.tests.test_parser -v
```

Expected: ImportError on `import hn_parser`.

- [ ] **Step 3: Create hn_parser.py with html_to_text implementation**

Create `candidates-hn/skills/candidates-hn/scripts/hn_parser.py` starting with this function (extracted verbatim from `fetch.py:24-46` then with the jammed-label pre-split):

```python
"""HN whoishiring comment parser.

Extracted from the prototype recruiter pipeline. All functions here are pure
(no I/O); CLI drivers in fetch_hiring.py / fetch_freelancer.py call them.
"""
import html
import re

URL_RE = re.compile(r"https?://[^\s<>()\[\]'\"]+")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
EMAIL_OBFUSCATED_RE = re.compile(
    r"([A-Za-z0-9._%+\-]+)\s*(?:\[at\]|\(at\)|\sat\s|@)\s*"
    r"([A-Za-z0-9.\-]+)\s*(?:\[dot\]|\(dot\)|\sdot\s|\.)\s*([A-Za-z]{2,})",
    re.IGNORECASE,
)


def html_to_text(s):
    """Decode HN HTML body into newline-delimited plain text."""
    if not s:
        return ""
    s = re.sub(r"<p>", "\n\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r'<a\s+href="([^"]+)"[^>]*>[^<]*</a>',
               lambda m: m.group(1), s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    # Some bodies put multiple top-level labels on a single line. Split them.
    s = re.sub(
        r"(?<!^)(?<![\n\r])\s+(?=(?:Location|Remote|Willing to relocate|"
        r"Email|E-mail|GitHub|LinkedIn|Website|Portfolio|Resume|R[eé]sum[eé]|"
        r"CV|Compensation|Salary|Visa)\s*:)",
        "\n", s,
    )
    return s
```

- [ ] **Step 4: Run html_to_text tests to verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_parser.TestHtmlToText -v
```

Expected: 4 tests pass.

- [ ] **Step 5: Add tests for `extract_fields`**

Append to `candidates-hn/tests/test_parser.py`:

```python
class TestExtractFields(unittest.TestCase):
    def test_simple_labels(self):
        text = hn_parser.html_to_text(load_comment(48054667)["text"])
        f = hn_parser.extract_fields(text)
        self.assertEqual(f.get("location"), "Pakistan")
        self.assertEqual(f.get("willing_to_relocate"),
                         "Yes (UK, Europe, US; with sponsorship)")
        self.assertIn("Python", f.get("technologies", ""))

    def test_multisection_technologies(self):
        # PlasmaDiffusion's body has Frontend:/Backend:/Languages: sub-headers.
        text = hn_parser.html_to_text(load_comment(48051197)["text"])
        f = hn_parser.extract_fields(text)
        techs = f.get("technologies", "")
        # All five sub-sections should be preserved (not just the last one).
        self.assertIn("React", techs)        # Frontend
        self.assertIn("Node.js", techs)      # Backend
        self.assertIn("MySQL", techs)        # Databases
        self.assertIn("TypeScript", techs)   # Languages
        self.assertIn("Claude", techs)       # AI/LLMs

    def test_jammed_labels(self):
        text = hn_parser.html_to_text(load_comment(48018831)["text"])
        f = hn_parser.extract_fields(text)
        self.assertEqual(f.get("location"), "China")
        self.assertTrue(f.get("remote", "").lower().startswith("yes"))
```

- [ ] **Step 6: Run extract_fields tests, verify they fail**

```bash
python3 -m unittest candidates-hn.tests.test_parser.TestExtractFields -v
```

Expected: AttributeError (extract_fields not defined).

- [ ] **Step 7: Implement `extract_fields`, `FIELD_PATTERNS`**

Append to `hn_parser.py` (extracted from `fetch.py:48-138`):

```python
FIELD_PATTERNS = {
    "location": [r"location"],
    "remote": [r"remote"],
    "willing_to_relocate": [r"willing to relocate", r"relocate", r"relocation"],
    "technologies": [r"technologies", r"tech stack", r"stack", r"skills",
                     r"languages", r"tools", r"specialties", r"specialty",
                     r"expertise", r"experience with"],
    "resume": [r"r[eé]sum[eé]/cv", r"r[eé]sum[eé]", r"cv"],
    "email": [r"e-?mail", r"contact"],
    "github": [r"github", r"git\s*hub"],
    "website": [r"website", r"portfolio", r"personal site", r"site", r"blog", r"homepage"],
    "linkedin": [r"linked\s*in"],
    "years_experience": [r"years? of experience", r"years experience", r"experience"],
    "compensation": [r"compensation", r"salary", r"rate", r"comp", r"desired comp",
                     r"hourly", r"day rate"],
}


def extract_fields(text):
    """Return dict of canonical-label -> raw value found in the comment body."""
    out = {}
    line_label_re = re.compile(
        r"^\s*[*_-]*\s*([A-Za-z/é][A-Za-zé /\-]{1,40}?)\s*[*_-]*\s*[:\-–—]\s*(.*)$"
    )
    lines = text.split("\n")
    current_canonical = None
    current_value = []

    def flush():
        if current_canonical and current_value:
            v = " ".join(p.strip() for p in current_value if p.strip()).strip()
            if v and current_canonical not in out:
                out[current_canonical] = v

    for raw in lines:
        m = line_label_re.match(raw)
        canonical = None
        if m:
            label = m.group(1).strip().lower()
            for canon, patterns in FIELD_PATTERNS.items():
                for p in patterns:
                    if re.fullmatch(p, label, flags=re.IGNORECASE):
                        canonical = canon
                        break
                if canonical:
                    break

        if canonical:
            is_indented = raw.startswith(" ") or raw.startswith("\t")
            # Indented re-matches inside Technologies are sub-headers, not new fields.
            if (current_canonical == "technologies" and canonical == "technologies"
                    and is_indented):
                current_value.append(raw)
            else:
                flush()
                current_canonical = canonical
                current_value = [m.group(2)]
        elif not raw.strip():
            flush()
            current_canonical = None
            current_value = []
        elif current_canonical:
            is_indented = raw.startswith(" ") or raw.startswith("\t")
            prev_empty = not current_value[-1].strip()
            if is_indented or prev_empty or current_canonical == "technologies":
                current_value.append(raw)
            else:
                flush()
                current_canonical = None
                current_value = []
    flush()
    return out
```

- [ ] **Step 8: Run extract_fields tests, verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_parser.TestExtractFields -v
```

Expected: 3 tests pass.

- [ ] **Step 9: Add tests for `find_email`, `find_url`, `parse_comment`, `looks_like_candidate`**

Append to `candidates-hn/tests/test_parser.py`:

```python
class TestFindEmail(unittest.TestCase):
    def test_plain_email(self):
        self.assertEqual(hn_parser.find_email("contact me at a@b.io", None), "a@b.io")

    def test_obfuscated_email(self):
        e = hn_parser.find_email("foo [at] example [dot] com", None)
        self.assertEqual(e, "foo@example.com")

    def test_label_value_takes_priority(self):
        e = hn_parser.find_email("body has b@c.io", "labelled@x.io")
        self.assertEqual(e, "labelled@x.io")

    def test_returns_none_when_missing(self):
        self.assertIsNone(hn_parser.find_email("no email here", None))


class TestFindUrl(unittest.TestCase):
    def test_host_filter_matches(self):
        u = hn_parser.find_url("see https://github.com/me and https://other.io",
                            ["github.com"])
        self.assertEqual(u, "https://github.com/me")

    def test_host_filter_no_match_returns_none(self):
        # CRITICAL: must NOT fall through to "first url" when host filter is set.
        # This was a bug in the prototype.
        self.assertIsNone(hn_parser.find_url("https://other.io", ["github.com"]))

    def test_no_host_filter_returns_first(self):
        self.assertEqual(hn_parser.find_url("https://example.com/x"),
                         "https://example.com/x")


class TestLooksLikeCandidate(unittest.TestCase):
    def test_labeled_profile(self):
        self.assertTrue(hn_parser.looks_like_candidate(
            "Location: NYC\nRemote: Yes\nTechnologies: Python"))

    def test_meta_comment_excluded(self):
        self.assertFalse(hn_parser.looks_like_candidate(
            "I'm hiring senior engineers, DM me"))

    def test_short_freeform_excluded(self):
        self.assertFalse(hn_parser.looks_like_candidate("looking for work"))


class TestParseComment(unittest.TestCase):
    def test_full_pipeline_clean_labeled(self):
        item = load_comment(48054667)
        row = hn_parser.parse_comment(item)
        self.assertIsNotNone(row)
        self.assertEqual(row["hn_username"], "munimdev")
        self.assertEqual(row["location"], "Pakistan")
        self.assertEqual(row["willing_to_relocate"], "yes")
        self.assertEqual(row["email"], "munimzafar100@gmail.com")
        self.assertEqual(row["confidence"], "high")
        self.assertIn("Python", row["skills"])

    def test_resume_url_does_not_leak_into_github(self):
        # superdocs1 has no GitHub URL; resume is https://superdocs.io.
        # The github field must be 'unavailable', not the resume URL.
        item = load_comment(48055392)
        row = hn_parser.parse_comment(item)
        self.assertEqual(row["github"], "unavailable")
        self.assertEqual(row["linkedin"], "unavailable")
        self.assertEqual(row["resume"], "https://superdocs.io")

    def test_required_columns_present(self):
        item = load_comment(48054667)
        row = hn_parser.parse_comment(item)
        expected = {"hn_username", "name", "location", "remote", "willing_to_relocate",
                    "years_experience", "skills", "compensation", "email", "github",
                    "linkedin", "website", "resume", "hn_comment_url",
                    "confidence", "notes"}
        self.assertEqual(set(row.keys()), expected)

    def test_unavailable_for_missing_fields(self):
        item = load_comment(48054667)
        row = hn_parser.parse_comment(item)
        # munimdev has no github/linkedin/website/resume in the body.
        self.assertEqual(row["github"], "unavailable")
        self.assertEqual(row["linkedin"], "unavailable")
        self.assertEqual(row["website"], "unavailable")

    def test_name_never_inferred(self):
        # Per the spec: name is never inferred from email handle or anywhere.
        for cid in (48054667, 48055392, 48051197, 48052917, 48052157):
            row = hn_parser.parse_comment(load_comment(cid))
            self.assertEqual(row["name"], "unavailable",
                             f"comment {cid}: name should never be inferred")
```

- [ ] **Step 10: Run new tests, verify they fail**

```bash
python3 -m unittest candidates-hn.tests.test_parser -v
```

Expected: 11+ failures (functions not yet defined).

- [ ] **Step 11: Implement remaining parser functions**

Append to `hn_parser.py` (extracted from `fetch.py:140-260` with the bug fix to `find_url`):

```python
def find_email(text, label_value):
    if label_value:
        m = EMAIL_RE.search(label_value)
        if m:
            return m.group(0)
        m = EMAIL_OBFUSCATED_RE.search(label_value)
        if m:
            return f"{m.group(1)}@{m.group(2)}.{m.group(3)}"
    if text is None:
        return None
    m = EMAIL_RE.search(text)
    if m:
        return m.group(0)
    m = EMAIL_OBFUSCATED_RE.search(text)
    if m:
        return f"{m.group(1)}@{m.group(2)}.{m.group(3)}"
    return None


def find_url(value, host_substrings=None):
    """Find the first URL in `value`. If host_substrings given, only match those hosts.

    With host_substrings=None, returns the first URL of any host (used when the
    label value is expected to be a URL itself, e.g. resume/website).
    """
    if not value:
        return None
    urls = URL_RE.findall(value)
    if host_substrings is None:
        return urls[0].rstrip(".,);") if urls else None
    for url in urls:
        low = url.lower()
        for h in host_substrings:
            if h in low:
                return url.rstrip(".,);")
    return None


def normalize_remote(v):
    if not v:
        return None
    s = v.lower()
    if re.search(r"\b(yes|y|sure|definitely|preferred|only|absolutely)\b", s):
        if "no" in re.findall(r"\bno\b", s):
            return v.strip()
        return "yes" if "preferred" not in s else "preferred"
    if re.search(r"\bno\b", s) and "remote" not in s.replace("remote", "", 1):
        return "no"
    if "preferred" in s or "prefer" in s:
        return "preferred"
    if re.match(r"^\s*(yes|y)\b", s):
        return "yes"
    if re.match(r"^\s*(no|n)\b", s):
        return "no"
    return v.strip()


def normalize_relocate(v):
    if not v:
        return None
    s = v.lower().strip()
    if re.match(r"^\s*(yes|y)\b", s):
        return "yes"
    if re.match(r"^\s*(no|n)\b", s):
        return "no"
    return v.strip()


def parse_years(v, fulltext):
    if v:
        m = re.search(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?|y\b)", v, re.IGNORECASE)
        if m:
            return m.group(1)
    m = re.search(r"(\d{1,2})\+?\s*years?\s+(?:of\s+)?(?:experience|exp\b|industry)",
                  fulltext, re.IGNORECASE)
    if m:
        return m.group(1)
    return None


SEEKING_HINTS = re.compile(
    r"\b(seeking|looking for|open to|available|interested in|"
    r"want(?:ing)? to|searching for|on the market)\b", re.IGNORECASE
)
NOT_SEEKING_HINTS = re.compile(
    r"\b(seeking freelancer|i'?m hiring|we'?re hiring|company is hiring|"
    r"looking to hire|seeking developers? to join)\b", re.IGNORECASE
)


def looks_like_candidate(text):
    """Heuristic: is this a candidate profile (vs. meta-comment / hiring post)?"""
    t = text.lower()
    if NOT_SEEKING_HINTS.search(t):
        return False
    if re.search(r"^\s*location\s*:", text, re.IGNORECASE | re.MULTILINE):
        return True
    if re.search(r"^\s*remote\s*:", text, re.IGNORECASE | re.MULTILINE):
        return True
    if SEEKING_HINTS.search(text):
        return len(text) > 120
    return False


def confidence(fields, text):
    have_label = sum(1 for k in ("location", "remote", "technologies") if fields.get(k))
    if have_label >= 2 and (fields.get("email") or fields.get("github")
                            or fields.get("linkedin") or fields.get("resume")
                            or fields.get("website")):
        return "high"
    if have_label >= 1:
        return "medium"
    return "low"


def split_skills(skills_raw):
    """Turn a Technologies-field value into a clean ;-delimited skills list."""
    if not skills_raw:
        return "unavailable"
    cleaned = re.sub(
        r"\b(Frontend|Front-end|Backend|Back-end|Full[- ]?stack|"
        r"Languages|Databases|Database|"
        r"Infrastructure|Infra|DevOps|Cloud|Tools|Frameworks|Framework|"
        r"Mobile|AI[/ ]?LLMs?|ML|Data|Testing|CI[/ ]?CD|"
        r"Other|Misc|Currently learning)\s*:\s*",
        ", ", skills_raw, flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned)
    parts = re.split(r"[,;|]| and ", cleaned)
    skills = [p.strip(" .•-*\t") for p in parts if p.strip(" .•-*\t")]
    skills = [s for s in skills if 1 < len(s) < 60]
    return ";".join(skills) if skills else "unavailable"


def parse_comment(item):
    """Top-level: take an HN item dict and return a CSV row dict, or None to skip."""
    body_html = item.get("text") or ""
    text = html_to_text(body_html)
    if not text.strip():
        return None
    if not looks_like_candidate(text):
        return None

    fields = extract_fields(text)
    email = find_email(text, fields.get("email"))
    github = (find_url(fields.get("github") or "", ["github.com"])
              or find_url(text, ["github.com"]))
    linkedin = (find_url(fields.get("linkedin") or "", ["linkedin.com"])
                or find_url(text, ["linkedin.com"]))

    resume = None
    if fields.get("resume"):
        u = URL_RE.search(fields["resume"])
        resume = u.group(0).rstrip(".,);") if u else fields["resume"].strip()
    if not resume:
        for url in URL_RE.findall(text):
            low = url.lower()
            if any(k in low for k in ("resume", "cv.pdf", "/cv", "résumé")):
                resume = url.rstrip(".,);")
                break

    website = None
    if fields.get("website"):
        u = URL_RE.search(fields["website"])
        website = u.group(0).rstrip(".,);") if u else fields["website"].strip()
    if website and any(k in website.lower() for k in ("github.com", "linkedin.com")):
        website = None

    location = (fields.get("location") or "").strip().rstrip(".") or None
    remote = normalize_remote(fields.get("remote"))
    relocate = normalize_relocate(fields.get("willing_to_relocate"))
    years = parse_years(fields.get("years_experience"), text)
    comp = (fields.get("compensation") or "").strip() or None

    return {
        "hn_username": item.get("by") or "unavailable",
        "name": "unavailable",  # never inferred per spec
        "location": location or "unavailable",
        "remote": remote or "unavailable",
        "willing_to_relocate": relocate or "unavailable",
        "years_experience": years or "unavailable",
        "skills": split_skills(fields.get("technologies")),
        "compensation": comp or "unavailable",
        "email": email or "unavailable",
        "github": github or "unavailable",
        "linkedin": linkedin or "unavailable",
        "website": website or "unavailable",
        "resume": resume or "unavailable",
        "hn_comment_url": f"https://news.ycombinator.com/item?id={item['id']}",
        "confidence": confidence(fields, text),
        "notes": "unavailable",
    }


CSV_COLUMNS = ["hn_username", "name", "location", "remote", "willing_to_relocate",
               "years_experience", "skills", "compensation", "email", "github",
               "linkedin", "website", "resume", "hn_comment_url", "confidence", "notes"]
```

- [ ] **Step 12: Run all parser tests, verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_parser -v
```

Expected: All ~15 tests pass.

- [ ] **Step 13: Commit**

```bash
git add candidates-hn/skills/candidates-hn/scripts/hn_parser.py candidates-hn/tests/test_parser.py
git commit -m "feat(parser): extract HN comment parser with regression tests"
```

---

## Task 4: Add SEEKING WORK detection for the freelancer thread (TDD)

**Goal:** New function `is_seeking_work(text)` that returns True for freelancer-thread comments offering work, False for those seeking freelancers. The freelancer thread mixes both — we want only the SEEKING WORK side.

**Files:**
- Modify: `candidates-hn/skills/candidates-hn/scripts/hn_parser.py` (append)
- Modify: `candidates-hn/tests/test_parser.py` (append)

- [ ] **Step 1: Write failing tests**

Append to `candidates-hn/tests/test_parser.py`:

```python
class TestIsSeekingWork(unittest.TestCase):
    def test_explicit_seeking_work_label(self):
        self.assertTrue(hn_parser.is_seeking_work("SEEKING WORK\nLocation: Berlin"))

    def test_lowercase_variant(self):
        self.assertTrue(hn_parser.is_seeking_work("seeking work\nLocation: Berlin"))

    def test_seeking_freelancer_excluded(self):
        self.assertFalse(hn_parser.is_seeking_work(
            "SEEKING FREELANCER\nWe need a Rails dev"))

    def test_label_must_be_near_top(self):
        # Ignore the words if buried 500+ chars into the body — that's just prose.
        body = "Lorem ipsum " * 100 + "\nSEEKING WORK"
        self.assertFalse(hn_parser.is_seeking_work(body))

    def test_unlabeled_returns_false(self):
        # If neither label is present, we conservatively exclude — the freelancer
        # thread expects an explicit label.
        self.assertFalse(hn_parser.is_seeking_work(
            "Location: Paris\nRemote: Yes\nTechnologies: Rust"))
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
python3 -m unittest candidates-hn.tests.test_parser.TestIsSeekingWork -v
```

Expected: 5 AttributeErrors.

- [ ] **Step 3: Implement `is_seeking_work`**

Append to `candidates-hn/skills/candidates-hn/scripts/hn_parser.py`:

```python
def is_seeking_work(text):
    """True if the comment is on the SEEKING WORK side of the freelancer thread.

    Convention: freelancer-thread comments lead with either 'SEEKING WORK' or
    'SEEKING FREELANCER' as a label (often bolded, but our HTML-to-text strip
    has already removed markup). We accept the label only if it appears within
    the first 200 chars — buried mentions are prose, not labels.
    """
    if not text:
        return False
    head = text[:200].lower()
    if "seeking freelancer" in head:
        return False
    return "seeking work" in head
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_parser.TestIsSeekingWork -v
```

Expected: 5 tests pass.

- [ ] **Step 5: Commit**

```bash
git add candidates-hn/skills/candidates-hn/scripts/hn_parser.py candidates-hn/tests/test_parser.py
git commit -m "feat(parser): add is_seeking_work for freelancer-thread filtering"
```

---

## Task 5: Build fetch_hiring.py CLI driver

**Goal:** A CLI that auto-discovers (or accepts `--month`) the latest "Who wants to be hired?" thread, fetches all top-level comments in parallel, parses them with `hn_parser.py`, and writes the CSV to cwd.

**Files:**
- Create: `candidates-hn/skills/candidates-hn/scripts/fetch_hiring.py`
- Create: `candidates-hn/tests/test_fetch_hiring.py`

- [ ] **Step 1: Write failing tests**

Create `candidates-hn/tests/test_fetch_hiring.py`:

```python
"""Tests for fetch_hiring.py — fixture-backed (no real network)."""
import csv
import io
import json
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).parent.parent
SCRIPTS = ROOT / "skills" / "candidates-hn" / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import fetch_hiring  # noqa: E402


def fake_fetch_factory():
    """Return a fetch_json replacement that serves fixtures by id."""
    story = json.loads((FIXTURES / "story_47975570.json").read_text())
    comments = {
        int(p.stem): json.loads(p.read_text())
        for p in (FIXTURES / "comments").glob("*.json")
    }
    # Replace story's kids with only the IDs we have fixtures for.
    story_fixture = dict(story)
    story_fixture["kids"] = list(comments.keys())

    def _fake(item_id):
        if item_id == story_fixture["id"]:
            return story_fixture
        return comments.get(item_id)
    return _fake


class TestArgs(unittest.TestCase):
    def test_default_month_is_none(self):
        args = fetch_hiring.parse_args([])
        self.assertIsNone(args.month)

    def test_month_flag(self):
        args = fetch_hiring.parse_args(["--month", "2026-04"])
        self.assertEqual(args.month, "2026-04")

    def test_out_flag(self):
        args = fetch_hiring.parse_args(["--out", "/tmp/x.csv"])
        self.assertEqual(args.out, "/tmp/x.csv")


class TestDefaultOutPath(unittest.TestCase):
    def test_filename_uses_month_label(self):
        p = fetch_hiring.default_out_path("/tmp", "2026-05")
        self.assertEqual(p, "/tmp/candidates_hiring_2026-05.csv")


class TestFindLatestStoryId(unittest.TestCase):
    def test_picks_most_recent_by_date(self):
        algolia = json.loads((FIXTURES / "algolia_search.json").read_text())
        sid, label = fetch_hiring.find_latest_story_id(algolia)
        self.assertEqual(sid, 47975570)
        self.assertEqual(label, "2026-05")


class TestEndToEnd(unittest.TestCase):
    def test_writes_csv_with_expected_columns(self):
        fake = fake_fetch_factory()
        out_path = pathlib.Path("/tmp/candidates_hiring_test.csv")
        if out_path.exists():
            out_path.unlink()
        with mock.patch.object(fetch_hiring, "fetch_json", side_effect=fake):
            fetch_hiring.run(story_id=47975570, out_path=str(out_path))
        rows = list(csv.DictReader(out_path.open()))
        self.assertGreater(len(rows), 0)
        self.assertIn("hn_username", rows[0])
        self.assertIn("hn_comment_url", rows[0])
        usernames = {r["hn_username"] for r in rows}
        self.assertIn("munimdev", usernames)
        self.assertIn("PlasmaDiffusion", usernames)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
python3 -m unittest candidates-hn.tests.test_fetch_hiring -v
```

Expected: ImportError.

- [ ] **Step 3: Implement `fetch_hiring.py`**

Create `candidates-hn/skills/candidates-hn/scripts/fetch_hiring.py`:

```python
#!/usr/bin/env python3
"""Fetch the 'Ask HN: Who wants to be hired?' thread for a given month
(or the latest if unspecified), parse each top-level comment, and write a CSV."""

import argparse
import csv
import datetime as _dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import hn_parser

ALGOLIA = ("https://hn.algolia.com/api/v1/search_by_date"
           "?query=Ask+HN+Who+wants+to+be+hired"
           "&tags=story,author_whoishiring&hitsPerPage=24")
FIREBASE = "https://hacker-news.firebaseio.com/v0/item/{}.json"
USER_AGENT = "candidates-hn/0.1 (+https://github.com/gpweins/candidates-hn)"


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--month", help="YYYY-MM. If omitted, uses the latest thread.")
    p.add_argument("--out", help="Output CSV path. Defaults to ./candidates_hiring_<month>.csv")
    p.add_argument("--max-workers", type=int, default=24)
    return p.parse_args(argv)


def fetch_json(url_or_id):
    url = url_or_id if isinstance(url_or_id, str) else FIREBASE.format(url_or_id)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def find_latest_story_id(algolia_response, target_month=None):
    """Return (story_id, 'YYYY-MM' label).

    If target_month given, find the matching story; otherwise return the most
    recent. Raises LookupError on no match.
    """
    hits = algolia_response.get("hits", [])
    candidates = []
    for h in hits:
        title = h.get("title") or ""
        # Only "Who wants to be hired?" — exclude the "Who is hiring?" sibling.
        if "wants to be hired" not in title.lower():
            continue
        m = re.search(r"\((\w+)\s+(\d{4})\)", title)
        if not m:
            continue
        try:
            month_num = _dt.datetime.strptime(m.group(1), "%B").month
        except ValueError:
            continue
        label = f"{m.group(2)}-{month_num:02d}"
        candidates.append((label, h["objectID"], h["created_at"]))
    if not candidates:
        raise LookupError("No 'Who wants to be hired?' threads in Algolia response.")
    candidates.sort(key=lambda c: c[2], reverse=True)
    if target_month:
        for label, sid, _ in candidates:
            if label == target_month:
                return int(sid), label
        raise LookupError(f"No 'Who wants to be hired?' thread for {target_month}.")
    label, sid, _ = candidates[0]
    return int(sid), label


def discover_story(month=None):
    algolia = fetch_json(ALGOLIA)
    return find_latest_story_id(algolia, target_month=month)


def default_out_path(directory, month_label):
    return os.path.join(directory, f"candidates_hiring_{month_label}.csv")


def run(story_id, out_path, max_workers=24, log=sys.stderr):
    story = fetch_json(story_id)
    kids = story.get("kids") or []
    print(f"Story: {story.get('title')}", file=log)
    print(f"Top-level comments to fetch: {len(kids)}", file=log)

    rows = []
    skipped = 0
    failed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(fetch_json, k): k for k in kids}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                item = fut.result()
            except Exception as e:
                failed += 1
                print(f"[fetch error] {futures[fut]}: {e}", file=log)
                continue
            if not item or item.get("deleted") or item.get("dead"):
                continue
            row = hn_hn_parser.parse_comment(item)
            if row is None:
                skipped += 1
                continue
            rows.append(row)
            if i % 100 == 0:
                print(f"  processed {i}/{len(kids)}", file=log)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=hn_parser.CSV_COLUMNS,
                           quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {out_path}", file=log)
    print(f"Profiles: {len(rows)} | skipped: {skipped} | failed: {failed}", file=log)
    from collections import Counter
    c = Counter(r["confidence"] for r in rows)
    print(f"Confidence: high={c['high']} medium={c['medium']} low={c['low']}", file=log)
    return rows


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    story_id, month_label = discover_story(args.month)
    out_path = args.out or default_out_path(os.getcwd(), month_label)
    run(story_id, out_path, max_workers=args.max_workers)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_fetch_hiring -v
```

Expected: 5 tests pass.

- [ ] **Step 5: Commit**

```bash
git add candidates-hn/skills/candidates-hn/scripts/fetch_hiring.py candidates-hn/tests/test_fetch_hiring.py
git commit -m "feat(scripts): add fetch_hiring.py CLI for the whoishiring thread"
```

---

## Task 6: Build fetch_freelancer.py CLI driver

**Goal:** Same shape as `fetch_hiring.py`, but targets the "Freelancer? Seeking freelancer?" monthly thread and applies `is_seeking_work` to each comment before parsing.

**Files:**
- Create: `candidates-hn/skills/candidates-hn/scripts/fetch_freelancer.py`
- Create: `candidates-hn/tests/test_fetch_freelancer.py`

- [ ] **Step 1: Write failing tests**

Create `candidates-hn/tests/test_fetch_freelancer.py`:

```python
"""Tests for fetch_freelancer.py — focused on the SEEKING WORK filter."""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).parent.parent
SCRIPTS = ROOT / "skills" / "candidates-hn" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import fetch_freelancer  # noqa: E402


class TestArgs(unittest.TestCase):
    def test_month_flag(self):
        args = fetch_freelancer.parse_args(["--month", "2026-04"])
        self.assertEqual(args.month, "2026-04")


class TestParseTopComment(unittest.TestCase):
    def test_seeking_work_passes_through(self):
        item = {
            "id": 1, "by": "alice",
            "text": "<p>SEEKING WORK<p>Location: NYC<p>Remote: Yes"
                    "<p>Technologies: Rust"
                    "<p>Email: alice@example.com",
        }
        row = fetch_freelancer.parse_top_comment(item)
        self.assertIsNotNone(row)
        self.assertEqual(row["location"], "NYC")
        self.assertEqual(row["email"], "alice@example.com")

    def test_seeking_freelancer_excluded(self):
        item = {
            "id": 2, "by": "bob",
            "text": "<p>SEEKING FREELANCER<p>We need a Rust dev"
                    "<p>Email: bob@example.com",
        }
        self.assertIsNone(fetch_freelancer.parse_top_comment(item))


class TestThreadTitleMatcher(unittest.TestCase):
    def test_matches_freelancer_title(self):
        self.assertTrue(fetch_freelancer.is_freelancer_title(
            "Ask HN: Freelancer? Seeking freelancer? (May 2026)"))

    def test_excludes_hiring_title(self):
        self.assertFalse(fetch_freelancer.is_freelancer_title(
            "Ask HN: Who is hiring? (May 2026)"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run tests, verify they fail**

```bash
python3 -m unittest candidates-hn.tests.test_fetch_freelancer -v
```

Expected: ImportError.

- [ ] **Step 3: Implement `fetch_freelancer.py`**

Create `candidates-hn/skills/candidates-hn/scripts/fetch_freelancer.py`:

```python
#!/usr/bin/env python3
"""Fetch the 'Ask HN: Freelancer? Seeking freelancer?' thread for a given month
(or the latest), keep only SEEKING WORK comments, and write a CSV."""

import argparse
import csv
import datetime as _dt
import json
import os
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import hn_parser
from fetch_hiring import fetch_json, default_out_path  # reuse

ALGOLIA = ("https://hn.algolia.com/api/v1/search_by_date"
           "?query=Ask+HN+Freelancer+Seeking+freelancer"
           "&tags=story,author_whoishiring&hitsPerPage=24")


def parse_args(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--month", help="YYYY-MM. If omitted, uses the latest thread.")
    p.add_argument("--out", help="Output CSV path. Defaults to ./candidates_freelancer_<month>.csv")
    p.add_argument("--max-workers", type=int, default=24)
    return p.parse_args(argv)


def is_freelancer_title(title):
    if not title:
        return False
    t = title.lower()
    return "freelancer" in t and "seeking" in t


def find_latest_story_id(algolia_response, target_month=None):
    hits = algolia_response.get("hits", [])
    candidates = []
    for h in hits:
        title = h.get("title") or ""
        if not is_freelancer_title(title):
            continue
        m = re.search(r"\((\w+)\s+(\d{4})\)", title)
        if not m:
            continue
        try:
            month_num = _dt.datetime.strptime(m.group(1), "%B").month
        except ValueError:
            continue
        label = f"{m.group(2)}-{month_num:02d}"
        candidates.append((label, h["objectID"], h["created_at"]))
    if not candidates:
        raise LookupError("No 'Freelancer? Seeking freelancer?' threads in Algolia response.")
    candidates.sort(key=lambda c: c[2], reverse=True)
    if target_month:
        for label, sid, _ in candidates:
            if label == target_month:
                return int(sid), label
        raise LookupError(f"No 'Freelancer? Seeking freelancer?' thread for {target_month}.")
    label, sid, _ = candidates[0]
    return int(sid), label


def discover_story(month=None):
    algolia = fetch_json(ALGOLIA)
    return find_latest_story_id(algolia, target_month=month)


def parse_top_comment(item):
    """Parse a freelancer-thread top-level comment, but only if SEEKING WORK."""
    if not item or item.get("deleted") or item.get("dead"):
        return None
    body_html = item.get("text") or ""
    text = hn_hn_parser.html_to_text(body_html)
    if not hn_hn_parser.is_seeking_work(text):
        return None
    return hn_hn_parser.parse_comment(item)


def run(story_id, out_path, max_workers=24, log=sys.stderr):
    story = fetch_json(story_id)
    kids = story.get("kids") or []
    print(f"Story: {story.get('title')}", file=log)
    print(f"Top-level comments to fetch: {len(kids)}", file=log)

    rows = []
    skipped = 0
    failed = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(fetch_json, k): k for k in kids}
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                item = fut.result()
            except Exception as e:
                failed += 1
                print(f"[fetch error] {futures[fut]}: {e}", file=log)
                continue
            row = parse_top_comment(item)
            if row is None:
                skipped += 1
                continue
            rows.append(row)
            if i % 100 == 0:
                print(f"  processed {i}/{len(kids)}", file=log)

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=hn_parser.CSV_COLUMNS,
                           quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {out_path}", file=log)
    print(f"SEEKING WORK profiles: {len(rows)} | skipped (other): {skipped} | failed: {failed}",
          file=log)
    return rows


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    story_id, month_label = discover_story(args.month)
    out_path = args.out or default_out_path(os.getcwd(),
                                            f"freelancer_{month_label}").replace(
        "candidates_hiring_", "candidates_")
    # default_out_path uses 'hiring_' prefix; overwrite to 'freelancer_'.
    if "/candidates_freelancer_" not in out_path:
        out_path = os.path.join(os.path.dirname(out_path) or ".",
                                f"candidates_freelancer_{month_label}.csv")
    run(story_id, out_path, max_workers=args.max_workers)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run tests, verify they pass**

```bash
python3 -m unittest candidates-hn.tests.test_fetch_freelancer -v
```

Expected: 5 tests pass.

- [ ] **Step 5: Refactor — clean up the awkward default_out_path reuse**

The `main()` in `fetch_freelancer.py` does an ugly string-rewrite of `default_out_path`. Refactor by adding a second positional arg to `default_out_path` or by inlining the path logic. Pick the inline option for simplicity:

In `fetch_freelancer.py`, replace `main()`:

```python
def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    story_id, month_label = discover_story(args.month)
    out_path = args.out or os.path.join(
        os.getcwd(), f"candidates_freelancer_{month_label}.csv"
    )
    run(story_id, out_path, max_workers=args.max_workers)
```

And drop the `default_out_path` import from the `from fetch_hiring import ...` line (keep `fetch_json` only).

- [ ] **Step 6: Re-run all tests, verify still green**

```bash
python3 -m unittest discover -s candidates-hn/tests -v
```

Expected: All tests pass (parser + hiring + freelancer).

- [ ] **Step 7: Commit**

```bash
git add candidates-hn/skills/candidates-hn/scripts/fetch_freelancer.py candidates-hn/tests/test_fetch_freelancer.py
git commit -m "feat(scripts): add fetch_freelancer.py with SEEKING WORK filter"
```

---

## Task 7: Write SKILL.md

**Files:**
- Create: `candidates-hn/skills/candidates-hn/SKILL.md`

- [ ] **Step 1: Write the SKILL.md content**

Create `candidates-hn/skills/candidates-hn/SKILL.md`:

```markdown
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
```

- [ ] **Step 2: Verify frontmatter parses**

```bash
python3 -c "
import re, sys
content = open('candidates-hn/skills/candidates-hn/SKILL.md').read()
m = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
assert m, 'missing frontmatter'
import yaml  # if available; fall back to regex
try:
    fm = yaml.safe_load(m.group(1))
    assert 'name' in fm and 'description' in fm, fm
    print('OK:', fm)
except ImportError:
    # No yaml — just check the lines manually.
    for line in m.group(1).splitlines():
        print(line)
"
```

Expected: prints frontmatter dict with `name: candidates-hn` and a `description`.

- [ ] **Step 3: Commit**

```bash
git add candidates-hn/skills/candidates-hn/SKILL.md
git commit -m "feat(skill): add SKILL.md with role, invocation, and filter rules"
```

---

## Task 8: Write the slash command

**Files:**
- Create: `candidates-hn/commands/candidates-hn.md`

- [ ] **Step 1: Write the command file**

Create `candidates-hn/commands/candidates-hn.md`:

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add candidates-hn/commands/candidates-hn.md
git commit -m "feat(command): add /candidates-hn slash command"
```

---

## Task 9: Write the README

**Files:**
- Create: `candidates-hn/README.md`

- [ ] **Step 1: Write the README**

Create `candidates-hn/README.md`:

```markdown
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
```

- [ ] **Step 2: Commit**

```bash
git add candidates-hn/README.md
git commit -m "docs: add README with install + usage"
```

---

## Task 10: End-to-end smoke test against the live thread

**Goal:** Run the new pipeline against the same May 2026 thread the prototype was verified on, and confirm the output is structurally equivalent (same row count ±5%, same column set).

**Files:**
- Create: `candidates-hn/tests/test_smoke_e2e.py`

- [ ] **Step 1: Write the smoke test**

Create `candidates-hn/tests/test_smoke_e2e.py`:

```python
"""End-to-end smoke test against the live May 2026 thread.

Skipped by default (network + slow). Run explicitly with:
  CANDIDATES_HN_RUN_LIVE=1 python3 -m unittest candidates-hn.tests.test_smoke_e2e
"""
import csv
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).parent.parent
SCRIPTS = ROOT / "skills" / "candidates-hn" / "scripts"
sys.path.insert(0, str(SCRIPTS))


@unittest.skipUnless(os.environ.get("CANDIDATES_HN_RUN_LIVE"),
                     "Set CANDIDATES_HN_RUN_LIVE=1 to run live network tests")
class TestLiveMay2026(unittest.TestCase):
    def test_may_2026_extraction(self):
        import fetch_hiring
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "out.csv")
            # Pin to the known May 2026 story to avoid auto-discovery flake.
            fetch_hiring.run(story_id=47975570, out_path=out)
            with open(out) as f:
                rows = list(csv.DictReader(f))
        # The prototype extracted 481 profiles. Allow ±5% drift for any
        # comments that get deleted/dead between runs.
        self.assertGreater(len(rows), 450)
        self.assertLess(len(rows), 510)
        # Spot-check fields the prototype verified.
        usernames = {r["hn_username"] for r in rows}
        self.assertIn("munimdev", usernames)
        self.assertIn("PlasmaDiffusion", usernames)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the smoke test**

```bash
cd /Users/gpweins/Projects/recruiter-hn
CANDIDATES_HN_RUN_LIVE=1 python3 -m unittest candidates-hn.tests.test_smoke_e2e -v
```

Expected: 1 test passes. Run takes 15–60 seconds depending on HN API speed.

- [ ] **Step 3: Run the full test suite (with live test gated off)**

```bash
python3 -m unittest discover -s candidates-hn/tests -v
```

Expected: all unit tests pass; live test reports as skipped.

- [ ] **Step 4: Commit**

```bash
git add candidates-hn/tests/test_smoke_e2e.py
git commit -m "test: add live smoke test against May 2026 thread (gated)"
```

---

## Task 11: Manual install verification

**Goal:** Install the plugin into the user's local Claude Code, restart, and verify both the slash command and the natural-language trigger work.

**Files:** none (operational task).

- [ ] **Step 1: Symlink into the plugins directory**

```bash
ln -s "/Users/gpweins/Projects/recruiter-hn/candidates-hn" ~/.claude/plugins/candidates-hn
ls -la ~/.claude/plugins/candidates-hn
```

Expected: symlink resolves, `.claude-plugin/plugin.json` is reachable.

- [ ] **Step 2: Restart Claude Code, then verify slash command**

In a fresh Claude Code session in `/tmp` (so output goes somewhere safe):

```
/candidates-hn
```

Expected: Claude runs `fetch_hiring.py`, you see progress logs, a `candidates_hiring_<month>.csv` appears in `/tmp`. Confirm the row count and confidence breakdown match what the prototype produced.

- [ ] **Step 3: Verify natural-language trigger**

In a fresh session, ask:

> "Find HN candidates in Berlin who do Python."

Expected: Claude activates the candidates-hn skill, runs `fetch_hiring.py`, then filters to Berlin+Python and writes a `*_filtered.csv` next to the full CSV.

- [ ] **Step 4: Verify freelancer flow**

```
/candidates-hn freelancer
```

Expected: Claude runs `fetch_freelancer.py`, output is `candidates_freelancer_<month>.csv` containing only SEEKING WORK rows.

- [ ] **Step 5: Hand-off to recipient**

Package for sharing — either point her at the git repo, or zip the `candidates-hn/` directory:

```bash
cd /Users/gpweins/Projects/recruiter-hn
tar czf candidates-hn-0.1.0.tgz candidates-hn/
```

Send the README install instructions along with the archive or repo URL.

---

## Spec coverage checklist

- ✅ Plugin layout (`.claude-plugin/plugin.json`, `skills/candidates-hn/`, `commands/`, `README.md`, `LICENSE`) — Task 1, 7, 8, 9
- ✅ SKILL.md with role, workflow, output spec, filter rules — Task 7
- ✅ `fetch_hiring.py` with `--month` and `--out` — Task 5
- ✅ `fetch_freelancer.py` with SEEKING WORK filter — Task 6
- ✅ Shared `hn_parser.py` extracted from prototype — Task 3
- ✅ SEEKING WORK detection — Task 4
- ✅ Slash command `/candidates-hn` with arg-hint — Task 8
- ✅ Skill triggers on natural language — Task 7 (description field)
- ✅ Stdlib-only Python, Python 3.9+ — verified by `import` lines and `python3 -m unittest`
- ✅ CSV to cwd by default — Task 5, 6 `default_out_path` / inline path
- ✅ Filter is post-hoc, Claude-driven — Task 7 (Filtering section), Task 8 (command body)
- ✅ Hard exclusions documented — Task 7 (Hard exclusions section)
- ✅ Hermetic tests with fixtures — Task 2, 3, 5, 6
- ✅ Live smoke test gated by env var — Task 10
- ✅ Install / distribution instructions — Task 9, 11

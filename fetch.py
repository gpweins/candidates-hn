#!/usr/bin/env python3
"""Fetch top-level comments from the May 2026 'Who wants to be hired?' thread,
parse them, and emit a CSV of candidate profiles."""

import csv
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

STORY_ID = 47975570
FIREBASE = "https://hacker-news.firebaseio.com/v0/item/{}.json"


def fetch_json(item_id):
    req = urllib.request.Request(
        FIREBASE.format(item_id),
        headers={"User-Agent": "recruiter-hn/1.0"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def html_to_text(s):
    """Decode HN HTML body into newline-delimited plain text."""
    if not s:
        return ""
    # HN uses <p> to separate paragraphs (no closing tag) and <i>, <a>, <pre><code>.
    s = re.sub(r"<p>", "\n\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    # Replace links with their href (HN wraps URLs in <a href="X" rel=...>X</a>;
    # take href so truncated display text doesn't lose the URL).
    def link_sub(m):
        href = m.group(1)
        return href
    s = re.sub(r'<a\s+href="([^"]+)"[^>]*>[^<]*</a>', link_sub, s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    # Some bodies put multiple top-level labels on a single line. Inject a
    # newline before each well-known label so the line-based parser sees them.
    s = re.sub(
        r"(?<!^)(?<![\n\r])\s+(?=(?:Location|Remote|Willing to relocate|"
        r"Email|E-mail|GitHub|LinkedIn|Website|Portfolio|Resume|R[eé]sum[eé]|"
        r"CV|Compensation|Salary|Visa)\s*:)",
        "\n", s,
    )
    return s


# Field aliases — the canonical label and the regexes (case-insensitive) that match it.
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
    """Return dict of label->raw value found in the comment body.

    Strategy: find lines like 'Label: value' (case-insensitive). Multi-line
    values are joined when a continuation line starts with whitespace or doesn't
    look like another label.
    """
    out = {}
    # Build one regex per canonical field that matches start-of-line label.
    line_label_re = re.compile(
        r"^\s*[*_-]*\s*([A-Za-z/é][A-Za-zé /\-]{1,40}?)\s*[*_-]*\s*[:\-–—]\s*(.*)$"
    )
    lines = text.split("\n")
    current_canonical = None
    current_value = []

    def flush():
        if current_canonical and current_value:
            v = " ".join(p.strip() for p in current_value if p.strip())
            v = v.strip()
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
            # Indented re-matches inside a Technologies block (e.g. "Languages:",
            # "Tools:", "Frameworks:") are sub-headers, not new top-level fields.
            is_indented = raw.startswith(" ") or raw.startswith("\t")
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
            # Continuation if: line is indented (sub-header or wrapped value),
            # OR the previous value is still empty (label-only line),
            # OR we're inside the technologies section (sub-headers are part of the stack).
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


URL_RE = re.compile(r"https?://[^\s<>()\[\]'\"]+")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
EMAIL_OBFUSCATED_RE = re.compile(
    r"([A-Za-z0-9._%+\-]+)\s*(?:\[at\]|\(at\)|\sat\s|@)\s*"
    r"([A-Za-z0-9.\-]+)\s*(?:\[dot\]|\(dot\)|\sdot\s|\.)\s*([A-Za-z]{2,})",
    re.IGNORECASE,
)


def find_email(text, label_value):
    if label_value:
        m = EMAIL_RE.search(label_value)
        if m:
            return m.group(0)
        m = EMAIL_OBFUSCATED_RE.search(label_value)
        if m:
            return f"{m.group(1)}@{m.group(2)}.{m.group(3)}"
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
    if "maybe" in s or "possibly" in s or "open" in s or "depending" in s or "depends" in s:
        return v.strip()
    return v.strip()


def parse_years(v, fulltext):
    """Return integer years if explicitly stated, else None."""
    if v:
        m = re.search(r"(\d{1,2})\s*\+?\s*(?:years?|yrs?|y\b)", v, re.IGNORECASE)
        if m:
            return m.group(1)
    # Look in full text for explicit phrasing only.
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
    r"\b(seeking freelancer|seeking work\b.*\bfreelance\b|"
    r"i'?m hiring|we'?re hiring|company is hiring|"
    r"looking to hire|seeking developers? to join)\b", re.IGNORECASE
)


def looks_like_candidate(text):
    """Heuristic: is this a candidate profile (vs. meta-comment / hiring post)?"""
    t = text.lower()
    if NOT_SEEKING_HINTS.search(t):
        return False
    # Strongest signal: presence of 'Location:' label.
    if re.search(r"^\s*location\s*:", text, re.IGNORECASE | re.MULTILINE):
        return True
    if re.search(r"^\s*remote\s*:", text, re.IGNORECASE | re.MULTILINE):
        return True
    if SEEKING_HINTS.search(text):
        # also require some shape — short replies like "looking for work" alone aren't profiles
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


def parse_comment(item):
    body_html = item.get("text") or ""
    text = html_to_text(body_html)
    if not text.strip():
        return None
    if not looks_like_candidate(text):
        return None

    fields = extract_fields(text)

    email = find_email(text, fields.get("email"))
    github = find_url(fields.get("github") or "", ["github.com"]) or find_url(text, ["github.com"])
    linkedin = find_url(fields.get("linkedin") or "", ["linkedin.com"]) or find_url(text, ["linkedin.com"])
    # Resume: take URL from label value, else any pdf/resume-looking URL.
    resume = None
    if fields.get("resume"):
        u = URL_RE.search(fields["resume"])
        if u:
            resume = u.group(0).rstrip(".,);")
        else:
            resume = fields["resume"].strip()
    if not resume:
        for url in URL_RE.findall(text):
            low = url.lower()
            if any(k in low for k in ("resume", "cv.pdf", "/cv", "résumé")):
                resume = url.rstrip(".,);")
                break
    # Website: prefer labeled value; exclude github/linkedin/resume hosts.
    website = None
    if fields.get("website"):
        u = URL_RE.search(fields["website"])
        if u:
            website = u.group(0).rstrip(".,);")
        else:
            website = fields["website"].strip()
    if website:
        low = website.lower()
        if any(k in low for k in ("github.com", "linkedin.com")):
            website = None

    skills_raw = fields.get("technologies") or ""
    if skills_raw:
        # Strip sub-section headers like "Frontend:" / "Languages:" that appear
        # mid-string when a multi-line technologies block was concatenated.
        cleaned = re.sub(
            r"\b(Frontend|Front-end|Backend|Back-end|Full[- ]?stack|"
            r"Languages|Databases|Database|"
            r"Infrastructure|Infra|DevOps|Cloud|Tools|Frameworks|Framework|"
            r"Mobile|AI[/ ]?LLMs?|ML|Data|Testing|CI[/ ]?CD|"
            r"Other|Misc|Currently learning)\s*:\s*",
            ", ", skills_raw, flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s+", " ", cleaned)
        # Split on commas, semicolons, pipes, or " and " — keep slashes intact
        # so CI/CD, AI/LLMs, react/redux survive.
        parts = re.split(r"[,;|]| and ", cleaned)
        skills = [p.strip(" .•-*\t") for p in parts if p.strip(" .•-*\t")]
        # Drop tokens that are clearly sentences or fragments.
        skills = [s for s in skills if 1 < len(s) < 60]
        skills_out = ";".join(skills) if skills else "unavailable"
    else:
        skills_out = "unavailable"

    location = (fields.get("location") or "").strip().rstrip(".") or None
    remote = normalize_remote(fields.get("remote"))
    relocate = normalize_relocate(fields.get("willing_to_relocate"))
    years = parse_years(fields.get("years_experience"), text)
    comp = (fields.get("compensation") or "").strip() or None

    return {
        "hn_username": item.get("by") or "unavailable",
        "name": "unavailable",  # never inferred
        "location": location or "unavailable",
        "remote": remote or "unavailable",
        "willing_to_relocate": relocate or "unavailable",
        "years_experience": years or "unavailable",
        "skills": skills_out,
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


def main():
    story = fetch_json(STORY_ID)
    kids = story.get("kids") or []
    print(f"Story: {story.get('title')}", file=sys.stderr)
    print(f"Top-level comments to fetch: {len(kids)}", file=sys.stderr)

    rows = []
    skipped_meta = 0
    failed = 0
    with ThreadPoolExecutor(max_workers=24) as pool:
        futures = {pool.submit(fetch_json, k): k for k in kids}
        for i, fut in enumerate(as_completed(futures), 1):
            kid = futures[fut]
            try:
                item = fut.result()
            except Exception as e:
                failed += 1
                print(f"[fetch error] {kid}: {e}", file=sys.stderr)
                continue
            if not item or item.get("deleted") or item.get("dead"):
                continue
            row = parse_comment(item)
            if row is None:
                skipped_meta += 1
                continue
            rows.append(row)
            if i % 100 == 0:
                print(f"  processed {i}/{len(kids)}", file=sys.stderr)

    print(f"Profiles extracted: {len(rows)}", file=sys.stderr)
    print(f"Skipped (meta/non-profile): {skipped_meta}", file=sys.stderr)
    print(f"Fetch failures: {failed}", file=sys.stderr)

    cols = ["hn_username", "name", "location", "remote", "willing_to_relocate",
            "years_experience", "skills", "compensation", "email", "github",
            "linkedin", "website", "resume", "hn_comment_url", "confidence", "notes"]

    out_path = "/Users/gpweins/recruiter-hn/candidates_may2026.csv"
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"Wrote {out_path}", file=sys.stderr)

    # Confidence breakdown
    from collections import Counter
    c = Counter(r["confidence"] for r in rows)
    print(f"Confidence: high={c['high']} medium={c['medium']} low={c['low']}", file=sys.stderr)


if __name__ == "__main__":
    main()

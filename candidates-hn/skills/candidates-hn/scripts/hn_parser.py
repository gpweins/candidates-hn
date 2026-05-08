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
LINE_LABEL_RE = re.compile(
    r"^\s*[*_-]*\s*([A-Za-z/é][A-Za-zé /\-]{1,40}?)\s*[*_-]*\s*[:\-–—]\s*(.*)$"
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
    s = re.sub(
        r"(?<!^)(?<![\n\r])\s+(?=(?:Location|Remote|Willing to relocate|"
        r"Email|E-mail|GitHub|LinkedIn|Website|Portfolio|Resume|R[eé]sum[eé]|"
        r"CV|Compensation|Salary|Visa)\s*:)",
        "\n", s,
    )
    return s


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
    lines = text.split("\n")
    current_canonical = None
    current_value = []

    def flush():
        if current_canonical and current_value:
            v = " ".join(p.strip() for p in current_value if p.strip()).strip()
            if v and current_canonical not in out:
                out[current_canonical] = v

    for raw in lines:
        m = LINE_LABEL_RE.match(raw)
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
    """Find the first URL in `value`. If host_substrings given, only match those hosts."""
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
        # Both yes-like and no-like words present (e.g. "yes for X, no for Y") —
        # don't try to normalize, return the raw value.
        if re.search(r"\bno\b", s):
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
        return None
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
    return ";".join(skills) if skills else None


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
        "name": "unavailable",
        "location": location or "unavailable",
        "remote": remote or "unavailable",
        "willing_to_relocate": relocate or "unavailable",
        "years_experience": years or "unavailable",
        "skills": split_skills(fields.get("technologies")) or "unavailable",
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

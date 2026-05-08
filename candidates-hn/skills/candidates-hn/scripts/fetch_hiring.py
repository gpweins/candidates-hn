#!/usr/bin/env python3
"""Fetch the 'Ask HN: Who wants to be hired?' thread for a given month
(or the latest if unspecified), parse each top-level comment, and write a CSV."""

import argparse
import csv
import json
import os
import re
import sys
import urllib.request
from collections import Counter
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


_MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"], 1)}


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
        month_num = _MONTHS.get(m.group(1))
        if month_num is None:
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
    if not algolia:
        raise LookupError("Algolia search returned no data.")
    return find_latest_story_id(algolia, target_month=month)


def default_out_path(directory, month_label):
    return os.path.join(directory, f"candidates_hiring_{month_label}.csv")


def run(story_id, out_path, max_workers=24, log=sys.stderr):
    story = fetch_json(story_id)
    if not story:
        raise LookupError(f"Story {story_id} returned no data (deleted or missing).")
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
            row = hn_parser.parse_comment(item)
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

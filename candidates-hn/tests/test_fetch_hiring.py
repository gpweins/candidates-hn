"""Tests for fetch_hiring.py — fixture-backed (no real network)."""
import csv
import io
import json
import pathlib
import sys
import tempfile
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
        with tempfile.TemporaryDirectory() as tmp:
            out_path = pathlib.Path(tmp) / "candidates.csv"
            with mock.patch.object(fetch_hiring, "fetch_json", side_effect=fake):
                fetch_hiring.run(story_id=47975570, out_path=str(out_path))
            with out_path.open() as f:
                rows = list(csv.DictReader(f))
        self.assertGreater(len(rows), 0)
        self.assertIn("hn_username", rows[0])
        self.assertIn("hn_comment_url", rows[0])
        usernames = {r["hn_username"] for r in rows}
        self.assertIn("munimdev", usernames)
        self.assertIn("PlasmaDiffusion", usernames)


if __name__ == "__main__":
    unittest.main()

"""Tests for fetch_freelancer.py — focused on the SEEKING WORK filter."""
import csv
import json
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).parent.parent
SCRIPTS = ROOT / "skills" / "candidates-hn" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import fetch_freelancer  # noqa: E402


class TestArgs(unittest.TestCase):
    def test_default_month_is_none(self):
        args = fetch_freelancer.parse_args([])
        self.assertIsNone(args.month)

    def test_month_flag(self):
        args = fetch_freelancer.parse_args(["--month", "2026-04"])
        self.assertEqual(args.month, "2026-04")

    def test_out_flag(self):
        args = fetch_freelancer.parse_args(["--out", "/tmp/x.csv"])
        self.assertEqual(args.out, "/tmp/x.csv")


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


class TestFindLatestStoryId(unittest.TestCase):
    def test_picks_most_recent_freelancer_thread_excluding_hiring(self):
        algolia = {
            "hits": [
                {
                    "objectID": "47000001",
                    "title": "Ask HN: Who is hiring? (May 2026)",
                    "created_at": "2026-05-01T15:00:00Z",
                },
                {
                    "objectID": "47000002",
                    "title": "Ask HN: Freelancer? Seeking freelancer? (May 2026)",
                    "created_at": "2026-05-01T15:00:01Z",
                },
                {
                    "objectID": "47000003",
                    "title": "Ask HN: Freelancer? Seeking freelancer? (April 2026)",
                    "created_at": "2026-04-01T15:00:00Z",
                },
            ]
        }
        sid, label = fetch_freelancer.find_latest_story_id(algolia)
        self.assertEqual(sid, 47000002)
        self.assertEqual(label, "2026-05")

    def test_target_month_lookup(self):
        algolia = {
            "hits": [
                {
                    "objectID": "47000002",
                    "title": "Ask HN: Freelancer? Seeking freelancer? (May 2026)",
                    "created_at": "2026-05-01T15:00:01Z",
                },
                {
                    "objectID": "47000003",
                    "title": "Ask HN: Freelancer? Seeking freelancer? (April 2026)",
                    "created_at": "2026-04-01T15:00:00Z",
                },
            ]
        }
        sid, label = fetch_freelancer.find_latest_story_id(algolia, target_month="2026-04")
        self.assertEqual(sid, 47000003)
        self.assertEqual(label, "2026-04")

    def test_no_matching_thread_raises(self):
        algolia = {"hits": [
            {"objectID": "1", "title": "Ask HN: Who is hiring? (May 2026)",
             "created_at": "2026-05-01T15:00:00Z"},
        ]}
        with self.assertRaises(LookupError):
            fetch_freelancer.find_latest_story_id(algolia)


class TestEndToEnd(unittest.TestCase):
    def test_writes_csv_with_only_seeking_work_rows(self):
        # Synthetic story + 3 comments: 1 SEEKING WORK, 1 SEEKING FREELANCER, 1 deleted.
        story = {
            "id": 99999,
            "title": "Ask HN: Freelancer? Seeking freelancer? (May 2026)",
            "kids": [101, 102, 103],
        }
        comments = {
            101: {
                "id": 101, "by": "alice",
                "text": "<p>SEEKING WORK<p>Location: Berlin<p>Remote: Yes"
                        "<p>Technologies: Rust<p>Email: alice@example.com",
            },
            102: {
                "id": 102, "by": "acme-corp",
                "text": "<p>SEEKING FREELANCER<p>We need a Rails dev urgently.",
            },
            103: {"id": 103, "deleted": True},
        }

        def fake_fetch(url_or_id):
            if url_or_id == 99999:
                return story
            return comments.get(url_or_id)

        with tempfile.TemporaryDirectory() as tmp:
            out_path = pathlib.Path(tmp) / "candidates.csv"
            with mock.patch.object(fetch_freelancer, "fetch_json", side_effect=fake_fetch):
                fetch_freelancer.run(story_id=99999, out_path=str(out_path))
            with out_path.open() as f:
                rows = list(csv.DictReader(f))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["hn_username"], "alice")
        self.assertEqual(rows[0]["location"], "Berlin")
        self.assertEqual(rows[0]["email"], "alice@example.com")


if __name__ == "__main__":
    unittest.main()

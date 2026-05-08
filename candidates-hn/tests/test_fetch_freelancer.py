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

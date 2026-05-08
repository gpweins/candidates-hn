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
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        self.assertIn("Location: China", lines)
        self.assertIn("Remote: Yes", lines)


class TestExtractFields(unittest.TestCase):
    def test_simple_labels(self):
        text = hn_parser.html_to_text(load_comment(48054667)["text"])
        f = hn_parser.extract_fields(text)
        self.assertEqual(f.get("location"), "Pakistan")
        self.assertEqual(f.get("willing_to_relocate"),
                         "Yes (UK, Europe, US; with sponsorship)")
        self.assertIn("Python", f.get("technologies", ""))

    def test_multisection_technologies(self):
        text = hn_parser.html_to_text(load_comment(48051197)["text"])
        f = hn_parser.extract_fields(text)
        techs = f.get("technologies", "")
        self.assertIn("React", techs)
        self.assertIn("Node.js", techs)
        self.assertIn("MySQL", techs)
        self.assertIn("TypeScript", techs)
        self.assertIn("Claude", techs)

    def test_jammed_labels(self):
        text = hn_parser.html_to_text(load_comment(48018831)["text"])
        f = hn_parser.extract_fields(text)
        self.assertEqual(f.get("location"), "China")
        self.assertTrue(f.get("remote", "").lower().startswith("yes"))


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
        self.assertEqual(row["github"], "unavailable")
        self.assertEqual(row["linkedin"], "unavailable")
        self.assertEqual(row["website"], "unavailable")

    def test_name_never_inferred(self):
        for cid in (48054667, 48055392, 48051197, 48052917, 48052157):
            row = hn_parser.parse_comment(load_comment(cid))
            self.assertEqual(row["name"], "unavailable",
                             f"comment {cid}: name should never be inferred")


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


if __name__ == "__main__":
    unittest.main()

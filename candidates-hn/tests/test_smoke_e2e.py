"""End-to-end smoke test against the live May 2026 thread.

Skipped by default (network + slow). Run explicitly with:
  CANDIDATES_HN_RUN_LIVE=1 python3 -m unittest discover -s candidates-hn/tests -p test_smoke_e2e.py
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

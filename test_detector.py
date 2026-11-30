"""Checks the detector against synthetic data with known, planted problems."""
import csv
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import detector  # noqa: E402
from generate_sample_data import Generator, COLUMNS  # noqa: E402

AS_OF = dt.datetime(2026, 11, 24, 9, 0)


def write_csv(path, text):
    path.write_text(text)
    return detector.load_issues(path)


class SyntheticExportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        g = Generator(AS_OF, seed=7).build()
        cls.tmp = tempfile.TemporaryDirectory()
        path = Path(cls.tmp.name) / "issues.csv"
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(g.rows)
        cls.planted, cls.healthy = g.planted, set(g.healthy)
        cls.config = detector.load_config(ROOT / "config.toml")
        cls.issues = detector.load_issues(path)
        cls.flags = detector.run_checks(cls.issues, cls.config, AS_OF)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def flagged(self, *checks):
        return {f.issue.key for f in self.flags if f.check in checks}

    def test_every_planted_problem_is_found(self):
        for check, keys in self.planted.items():
            with self.subTest(check=check):
                self.assertTrue(keys, f"no planted issues for {check}")
                self.assertEqual(set(keys) - self.flagged(check), set(), f"missed {check}")

    def test_no_healthy_issue_is_flagged(self):
        self.assertEqual({f.issue.key for f in self.flags} & self.healthy, set())

    def test_lookalikes_are_not_ghosts(self):
        ghosts = self.flagged("ghost_overdue", "ghost_approaching")
        self.assertEqual(set(self.planted["missing_description"]) & ghosts, set())

    def test_first_issue_in_a_burst_is_kept(self):
        for f in self.flags:
            if f.check == "duplicate_burst":
                anchor = f.detail.split()[2].rstrip(",")
                self.assertNotIn(anchor, self.flagged("duplicate_burst"))

    def test_digest_has_every_section(self):
        digest, _ = detector.build_digest(self.issues, self.flags, self.config, AS_OF)
        for heading in ("## Ghost issues", "### Due / overdue", "### Approaching due date",
                        "## Missing or incomplete required fields", "## Potential duplicates",
                        "## Automation debris", "## Top recurring problems", "## Recommended actions"):
            self.assertIn(heading, digest)


class ManyDatasetsTest(unittest.TestCase):
    """Same guarantees on 10 differently seeded datasets, so the results aren't a lucky draw."""

    def test_full_recall_and_no_false_positives(self):
        config = detector.load_config(ROOT / "config.toml")
        with tempfile.TemporaryDirectory() as tmp:
            for seed in (1, 2, 3, 4, 5, 11, 42, 99, 123, 2026):
                with self.subTest(seed=seed):
                    g = Generator(AS_OF, seed=seed).build()
                    path = Path(tmp) / f"{seed}.csv"
                    with open(path, "w", newline="") as f:
                        w = csv.DictWriter(f, fieldnames=COLUMNS)
                        w.writeheader()
                        w.writerows(g.rows)
                    flags = detector.run_checks(detector.load_issues(path), config, AS_OF)
                    self.assertEqual({f.issue.key for f in flags} & set(g.healthy), set())
                    for check, keys in g.planted.items():
                        found = {f.issue.key for f in flags if f.check == check}
                        self.assertEqual(set(keys) - found, set(), f"seed {seed} missed {check}")


class GhostRuleTest(unittest.TestCase):
    """The ghost rule needs BOTH conditions: due within 7 days (or overdue) AND no description."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = detector.load_config(ROOT / "config.toml")

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, due, description):
        text = ("Issue key,Issue Type,Summary,Description,Status,Creator,Assignee,Component,Due date,Created\n"
                f"OPS-1,Task,Update routing,{description},To Do,Sam,Sam,Forms,{due},2026-11-01 09:00\n")
        issues = write_csv(Path(self.tmp.name) / "one.csv", text)
        return [(f.check, f.detail) for f in detector.run_checks(issues, self.config, AS_OF)]

    def test_overdue_without_description(self):
        self.assertEqual(self.check("2026-11-21", ""), [("ghost_overdue", "Overdue by 3 days and Description is missing")])

    def test_due_today_without_description(self):
        self.assertEqual(self.check("2026-11-24", ""), [("ghost_overdue", "Due today and Description is missing")])

    def test_due_soon_without_description(self):
        self.assertEqual(self.check("2026-11-28", ""), [("ghost_approaching", "Due in 4 days and Description is missing")])

    def test_due_in_exactly_7_days_is_not_a_ghost(self):
        self.assertEqual([c for c, _ in self.check("2026-12-01", "")], ["missing_description"])

    def test_missing_description_with_no_due_date_is_not_a_ghost(self):
        self.assertEqual([c for c, _ in self.check("", "")], ["missing_description"])

    def test_due_soon_with_description_is_fine(self):
        self.assertEqual(self.check("2026-11-25", "Steps are in the brief"), [])


class JiraExportFormatTest(unittest.TestCase):
    def test_repeated_comment_and_label_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = ("Issue key,Issue Type,Summary,Description,Status,Creator,Created,Updated,Due Date,Comment,Comment,Labels,Labels\n"
                    "OPS-1,Task,Reminder: check sync,Auto reminder,To Do,Automation for Jira,01/Oct/26 9:00 AM,01/Oct/26 9:00 AM,,,,auto:sync-reminder,\n"
                    "OPS-2,Task,Reminder: check sync,Auto reminder,To Do,Automation for Jira,02/Oct/26 9:00 AM,03/Oct/26 9:00 AM,26/Nov/26,Looked at it,,,\n")
            issues = write_csv(Path(tmp) / "jira.csv", text)
        self.assertEqual(issues[0].rule, "sync-reminder")
        self.assertEqual(issues[1].comments, 1)
        self.assertEqual(issues[1].due, dt.date(2026, 11, 26))
        flags = detector.run_checks(issues, detector.load_config(ROOT / "config.toml"), AS_OF)
        untouched = {f.issue.key for f in flags if f.check == "untouched_automation"}
        self.assertEqual(untouched, {"OPS-1"})


if __name__ == "__main__":
    unittest.main()

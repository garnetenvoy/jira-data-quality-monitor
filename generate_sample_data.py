#!/usr/bin/env python3
"""Generate a synthetic Jira CSV export with planted ghost issues and data quality problems.

Everything in this file is fake. The planted problems are recorded in
sample_data/planted.json so the test suite can confirm the detector finds all
of them and flags nothing healthy.

Usage:
    python generate_sample_data.py                 # as of today
    python generate_sample_data.py --as-of 2026-11-24 --seed 7
"""
import argparse
import csv
import datetime as dt
import json
import random
from pathlib import Path

BOT = "Automation for Jira"
PEOPLE = ["Avery Chen", "Jordan Patel", "Sam Rivera", "Taylor Brooks", "Morgan Lee", "Casey Nguyen"]
PROJECTS = ["MKT", "WEB", "DATA"]
COMPONENTS = {
    "MKT": ["Email", "Campaigns", "Lists"],
    "WEB": ["Landing Pages", "Forms"],
    "DATA": ["CRM Sync", "Lead Routing", "Enrichment"],
}
# (rule name, summary template) for each project's automation rules
RULES = {
    "MKT": [("Create QA task on new campaign", "QA review: {campaign}"),
            ("Weekly list hygiene reminder", "List hygiene check: {list}")],
    "WEB": [("Create form test on page request", "Test form submission: {page}")],
    "DATA": [("Open ticket on sync error", "CRM sync error: {object} batch {n} failed"),
             ("Monthly dedupe review", "Dedupe review: {object}")],
}
FILL = {
    "campaign": ["Spring Webinar", "Product Launch Nurture", "Trade Show Follow-up",
                 "Customer Newsletter", "Win-back Sequence", "Partner Co-marketing"],
    "list": ["Newsletter Subscribers", "Event Attendees", "Trial Users", "EMEA Prospects"],
    "page": ["Demo Request", "Pricing", "Contact Sales", "Ebook Download"],
    "object": ["Leads", "Contacts", "Accounts", "Opportunities", "Campaign Members"],
}
HUMAN = {
    "MKT": ["Build nurture stream", "Update lead scoring weights", "Launch webinar invite sequence",
            "Refresh preference center", "Audit unsubscribe compliance", "Set up subject line A/B test",
            "Segment re-engagement audience", "Migrate legacy email templates"],
    "WEB": ["Add UTM capture to demo form", "Fix broken links on pricing page", "Build trade show landing page",
            "Update cookie consent banner", "Add progressive profiling to forms", "Speed up resources page"],
    "DATA": ["Map new industry picklist values", "Fix lead routing rules", "Backfill missing country codes",
             "Review enrichment match rate", "Merge duplicate accounts", "Document lifecycle stage definitions"],
}
AUDIENCES = ["EMEA", "APAC", "North America", "LATAM", "enterprise accounts", "SMB", "partners", "customers",
             "Q1 launch", "webinar registrants", "trial users", "sales team", "website refresh", "healthcare vertical"]
DESCRIPTIONS = [
    "Context: {s}. Acceptance criteria: changes reviewed in staging and signed off by the requester.",
    "Goal: {s}. Steps are in the linked brief. Done when QA passes and stakeholders are notified.",
    "Requested by the campaign team. Scope: {s}. Include before/after screenshots in a comment.",
]
COLUMNS = ["Issue key", "Issue Type", "Summary", "Description", "Status", "Reporter", "Creator", "Assignee",
           "Component", "Due date", "Created", "Updated", "Resolved", "Parent", "Time Spent",
           "Comment Count", "Status Changes", "Automation Rule"]
FMT = "%Y-%m-%d %H:%M"
CHECKS = ["ghost_overdue", "ghost_approaching", "missing_description", "missing_required_fields",
          "possible_duplicate", "duplicate_burst", "untouched_automation", "closed_no_work",
          "orphaned_subtask", "stale_in_progress"]


class Generator:
    def __init__(self, as_of: dt.datetime, seed: int):
        self.r = random.Random(seed)
        self.as_of = as_of
        self.rows = []
        self.counter = {p: 100 for p in PROJECTS}
        self.planted = {c: [] for c in CHECKS}
        self.healthy = []
        self.open_summaries = {p: set() for p in PROJECTS}

    # helpers -------------------------------------------------------------
    def days_ago(self, lo, hi):
        return self.as_of - dt.timedelta(days=self.r.uniform(lo, hi))

    def due_in(self, lo, hi):
        """A due date lo..hi calendar days from today (negative = overdue)."""
        return (self.as_of + dt.timedelta(days=self.r.randint(lo, hi))).replace(hour=17, minute=0)

    def recent_update(self, created, max_days):
        return max(created, self.as_of - dt.timedelta(days=self.r.uniform(0.1, max_days)))

    def describe(self, summary):
        return self.r.choice(DESCRIPTIONS).format(s=summary.lower())

    def auto_summary(self, template):
        values = {k: self.r.choice(v) for k, v in FILL.items()}
        values["n"] = self.r.randint(1000, 9999)
        return template.format(**values)

    def open_summary(self, project):
        """A summary no other open issue in the project uses, so duplicates only appear when planted."""
        for _ in range(200):
            s = f"{self.r.choice(HUMAN[project])} for {self.r.choice(AUDIENCES)}"
            if s not in self.open_summaries[project]:
                self.open_summaries[project].add(s)
                return s
        raise RuntimeError("ran out of unique summaries")

    def issue(self, project, *, summary, created, itype="Task", status="To Do", creator=None,
              description=None, assignee="", component="", due=None, updated=None, resolved=None,
              parent="", spent=0, comments=0, changes=0, rule=""):
        self.counter[project] += 1
        key = f"{project}-{self.counter[project]}"
        creator = creator or self.r.choice(PEOPLE)
        self.rows.append({
            "Issue key": key, "Issue Type": itype, "Summary": summary,
            "Description": self.describe(summary) if description is None else description,
            "Status": status, "Reporter": creator, "Creator": creator, "Assignee": assignee,
            "Component": component, "Due date": due.strftime(FMT) if due else "",
            "Created": created.strftime(FMT), "Updated": (updated or created).strftime(FMT),
            "Resolved": resolved.strftime(FMT) if resolved else "", "Parent": parent,
            "Time Spent": spent, "Comment Count": comments, "Status Changes": changes,
            "Automation Rule": rule,
        })
        return key

    def done_fields(self, created, min_days=1.5):
        resolved = min(created + dt.timedelta(days=self.r.uniform(min_days, 20)),
                       self.as_of - dt.timedelta(hours=1))
        return dict(status="Done", resolved=resolved, updated=resolved,
                    spent=self.r.randint(1, 16) * 1800)

    def safe_due(self):
        """Healthy open issues: no due date, or due more than a week out."""
        return self.due_in(10, 60) if self.r.random() < 0.5 else None

    # healthy issues --------------------------------------------------------
    def healthy_human(self, project, status=None):
        created = self.days_ago(5, 150)
        status = status or self.r.choices(["Done", "In Progress", "To Do"], [6, 2, 2])[0]
        if status != "Done" and len(self.open_summaries[project]) > 60:
            status = "Done"   # keep headroom so every open summary stays unique
        summary = (f"{self.r.choice(HUMAN[project])} for {self.r.choice(AUDIENCES)}"
                   if status == "Done" else self.open_summary(project))
        kw = dict(summary=summary, itype=self.r.choice(["Task", "Story", "Bug"]), status=status,
                  assignee=self.r.choice(PEOPLE), component=self.r.choice(COMPONENTS[project]),
                  created=created, comments=self.r.randint(1, 8), changes=self.r.randint(1, 5))
        if status == "Done":
            kw.update(self.done_fields(created), due=self.due_in(-60, -1) if self.r.random() < 0.4 else None)
        elif status == "In Progress":
            kw.update(updated=self.recent_update(created, 10), due=self.safe_due())
        else:
            kw.update(updated=created + (self.as_of - created) * self.r.random(), due=self.safe_due())
        key = self.issue(project, **kw)
        self.healthy.append(key)
        return key, status

    def healthy_automation(self, project):
        rule, template = self.r.choice(RULES[project])
        created = self.days_ago(5, 150)
        status = self.r.choices(["Done", "In Progress", "To Do"], [6, 2, 2])[0]
        kw = dict(summary=self.auto_summary(template), status=status, creator=BOT, rule=rule,
                  assignee=self.r.choice(PEOPLE), component=self.r.choice(COMPONENTS[project]),
                  created=created, comments=self.r.randint(1, 4), changes=self.r.randint(1, 4))
        if status == "Done":
            kw.update(self.done_fields(created, min_days=2))
        else:
            kw.update(updated=self.recent_update(created, 10), due=self.safe_due())
        self.healthy.append(self.issue(project, **kw))

    def healthy_subtask(self, parent_key, project):
        created = self.days_ago(1, 4)
        key = self.issue(project, summary="Follow-up: " + self.r.choice(HUMAN[project]).lower(),
                         itype="Sub-task", status=self.r.choice(["To Do", "In Progress"]), parent=parent_key,
                         assignee=self.r.choice(PEOPLE), component=self.r.choice(COMPONENTS[project]),
                         created=created, updated=self.recent_update(created, 3),
                         comments=self.r.randint(0, 3), changes=self.r.randint(0, 2))
        self.healthy.append(key)

    def human_open(self, project, **kw):
        """An open, human-created issue with a unique summary and all required fields."""
        created = kw.pop("created", self.days_ago(10, 40))
        base = dict(summary=self.open_summary(project), itype=self.r.choice(["Task", "Story", "Bug"]),
                    assignee=self.r.choice(PEOPLE), component=self.r.choice(COMPONENTS[project]),
                    created=created, updated=created + dt.timedelta(hours=4), comments=self.r.randint(0, 2))
        base.update(kw)
        return self.issue(project, **base)

    # planted problems ------------------------------------------------------
    def plant_ghosts(self, overdue, approaching):
        for _ in range(overdue):
            key = self.human_open(self.r.choice(PROJECTS), description="", due=self.due_in(-21, 0))
            self.planted["ghost_overdue"].append(key)
        for _ in range(approaching):
            key = self.human_open(self.r.choice(PROJECTS), description="", due=self.due_in(1, 6))
            self.planted["ghost_approaching"].append(key)

    def plant_ghost_lookalikes(self):
        """Issues that meet only ONE ghost condition. They must not be called ghosts."""
        for _ in range(4):   # missing description, but due 7+ days out or no due date: general data quality
            key = self.human_open(self.r.choice(PROJECTS), description="",
                                  due=self.r.choice([self.due_in(7, 30), None]))
            self.planted["missing_description"].append(key)
        for _ in range(6):   # due soon or overdue, but has a description: healthy
            key = self.human_open(self.r.choice(PROJECTS), due=self.due_in(-5, 6), comments=2, changes=1,
                                  status="In Progress", updated=self.recent_update(self.days_ago(10, 20), 2))
            self.healthy.append(key)

    def plant_duplicates(self, n):
        open_keys = [r for r in self.rows if not r["Resolved"] and r["Issue Type"] != "Sub-task"
                     and r["Creator"] != BOT and r["Description"]]
        for original in self.r.sample(open_keys, n):
            project = original["Issue key"].split("-")[0]
            words = original["Summary"].split()
            longest = max(range(len(words)), key=lambda k: len(words[k]))
            typo = " ".join(w[:3] + w[4:] if k == longest else w for k, w in enumerate(words))
            variant = self.r.choice([original["Summary"].lower(), original["Summary"] + ".",
                                     original["Summary"].replace(" for ", " for the ", 1), typo])
            created = max(dt.datetime.strptime(original["Created"], FMT) + dt.timedelta(days=self.r.uniform(1, 10)),
                          self.days_ago(2, 3))
            key = self.issue(project, summary=variant, itype=original["Issue Type"], assignee=self.r.choice(PEOPLE),
                             component=original["Component"], created=min(created, self.as_of - dt.timedelta(hours=2)),
                             comments=0)
            self.planted["possible_duplicate"].append(key)

    def plant_untouched(self, n):
        for _ in range(n):
            project = self.r.choice(PROJECTS)
            rule, template = self.r.choice(RULES[project])
            key = self.issue(project, summary=self.auto_summary(template), creator=BOT, rule=rule,
                             assignee=self.r.choice(PEOPLE), component=self.r.choice(COMPONENTS[project]),
                             created=self.days_ago(16, 90))
            self.planted["untouched_automation"].append(key)

    def plant_bursts(self, n_bursts):
        rule, _ = RULES["DATA"][0]
        for _ in range(n_bursts):
            obj = self.r.choice(FILL["object"])
            start = self.days_ago(1, 3)
            first = self.issue("DATA", summary=f"CRM sync error: {obj} batch {self.r.randint(1000, 9999)} failed",
                               creator=BOT, rule=rule, status="In Progress", assignee=self.r.choice(PEOPLE),
                               component="CRM Sync", created=start,
                               updated=start + dt.timedelta(hours=3), comments=2, changes=1)
            self.healthy.append(first)
            for i in range(self.r.randint(4, 6)):
                t = start + dt.timedelta(seconds=40 * (i + 1) + self.r.randint(0, 30))
                key = self.issue("DATA", summary=f"CRM sync error: {obj} batch {self.r.randint(1000, 9999)} failed",
                                 creator=BOT, rule=rule, assignee=self.r.choice(PEOPLE),
                                 component="CRM Sync", created=t)
                self.planted["duplicate_burst"].append(key)

    def plant_closed_no_work(self, n):
        for _ in range(n):
            project = self.r.choice(PROJECTS)
            rule, template = self.r.choice(RULES[project])
            created = self.days_ago(3, 60)
            resolved = created + dt.timedelta(minutes=self.r.uniform(2, 30))
            key = self.issue(project, summary=self.auto_summary(template), creator=BOT, rule=rule,
                             status="Done", assignee=self.r.choice(PEOPLE),
                             component=self.r.choice(COMPONENTS[project]), created=created,
                             updated=resolved, resolved=resolved, changes=1)
            self.planted["closed_no_work"].append(key)

    def plant_orphans(self, missing_parent, closed_parent):
        for i in range(missing_parent):
            project = self.r.choice(PROJECTS)
            created = self.days_ago(20, 80)
            key = self.issue(project, summary="Follow-up: " + self.r.choice(HUMAN[project]).lower(),
                             itype="Sub-task", parent=f"{project}-{9000 + i}",
                             assignee=self.r.choice(PEOPLE), created=created,
                             updated=created + dt.timedelta(days=1), comments=1)
            self.planted["orphaned_subtask"].append(key)
        for _ in range(closed_parent):
            project = self.r.choice(PROJECTS)
            parent, _ = self.healthy_human(project, status="Done")
            created = self.days_ago(20, 40)
            key = self.issue(project, summary="Follow-up: " + self.r.choice(HUMAN[project]).lower(),
                             itype="Sub-task", parent=parent, assignee=self.r.choice(PEOPLE),
                             created=created, updated=created + dt.timedelta(days=1), comments=1)
            self.planted["orphaned_subtask"].append(key)

    def plant_missing_fields(self, n):
        for i in range(n):
            no_assignee, no_component = [(True, True), (True, False), (False, True)][i % 3]
            key = self.human_open(self.r.choice(PROJECTS), created=self.days_ago(1, 6),
                                  itype=self.r.choice(["Task", "Story"]))
            row = self.rows[-1]
            row["Assignee"] = "" if no_assignee else row["Assignee"]
            row["Component"] = "" if no_component else row["Component"]
            self.planted["missing_required_fields"].append(key)

    def plant_stale(self, n):
        for _ in range(n):
            key = self.human_open(self.r.choice(PROJECTS), created=self.days_ago(60, 120), status="In Progress",
                                  updated=self.days_ago(35, 55), comments=self.r.randint(1, 3), changes=1)
            self.planted["stale_in_progress"].append(key)

    def build(self):
        open_parents = []
        for _ in range(380):
            project = self.r.choice(PROJECTS)
            key, status = self.healthy_human(project)
            if status != "Done":
                open_parents.append((key, project))
        for _ in range(60):
            self.healthy_automation(self.r.choice(PROJECTS))
        for key, project in self.r.sample(open_parents, min(20, len(open_parents))):
            self.healthy_subtask(key, project)
        self.plant_ghosts(overdue=9, approaching=7)
        self.plant_ghost_lookalikes()
        self.plant_duplicates(5)
        self.plant_untouched(18)
        self.plant_bursts(3)
        self.plant_closed_no_work(6)
        self.plant_orphans(missing_parent=4, closed_parent=3)
        self.plant_missing_fields(6)
        self.plant_stale(5)
        self.rows.sort(key=lambda r: r["Created"])
        return self


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as-of", default=dt.date.today().isoformat(), help="Date the export is 'taken' (YYYY-MM-DD)")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="sample_data")
    a = ap.parse_args()

    as_of = dt.datetime.fromisoformat(a.as_of).replace(hour=9, minute=0)
    g = Generator(as_of, a.seed).build()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "issues.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(g.rows)
    with open(out / "planted.json", "w", encoding="utf-8") as f:
        json.dump({"as_of": as_of.date().isoformat(), "seed": a.seed,
                   "planted": g.planted, "healthy": g.healthy}, f, indent=1)
    n_planted = sum(len(v) for v in g.planted.values())
    print(f"Wrote {len(g.rows)} issues ({n_planted} planted problems) to {out / 'issues.csv'}")


if __name__ == "__main__":
    main()

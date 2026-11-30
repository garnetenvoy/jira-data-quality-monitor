#!/usr/bin/env python3
"""Jira Data Quality Monitor: a weekly health report for a Jira project.

Read-only. It never changes Jira. It reads a CSV export, flags problems and
writes a digest with recommended actions:

  * Ghost issues: open issues due within 7 days, or already due or overdue,
    that still have no description, so nobody can act on them
  * Missing or incomplete required fields
  * Potential duplicates
  * Automation debris: tickets your automation rules create that nobody needs
  * Other anomalies: orphaned sub-tasks, stale In Progress work

Usage:
    python detector.py sample_data/issues.csv
    python detector.py export.csv --config config.toml --as-of 2026-11-24 --out reports
    python detector.py export.csv --slack --email    # delivery settings come from env vars
"""
import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import smtplib
import sys
import tomllib
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path

DATE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d",
                "%d/%b/%y %I:%M %p", "%d/%b/%Y %I:%M %p", "%d/%b/%y", "%m/%d/%Y %H:%M", "%m/%d/%Y")

# check id -> (report section, what it means)
CHECKS = {
    "ghost_overdue": ("Ghost issues", "Due today or overdue, and the Description is empty"),
    "ghost_approaching": ("Ghost issues", "Due within 7 days, and the Description is empty"),
    "missing_description": ("Required fields", "No description, but not due within 7 days (not a ghost yet)"),
    "missing_required_fields": ("Required fields", "Open issue missing fields required for its type"),
    "possible_duplicate": ("Duplicates", "Open issue with the same summary as an earlier open issue (ignoring case, punctuation, filler words and typos)"),
    "duplicate_burst": ("Automation debris", "Same rule created a near-identical issue minutes after another"),
    "untouched_automation": ("Automation debris", "Created by an automation and never touched since"),
    "closed_no_work": ("Automation debris", "Automation-created, then closed almost immediately with no work"),
    "orphaned_subtask": ("Other anomalies", "Open sub-task whose parent is missing or already closed"),
    "stale_in_progress": ("Other anomalies", "In Progress with no update for weeks"),
}
SECTIONS = ["Ghost issues", "Required fields", "Duplicates", "Automation debris", "Other anomalies"]
CONFIDENCE_ORDER = {"high": 0, "medium": 1, "low": 2}
FIELD_ALIASES = {
    "Component": ["Component", "Component/s", "Components"],
    "Due date": ["Due date", "Due Date", "Due"],
    "Description": ["Description"],
}
STOPWORDS = {"a", "an", "the", "for", "to", "of", "and", "on", "in"}

DEFAULT_CONFIG = {
    "automation": {"users": ["Automation for Jira", "Jira Automation"]},
    "thresholds": {"ghost_due_within_days": 7, "untouched_days": 14, "edit_grace_minutes": 60,
                   "burst_window_minutes": 10, "closed_fast_hours": 24, "stale_in_progress_days": 30,
                   "typo_similarity": 0.85},
    "required_fields": {},
    "report": {"max_rows_per_section": 25},
}


# --------------------------------------------------------------------------- data

@dataclass
class Issue:
    key: str
    type: str
    summary: str
    status: str
    creator: str
    created: dt.datetime
    updated: dt.datetime | None
    resolved: dt.datetime | None
    due: dt.date | None
    parent: str
    spent: int
    comments: int
    changes: int | None          # None when the export has no status-change column
    rule: str
    raw: dict = field(repr=False)

    @property
    def project(self):
        return self.key.split("-")[0]

    @property
    def is_open(self):
        return self.resolved is None and self.status.lower() not in ("done", "closed", "resolved", "cancelled")

    def get(self, name):
        for col in FIELD_ALIASES.get(name, [name]):
            if (self.raw.get(col) or "").strip():
                return self.raw[col].strip()
        return ""


@dataclass
class Flag:
    issue: Issue
    check: str
    confidence: str
    detail: str


def parse_date(value):
    value = (value or "").strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(value, fmt)
        except ValueError:
            pass
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def to_int(value, default=0):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def load_issues(path):
    """Read a Jira CSV export. Handles Jira's repeated 'Comment' and 'Labels' columns."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        return []
    header = [h.strip() for h in rows[0]]
    issues = []
    for row in rows[1:]:
        if not any(cell.strip() for cell in row):
            continue
        raw, comment_cells, labels = {}, 0, []
        for h, v in zip(header, row):
            v = v.strip()
            if h == "Comment":
                comment_cells += bool(v)
            elif h == "Labels":
                labels += v.split() if v else []
            else:
                raw.setdefault(h, v)
        created = parse_date(raw.get("Created"))
        if not raw.get("Issue key") or not created:
            continue
        rule = raw.get("Automation Rule", "")
        if not rule:  # fallback: tag rules with a label like auto:weekly-list-hygiene
            rule = next((l[5:] for l in labels if l.startswith("auto:")), "")
        due_raw = next((raw[c] for c in FIELD_ALIASES["Due date"] if raw.get(c)), "")
        due = parse_date(due_raw)
        issues.append(Issue(
            key=raw["Issue key"], type=raw.get("Issue Type", ""), summary=raw.get("Summary", ""),
            status=raw.get("Status", ""), creator=raw.get("Creator") or raw.get("Reporter", ""),
            created=created, updated=parse_date(raw.get("Updated")), resolved=parse_date(raw.get("Resolved")),
            due=due.date() if due else None,
            parent=raw.get("Parent") or raw.get("Parent id", ""), spent=to_int(raw.get("Time Spent")),
            comments=to_int(raw["Comment Count"]) if "Comment Count" in raw else comment_cells,
            changes=to_int(raw["Status Changes"]) if "Status Changes" in raw else None,
            rule=rule, raw=raw))
    return issues


def load_config(path):
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if path and Path(path).exists():
        with open(path, "rb") as f:
            user = tomllib.load(f)
        for section, values in user.items():
            config.setdefault(section, {}).update(values)
    return config


# --------------------------------------------------------------------------- checks

def normalize(summary):
    """Lowercase, drop punctuation and filler words, collapse numbers ('batch 4821' == 'batch 4822')."""
    s = re.sub(r"\d+", "#", summary.lower())
    words = re.findall(r"[a-z#]+", s)
    return " ".join(w for w in words if w not in STOPWORDS)


def same_summary(a, b, typo_similarity):
    """Same words (any order), or the same words except one that looks like a typo of the other."""
    ta, tb = a.split(), b.split()
    if sorted(ta) == sorted(tb):
        return True
    if len(ta) != len(tb):
        return False
    diffs = [(x, y) for x, y in zip(ta, tb) if x != y]
    return (len(diffs) == 1 and min(len(diffs[0][0]), len(diffs[0][1])) >= 5
            and difflib.SequenceMatcher(None, *diffs[0]).ratio() >= typo_similarity)


def human_age(delta):
    minutes = delta.total_seconds() / 60
    if minutes < 90:
        return f"{minutes:.0f} min"
    if minutes < 60 * 36:
        return f"{minutes / 60:.0f} hr"
    return f"{delta.days} days"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def run_checks(issues, config, as_of):
    t = config["thresholds"]
    bots = {u.lower() for u in config["automation"]["users"]}
    is_auto = lambda i: i.creator.lower() in bots
    by_key = {i.key: i for i in issues}
    today = as_of.date()
    flags = []

    def flag(issue, check, confidence, detail):
        flags.append(Flag(issue, check, confidence, detail))

    # 1. Ghost issues: BOTH conditions must hold (due soon or overdue AND no description)
    window = t["ghost_due_within_days"]
    for i in issues:
        if not i.is_open or i.get("Description"):
            continue
        if i.due is None:
            flag(i, "missing_description", "medium", "Description is missing (no due date set)")
            continue
        days = (i.due - today).days
        if days <= 0:
            when = "Due today" if days == 0 else f"Overdue by {plural(-days, 'day')}"
            flag(i, "ghost_overdue", "high", f"{when} and Description is missing")
        elif days < window:
            flag(i, "ghost_approaching", "high", f"Due in {plural(days, 'day')} and Description is missing")
        else:
            flag(i, "missing_description", "medium", f"Description is missing (due in {days} days)")

    # 2. Missing required fields on open issues
    for i in issues:
        missing = [f for f in config["required_fields"].get(i.type, []) if not i.get(f)]
        if missing and i.is_open:
            flag(i, "missing_required_fields", "medium", "Missing " + ", ".join(missing))

    # 3. Potential duplicates: open, human-created, same project and type, near-identical summary
    candidates = sorted((i for i in issues if i.is_open and not is_auto(i)
                         and i.type.lower().replace("-", "") != "subtask"), key=lambda i: i.created)
    seen = defaultdict(list)
    for i in candidates:
        norm = normalize(i.summary)
        for earlier, earlier_norm in seen[(i.project, i.type)]:
            if same_summary(norm, earlier_norm, t["typo_similarity"]):
                flag(i, "possible_duplicate", "medium", f"Looks like a duplicate of {earlier.key} (\"{earlier.summary}\")")
                break
        seen[(i.project, i.type)].append((i, norm))

    # 4. Automation debris: bursts of near-identical tickets from one rule
    burst = dt.timedelta(minutes=t["burst_window_minutes"])
    groups = defaultdict(list)
    for i in issues:
        if is_auto(i):
            groups[(i.rule or i.creator, i.project, normalize(i.summary))].append(i)
    for group in groups.values():
        group.sort(key=lambda i: i.created)
        anchor = prev = group[0]
        for i in group[1:]:
            if i.created - prev.created <= burst:
                flag(i, "duplicate_burst", "medium" if i.comments else "high",
                     f"Duplicate of {anchor.key}, created {human_age(i.created - anchor.created)} later")
            else:
                anchor = i
            prev = i

    # 5. Automation debris: created by a rule, never touched
    grace = dt.timedelta(minutes=t["edit_grace_minutes"])
    for i in issues:
        if not is_auto(i) or not i.is_open:
            continue
        age = as_of - i.created
        edited = i.updated is not None and (i.updated - i.created) > grace
        if age.days >= t["untouched_days"] and not (i.comments or (i.changes or 0) or edited):
            flag(i, "untouched_automation", "high", f"No activity in {age.days} days")

    # 6. Automation debris: opened and closed with no work
    fast = dt.timedelta(hours=t["closed_fast_hours"])
    for i in issues:
        if is_auto(i) and i.resolved and not i.spent and not i.comments and (i.resolved - i.created) <= fast:
            flag(i, "closed_no_work", "high",
                 f"Closed {human_age(i.resolved - i.created)} after creation, no time logged or comments")

    # 7. Orphaned sub-tasks
    for i in issues:
        if i.type.lower().replace("-", "") != "subtask" or not i.is_open:
            continue
        if not i.parent:
            flag(i, "orphaned_subtask", "medium", "No parent set")
        elif i.parent not in by_key:
            flag(i, "orphaned_subtask", "medium",
                 f"Parent {i.parent} not in this export (deleted, moved, or outside your filter)")
        elif not by_key[i.parent].is_open:
            flag(i, "orphaned_subtask", "high",
                 f"Parent {i.parent} is closed, sub-task still {i.status}")

    # 8. Stale In Progress
    for i in issues:
        if i.status.lower() == "in progress" and i.is_open:
            idle = as_of - (i.updated or i.created)
            if idle.days >= t["stale_in_progress_days"]:
                flag(i, "stale_in_progress", "medium", f"No update in {idle.days} days")

    return flags


# --------------------------------------------------------------------------- report

RECOMMENDATIONS = {
    "ghost_overdue": "Follow up with the assignees of {n} due or overdue issues that have no description: add context or close them.",
    "ghost_approaching": "Ask the owners of {n} issues due this week to add a description before the due date.",
    "missing_description": "Add descriptions to {n} open issues before they come due.",
    "missing_required_fields": "Fill in required fields on {n} open issues, and consider making those fields mandatory on the create screen.",
    "possible_duplicate": "Review {n} possible duplicates; link or close the extras.",
    "duplicate_burst": "Change the trigger on the rule creating duplicate bursts ({n} extra issues) so it fires once per incident, not once per event.",
    "untouched_automation": "{n} automation-created issues have never been touched. Check whether the rules creating them are still needed.",
    "closed_no_work": "{n} automation-created issues were closed within minutes. Those rules probably don't need to create tickets at all.",
    "orphaned_subtask": "Re-parent or close {n} orphaned sub-tasks.",
    "stale_in_progress": "Check in on {n} issues stuck In Progress, then move them back to To Do or close them.",
}


def build_digest(issues, flags, config, as_of, project_label="this project"):
    bots = {u.lower() for u in config["automation"]["users"]}
    by_check = defaultdict(list)
    for f in flags:
        by_check[f.check].append(f)
    count = lambda *checks: len({f.issue.key for c in checks for f in by_check[c]})
    ghosts, overdue, soon = count("ghost_overdue", "ghost_approaching"), count("ghost_overdue"), count("ghost_approaching")
    debris = count("duplicate_burst", "untouched_automation", "closed_no_work")
    flagged = len({f.issue.key for f in flags})
    max_rows = config["report"]["max_rows_per_section"]

    def table(fs, cols=("Issue", "Summary", "Why it was flagged", "Assignee")):
        fs = sorted(fs, key=lambda f: (CONFIDENCE_ORDER[f.confidence], f.issue.due or dt.date.max, f.issue.key))
        out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for f in fs[:max_rows]:
            i = f.issue
            out.append(f"| {i.key} | {i.summary.replace('|', '/')} | {f.detail.replace('|', '/')} | {i.get('Assignee') or '_unassigned_'} |")
        if len(fs) > max_rows:
            out.append(f"\n_{len(fs) - max_rows} more in `flags.csv`._")
        return out

    L = [f"# Jira Data Quality Report: {project_label}, week of {as_of:%B %d, %Y}", "",
         f"Scanned **{len(issues)} issues**. **{ghosts} ghost issues** ({overdue} due or overdue, {soon} due within "
         f"{config['thresholds']['ghost_due_within_days']} days), {debris} automation debris, and "
         f"{flagged - ghosts - debris} other data quality flags.", ""]

    # Ghost issues
    L += ["## Ghost issues", "",
          f"Open issues that are due soon or overdue but still have no description, so nobody can act on them. "
          f"Both conditions must be true.", "",
          f"### Due / overdue ({overdue})", ""]
    L += table(by_check["ghost_overdue"]) if overdue else ["None this week."]
    L += ["", f"### Approaching due date ({soon})", ""]
    L += table(by_check["ghost_approaching"]) if soon else ["None this week."]

    # Required fields
    req = by_check["missing_required_fields"] + by_check["missing_description"]
    L += ["", f"## Missing or incomplete required fields ({len({f.issue.key for f in req})})", ""]
    L += table(req) if req else ["None this week."]

    # Duplicates
    dupes = by_check["possible_duplicate"]
    L += ["", f"## Potential duplicates ({len(dupes)})", ""]
    L += table(dupes) if dupes else ["None this week."]

    # Automation debris, ranked by rule
    debris_flags = by_check["duplicate_burst"] + by_check["untouched_automation"] + by_check["closed_no_work"]
    L += ["", f"## Automation debris ({debris})", "",
          "Tickets automation rules created that nobody needed. Deleting them cleans up this week; fixing the rule stops it next week.", ""]
    if debris_flags:
        rules = defaultdict(Counter)
        for f in debris_flags:
            rules[f.issue.rule or f"(unnamed rule, created by {f.issue.creator})"][f.check] += 1
        L += ["| Automation rule | Debris issues | Main problem |", "|---|---:|---|"]
        for name, c in sorted(rules.items(), key=lambda kv: -sum(kv[1].values())):
            L.append(f"| {name} | {sum(c.values())} | {CHECKS[c.most_common(1)[0][0]][1]} |")
    else:
        L.append("None this week.")

    # Other anomalies
    other = by_check["orphaned_subtask"] + by_check["stale_in_progress"]
    L += ["", f"## Other anomalies ({len(other)})", ""]
    L += table(other) if other else ["None this week."]

    # Top recurring problems
    L += ["", "## Top recurring problems", "", "| Problem | Issues | Most affected component |", "|---|---:|---|"]
    ranked = sorted(((c, len(fs)) for c, fs in by_check.items() if fs), key=lambda x: -x[1])
    for check, n in ranked[:5]:
        comp = Counter(f.issue.get("Component") or "(none)" for f in by_check[check]).most_common(1)[0][0]
        L.append(f"| {CHECKS[check][1]} | {n} | {comp} |")

    # Recommended actions
    L += ["", "## Recommended actions", ""]
    urgent = ("ghost_overdue", "ghost_approaching")   # time-sensitive, so always first
    actions = [x for x in ranked if x[0] in urgent] + [x for x in ranked if x[0] not in urgent]
    for n_, (check, n) in enumerate(actions, 1):
        L.append(f"{n_}. {RECOMMENDATIONS[check].format(n=n)}")
    if not ranked:
        L.append("Nothing to do this week.")
    L += ["", f"_Read-only report generated {dt.datetime.now():%Y-%m-%d %H:%M} by jira-data-quality-monitor. No issues were changed._", ""]

    summary = {"scanned": len(issues), "flagged": flagged, "ghosts": ghosts, "overdue": overdue,
               "approaching": soon, "debris": debris}
    return "\n".join(L), summary


def write_flags_csv(flags, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Issue key", "Summary", "Section", "Check", "Confidence", "Detail", "Assignee", "Due date",
                    "Creator", "Automation Rule"])
        for fl in sorted(flags, key=lambda x: (SECTIONS.index(CHECKS[x.check][0]), x.check, x.issue.key)):
            i = fl.issue
            w.writerow([i.key, i.summary, CHECKS[fl.check][0], fl.check, fl.confidence, fl.detail,
                        i.get("Assignee"), i.due or "", i.creator, i.rule])


# --------------------------------------------------------------------------- delivery

def short_summary(s, as_of):
    return (f"*Jira Data Quality Report, week of {as_of:%b %d}*\n"
            f"{s['ghosts']} ghost issues ({s['overdue']} due or overdue, {s['approaching']} due this week), "
            f"{s['debris']} automation debris, {s['flagged'] - s['ghosts'] - s['debris']} other flags "
            f"across {s['scanned']} issues.")


def require_env(*names):
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        sys.exit(f"Missing environment variables: {', '.join(missing)}")


def send_slack(text):
    require_env("SLACK_WEBHOOK_URL")
    req = urllib.request.Request(os.environ["SLACK_WEBHOOK_URL"], data=json.dumps({"text": text}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20).read()


def send_email(subject, body):
    require_env("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "REPORT_TO")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.environ.get("REPORT_FROM", os.environ["SMTP_USER"])
    msg["To"] = os.environ["REPORT_TO"]
    msg.set_content(body)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587))) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(msg)


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export", help="Jira CSV export")
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--as-of", help="Treat this date as 'today' (YYYY-MM-DD). Default: now")
    ap.add_argument("--project", default="this project", help="Name shown in the report title")
    ap.add_argument("--out", default="reports", help="Folder for digest.md and flags.csv")
    ap.add_argument("--slack", action="store_true", help="Post a summary to SLACK_WEBHOOK_URL")
    ap.add_argument("--email", action="store_true", help="Email the digest using SMTP_* env vars")
    a = ap.parse_args()

    as_of = dt.datetime.fromisoformat(a.as_of) if a.as_of else dt.datetime.now()
    config = load_config(a.config)
    issues = load_issues(a.export)
    flags = run_checks(issues, config, as_of)
    digest, s = build_digest(issues, flags, config, as_of, a.project)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "digest.md").write_text(digest, encoding="utf-8")
    write_flags_csv(flags, out / "flags.csv")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(digest)

    print(f"Scanned {s['scanned']} issues: {s['ghosts']} ghost issues ({s['overdue']} due/overdue, "
          f"{s['approaching']} approaching), {s['debris']} automation debris, "
          f"{s['flagged'] - s['ghosts'] - s['debris']} other flags. Report: {out / 'digest.md'}")
    if a.slack:
        send_slack(short_summary(s, as_of))
    if a.email:
        send_email(f"Jira data quality: {s['ghosts']} ghost issues this week", digest)


if __name__ == "__main__":
    main()

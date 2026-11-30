# Jira Data Quality Monitor

![Weekly data quality report](https://github.com/YOUR-USERNAME/jira-data-quality-monitor/actions/workflows/weekly-report.yml/badge.svg)

**A weekly, read-only health report for a Jira project. It finds the issues nobody can act on before they come due.**

Bad Jira data fails quietly. A task is due Friday and has no description, so the assignee guesses or it slips. Automation rules create tickets nobody opens. Duplicates split the work, and the reporting built on top of all of it drifts.

This project catches those problems every Tuesday and sends a prioritized report with recommended fixes. It comes in two versions that follow the same rules:

- **[`rovo-agent/`](rovo-agent/)**: a Rovo AI agent plus a Jira Automation schedule that runs it weekly and emails the report. No code.
- **[`detector.py`](detector.py)**: a tested Python version that runs on any Jira CSV export, scheduled here with GitHub Actions.

## Why I built this

I built the Rovo agent version at work. It scans our team's Jira project and emails me a data quality report every Tuesday. Its first scan found **50 ghost issues**. I followed up with each assignee, and deleted the ones that weren't needed.

This repo is a rebuilt, shareable version: the agent instructions with company details removed, and a Python version tested on synthetic data so anyone can run it.

## Ghost issues

A ghost issue is due soon, or already due, but still has too little information for anyone to act on. An issue counts as a ghost issue only when **both** are true:

| Condition | |
|---|---|
| Due in fewer than 7 calendar days, **or** due today or overdue | **and** |
| The Description field is empty | |

Ghost issues are reported in two groups, each with a reason such as *"Overdue by 3 days and Description is missing"*:

- **Due / overdue:** needs attention today
- **Approaching due date:** there's still time to add context

An issue missing a description but due more than 7 days out is reported as a general data quality issue, not a ghost issue. The rule needs both conditions so the report doesn't cry wolf.

## Everything it checks

| Report section | Check | Flags an open issue when... |
|---|---|---|
| Ghost issues | `ghost_overdue` | Due today or overdue, and no description |
| | `ghost_approaching` | Due within 7 days, and no description |
| Required fields | `missing_description` | No description, but not due within 7 days |
| | `missing_required_fields` | Missing fields required for its issue type (you choose them) |
| Duplicates | `possible_duplicate` | Same summary as an earlier open issue, ignoring case, punctuation, filler words and single-word typos |
| Automation debris | `duplicate_burst` | One automation rule created near-identical tickets minutes apart |
| | `untouched_automation` | An automation created it and nobody has touched it in 14+ days |
| | `closed_no_work` | An automation created it and it was closed within minutes, with no work |
| Other anomalies | `orphaned_subtask` | A sub-task's parent is missing or already closed |
| | `stale_in_progress` | It has said "In Progress" for 30+ days with no update |

Every threshold is in [`config.toml`](config.toml). The tool is **read-only**: it never changes Jira.

## Sample report

From [`reports/sample_digest.md`](reports/sample_digest.md), run on 553 synthetic issues:

> Scanned **553 issues**. **16 ghost issues** (9 due or overdue, 7 due within 7 days), 38 automation debris, and 27 other data quality flags.
>
> **Due / overdue**
>
> | Issue | Summary | Why it was flagged |
> |---|---|---|
> | MKT-261 | Refresh preference center for trial users | Overdue by 21 days and Description is missing |
> | DATA-250 | Review enrichment match rate for customers | Overdue by 19 days and Description is missing |
>
> **Recommended actions**
> 1. Follow up with the assignees of 9 due or overdue issues that have no description: add context or close them.
> 2. Ask the owners of 7 issues due this week to add a description before the due date.
> 3. 18 automation-created issues have never been touched. Check whether the rules creating them are still needed.

The full report also ranks automation rules by how much clutter they create, so you can fix a rule once instead of deleting its tickets every week.

## Run it

Requires Python 3.11+. No packages to install.

```bash
git clone https://github.com/YOUR-USERNAME/jira-data-quality-monitor.git
cd jira-data-quality-monitor

python generate_sample_data.py              # creates sample_data/issues.csv
python detector.py sample_data/issues.csv   # writes reports/digest.md and reports/flags.csv
```

### On your own Jira

1. In Jira, run a filter for your project (e.g. `project = ABC AND created >= -180d`) and choose **Export → CSV (all fields)**.
2. Save it somewhere the repo ignores, like `exports/my-jira.csv`.
3. In `config.toml`, set your required fields per issue type and the account your automation rules run as.
4. Run `python detector.py exports/my-jira.csv --project "ABC"`.

To see which rule created each automation ticket, add a label like `auto:weekly-list-hygiene` in each rule's "Create issue" action. The detector reads those labels.

### Use the Rovo agent instead

See [`rovo-agent/automation-setup.md`](rovo-agent/automation-setup.md). You create the agent, then add a Jira Automation rule: **Scheduled (Tuesdays) → Use agent → Send email** with `{{agentResponse}}`.

### Get the Python report delivered

The GitHub Action in [`.github/workflows/weekly-report.yml`](.github/workflows/weekly-report.yml) runs the tests and builds the report every Tuesday morning. To send it somewhere, add repo secrets and pass a flag:

| Flag | Environment variables |
|---|---|
| `--slack` | `SLACK_WEBHOOK_URL` |
| `--email` | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_TO`, optional `REPORT_FROM` |

## How it's tested

`generate_sample_data.py` builds a realistic export with problems planted among healthy issues, including look-alikes that meet only one ghost condition. The tests check, on 10 differently seeded datasets, that the detector **finds every planted problem and flags zero healthy issues**. They also cover the ghost rule's edge cases: due today, due in exactly 7 days, and no due date.

```bash
python -m unittest discover -s tests -v
```

## Project layout

```
detector.py               checks, report and delivery
generate_sample_data.py   synthetic Jira export with planted problems
config.toml               thresholds, required fields, automation accounts
rovo-agent/               agent instructions and Jira Automation setup
tests/                    recall, false-positive and edge-case tests
reports/                  sample output
.github/workflows/        weekly scheduled run
```

## What's next

- Pull issues straight from the Jira Cloud REST API instead of a CSV export
- Track week-over-week counts, so the report shows whether fixes are working
- A Salesforce mode: the same checks for Leads and Tasks

## License

MIT

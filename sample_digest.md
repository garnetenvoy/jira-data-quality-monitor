# Jira Data Quality Report: Sample Marketing Ops project, week of November 24, 2026

Scanned **553 issues**. **16 ghost issues** (9 due or overdue, 7 due within 7 days), 38 automation debris, and 27 other data quality flags.

## Ghost issues

Open issues that are due soon or overdue but still have no description, so nobody can act on them. Both conditions must be true.

### Due / overdue (9)

| Issue | Summary | Why it was flagged | Assignee |
|---|---|---|---|
| MKT-261 | Refresh preference center for trial users | Overdue by 21 days and Description is missing | Avery Chen |
| DATA-250 | Review enrichment match rate for customers | Overdue by 19 days and Description is missing | Morgan Lee |
| WEB-255 | Build trade show landing page for trial users | Overdue by 19 days and Description is missing | Sam Rivera |
| DATA-251 | Document lifecycle stage definitions for partners | Overdue by 18 days and Description is missing | Morgan Lee |
| MKT-260 | Build nurture stream for website refresh | Overdue by 18 days and Description is missing | Sam Rivera |
| MKT-263 | Migrate legacy email templates for SMB | Overdue by 18 days and Description is missing | Sam Rivera |
| MKT-262 | Set up subject line A/B test for enterprise accounts | Overdue by 12 days and Description is missing | Sam Rivera |
| DATA-249 | Merge duplicate accounts for Q1 launch | Overdue by 7 days and Description is missing | Taylor Brooks |
| MKT-259 | Migrate legacy email templates for trial users | Overdue by 4 days and Description is missing | Morgan Lee |

### Approaching due date (7)

| Issue | Summary | Why it was flagged | Assignee |
|---|---|---|---|
| DATA-254 | Map new industry picklist values for North America | Due in 1 day and Description is missing | Casey Nguyen |
| WEB-256 | Update cookie consent banner for partners | Due in 1 day and Description is missing | Taylor Brooks |
| DATA-253 | Document lifecycle stage definitions for webinar registrants | Due in 2 days and Description is missing | Taylor Brooks |
| DATA-252 | Merge duplicate accounts for trial users | Due in 3 days and Description is missing | Morgan Lee |
| DATA-256 | Map new industry picklist values for LATAM | Due in 3 days and Description is missing | Casey Nguyen |
| MKT-264 | Audit unsubscribe compliance for website refresh | Due in 3 days and Description is missing | Taylor Brooks |
| DATA-255 | Merge duplicate accounts for partners | Due in 5 days and Description is missing | Taylor Brooks |

## Missing or incomplete required fields (10)

| Issue | Summary | Why it was flagged | Assignee |
|---|---|---|---|
| WEB-257 | Add progressive profiling to forms for LATAM | Description is missing (due in 12 days) | Sam Rivera |
| WEB-259 | Add progressive profiling to forms for website refresh | Description is missing (due in 25 days) | Taylor Brooks |
| MKT-265 | Audit unsubscribe compliance for enterprise accounts | Description is missing (due in 29 days) | Sam Rivera |
| DATA-292 | Backfill missing country codes for partners | Missing Assignee | _unassigned_ |
| DATA-293 | Fix lead routing rules for webinar registrants | Missing Component | Taylor Brooks |
| MKT-279 | Build nurture stream for LATAM | Missing Assignee, Component | _unassigned_ |
| MKT-280 | Audit unsubscribe compliance for SMB | Missing Assignee | _unassigned_ |
| WEB-258 | Build trade show landing page for LATAM | Description is missing (no due date set) | Morgan Lee |
| WEB-274 | Build trade show landing page for SMB | Missing Assignee, Component | _unassigned_ |
| WEB-275 | Add UTM capture to demo form for LATAM | Missing Component | Jordan Patel |

## Potential duplicates (5)

| Issue | Summary | Why it was flagged | Assignee |
|---|---|---|---|
| DATA-260 | Review enrichment match rate for the sales team | Looks like a duplicate of DATA-259 ("Review enrichment match rate for sales team") | Sam Rivera |
| DATA-261 | document lifecycle stage definitions for emea | Looks like a duplicate of DATA-202 ("Document lifecycle stage definitions for EMEA") | Morgan Lee |
| MKT-268 | set up subject line a/b test for emea | Looks like a duplicate of MKT-162 ("Set up subject line A/B test for EMEA") | Casey Nguyen |
| MKT-269 | Segment re-engagement audience for sales team. | Looks like a duplicate of MKT-115 ("Segment re-engagement audience for sales team") | Casey Nguyen |
| WEB-261 | Update cookie conent banner for North America | Looks like a duplicate of WEB-135 ("Update cookie consent banner for North America") | Avery Chen |

## Automation debris (38)

Tickets automation rules created that nobody needed. Deleting them cleans up this week; fixing the rule stops it next week.

| Automation rule | Debris issues | Main problem |
|---|---:|---|
| Open ticket on sync error | 19 | Same rule created a near-identical issue minutes after another |
| Create form test on page request | 8 | Created by an automation and never touched since |
| Create QA task on new campaign | 6 | Created by an automation and never touched since |
| Monthly dedupe review | 3 | Created by an automation and never touched since |
| Weekly list hygiene reminder | 2 | Created by an automation and never touched since |

## Other anomalies (12)

| Issue | Summary | Why it was flagged | Assignee |
|---|---|---|---|
| DATA-289 | Follow-up: backfill missing country codes | Parent DATA-288 is closed, sub-task still To Do | Sam Rivera |
| DATA-291 | Follow-up: document lifecycle stage definitions | Parent DATA-290 is closed, sub-task still To Do | Casey Nguyen |
| WEB-273 | Follow-up: build trade show landing page | Parent WEB-272 is closed, sub-task still To Do | Sam Rivera |
| DATA-287 | Follow-up: review enrichment match rate | Parent DATA-9000 not in this export (deleted, moved, or outside your filter) | Casey Nguyen |
| DATA-294 | Map new industry picklist values for partners | No update in 36 days | Jordan Patel |
| MKT-278 | Follow-up: audit unsubscribe compliance | Parent MKT-9003 not in this export (deleted, moved, or outside your filter) | Casey Nguyen |
| MKT-281 | Update lead scoring weights for SMB | No update in 41 days | Avery Chen |
| MKT-282 | Audit unsubscribe compliance for Q1 launch | No update in 34 days | Sam Rivera |
| MKT-283 | Migrate legacy email templates for partners | No update in 35 days | Avery Chen |
| WEB-270 | Follow-up: speed up resources page | Parent WEB-9001 not in this export (deleted, moved, or outside your filter) | Morgan Lee |
| WEB-271 | Follow-up: update cookie consent banner | Parent WEB-9002 not in this export (deleted, moved, or outside your filter) | Jordan Patel |
| WEB-276 | Fix broken links on pricing page for sales team | No update in 36 days | Casey Nguyen |

## Top recurring problems

| Problem | Issues | Most affected component |
|---|---:|---|
| Created by an automation and never touched since | 18 | Campaigns |
| Same rule created a near-identical issue minutes after another | 14 | CRM Sync |
| Due today or overdue, and the Description is empty | 9 | CRM Sync |
| Due within 7 days, and the Description is empty | 7 | CRM Sync |
| Open sub-task whose parent is missing or already closed | 7 | (none) |

## Recommended actions

1. Follow up with the assignees of 9 due or overdue issues that have no description: add context or close them.
2. Ask the owners of 7 issues due this week to add a description before the due date.
3. 18 automation-created issues have never been touched. Check whether the rules creating them are still needed.
4. Change the trigger on the rule creating duplicate bursts (14 extra issues) so it fires once per incident, not once per event.
5. Re-parent or close 7 orphaned sub-tasks.
6. Fill in required fields on 6 open issues, and consider making those fields mandatory on the create screen.
7. 6 automation-created issues were closed within minutes. Those rules probably don't need to create tickets at all.
8. Review 5 possible duplicates; link or close the extras.
9. Check in on 5 issues stuck In Progress, then move them back to To Do or close them.
10. Add descriptions to 4 open issues before they come due.

_Read-only report generated 2026-11-30 15:07 by jira-data-quality-monitor. No issues were changed._

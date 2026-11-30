# Scheduling the Rovo agent with Jira Automation

This rule runs the agent every Tuesday morning and emails you its health report.
Setup takes about 10 minutes. You need permission to create automation rules
in the project, and Rovo enabled on your Atlassian site.

## 1. Create the agent

1. Open Rovo (or Rovo Studio) and create a new agent.
2. Name it something like *Jira Data Quality Assistant*.
3. Paste the instructions from [`agent-instructions.md`](agent-instructions.md) and fill in your placeholders.
4. Give it read access to Jira only. The instructions forbid changes, and read-only access enforces that.

## 2. Create the automation rule

Go to **Project settings → Automation → Create rule** and build this:

| Step | Component | Settings |
|---|---|---|
| Trigger | **Scheduled** | Every week, Tuesday, 8:00 AM, your time zone |
| Action | **Use agent** | Agent: *Jira Data Quality Assistant*. Prompt: see below |
| Action | **Send email** | To: yourself (or the team's list). Subject: `[PROJECT] data quality report`. Body: `{{agentResponse}}` |

**Prompt for the Use agent action:**

```
Generate this week's data quality health report for [PROJECT].
Follow the "Weekly health report" structure in your instructions.
List ghost issues first, split into Due / overdue and Approaching due date,
with the reason for each. End with recommended actions, most urgent first.
```

## 3. Test it

Click **Run rule** to trigger it once, then check your inbox and the rule's audit log.

## Tips

- **Email formatting.** `{{agentResponse}}` returns rich text by default. If the email comes through as one block of text, set the email's content format to *Plain text*, which keeps paragraph breaks.
- **Empty responses.** Keep the agent advisory. If an agent tries to call a tool that changes data during an automation run, the run can end without a text response, leaving the email blank.
- **Keep it narrow.** Scope the prompt to one project. Smaller scope means faster runs and more specific findings.

## Rovo agent or Python script?

| | Rovo agent | `detector.py` |
|---|---|---|
| Runs | Inside Jira, on a schedule | Anywhere Python runs (GitHub Actions here) |
| Input | Live Jira data | A CSV export |
| Strength | Reads descriptions and context; can suggest field values and answer questions | Same results every run; testable; free |
| Best for | Day-to-day assistant plus a weekly digest | Auditable checks, CI, teams without Rovo |

They follow the same ghost issue rule. Use the agent for judgment calls and the script for repeatable checks.

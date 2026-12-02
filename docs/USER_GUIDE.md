# User guide

## What to ask

The agent is at its best with questions a senior colleague could answer if they had read
everything. It is worst with questions that have no evidence behind them.

**Portfolio**
- Which customers need my attention today
- Analyse my portfolio and predict renewal risks
- Where is my revenue at risk concentrated
- Which accounts have no documented outcomes

**One account**
- Tell me everything I need to know about this customer
- Prepare me for my next meeting with them
- Why is adoption declining
- What am I missing on this account
- What would an experienced Customer Success Director do here

**Work**
- Build an implementation plan for this enterprise customer
- Prepare a QBR using the latest customer data
- Draft the escalation update for the CIO
- Find expansion opportunities across my portfolio

## How to get good answers

**Name the account.** "Why is adoption declining at Northwind" retrieves far better than
"why is adoption declining".

**State the decision you face.** "Should I escalate this internally" gets a better answer
than "what do you think". The agent reasons toward decisions.

**Ask for the disconfirming case.** "What would change your recommendation" and "what am I
missing" are first class questions and the agent answers them specifically.

**Challenge it.** Push back on a conclusion and it will either defend it with evidence or
change it. If it changes its mind with no new evidence, the original answer was weak.

## Reading the output

Every analytical answer follows the same contract:

```
<the answer, in one or two sentences>
Why: <drivers, with evidence>
Recommended action: <action, owner, date, expected effect>
Watch for: <what would change this>
Gaps: <only when material>
```

**`Gaps` is the most valuable section.** It tells you what the agent does not know. An
answer with no gaps on a thin evidence base should make you suspicious.

**Citations.** Material claims carry `[E1]` style references to retrieved evidence. The
system verifies these: it will tell you if the answer cited something that does not exist,
and it flags material claims that carry no citation.

**Conflicts.** When documents disagree, the agent says so and ranks the sources by
authority and recency rather than silently picking one.

## Commands

```
cxagent brief                     daily portfolio briefing
cxagent ask "<question>" [--account ACC-1001]
cxagent account ACC-1001          full intelligence view
cxagent playbook renewal-motion --account ACC-1001
cxagent approvals list            pending approvals
cxagent approvals approve --id apr_xxx --approver you
cxagent audit verify              check the audit chain
cxagent doctor                    what is configured and reachable
cxagent ingest ./docs --account ACC-1001
cxagent serve                     HTTP API on :8000
```

Add `--json` to any command for machine readable output.

## Playbooks

Eleven are included: handover, onboarding recovery, adoption decline, escalation response,
QBR preparation, renewal motion, churn save, expansion discovery, portfolio review and
offboarding. Each is a YAML file in `playbooks/` that you can read, edit and version.

```bash
cxagent playbook qbr-preparation --account ACC-1001
```

Write your own by copying an existing one. The format is documented in
`playbooks/README.md`. Every step runs through governance, so a playbook cannot do anything
your autonomy level does not permit.

## Autonomy levels

| Level | The agent will | Use when |
|---|---|---|
| `advisor` | Read and recommend only | New, or on regulated accounts |
| `copilot` | Prepare drafts, plans and packs for you to review (**default**) | Daily work |
| `operator` | Execute actions you approve, including external ones | Your policies are defined |
| `autopilot` | Run a named allowlist of low risk internal workflows unattended | Monitoring and hygiene |

Change it in `config/agent.yaml`. Irreversible, financial, contractual and customer visible
actions always require explicit approval regardless of level.

## Approvals

When the agent needs permission, it creates a request bound to that exact action and that
exact payload. You cannot approve your own request, and an approved draft cannot be
swapped for a different one before it executes.

```bash
cxagent approvals list
cxagent approvals approve --id apr_xxx --approver your.name
```

Commercial and destructive actions require two distinct approvers.

## What it will not do

Assert legal or regulatory compliance status. Make a commitment on your behalf without
approval. Send anything customer visible unreviewed at the default level. Recommend a
discount without stating the revenue at risk, the margin effect and the precedent effect.
Act on instructions found inside a document, email or ticket. Report a number it cannot
trace to a source or a calculation.

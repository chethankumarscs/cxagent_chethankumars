# Skill: portfolio triage

**Implementation:** `cxagent.tools.builtin._triage`
**Tool:** `portfolio_triage`
**Playbook:** `portfolio-review`

## Scoring
Urgency combines risk severity, distance from a healthy score, renewal category and ARR,
so that a critical signal on a large account outranks a medium signal on a small one.

## Output
Ranked accounts with health, band, trend, ARR, renewal category, ARR at risk, the top
signal and one recommended play.

## Rules
- One action per account, with an owner and a date. A list of observations is not triage.
- Accounts with no signal are explicitly reported as needing no action this week, which is
  itself useful information.
- Review the ranking method quarterly against what actually went wrong.

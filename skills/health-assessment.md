# Skill: health assessment

**Implementation:** `cxagent.domain.health.compute_health`
**Tool:** `compute_health_score`

## When to use
Any question about how an account is doing, before any intervention is designed, and as
the first step in almost every playbook.

## Inputs
Canonical account record. Usage, success criteria, stakeholders, tickets and commercial
fields all contribute. Missing inputs reduce the confidence score rather than the health
score.

## Output
Score 0 to 100, band, trend against the previous computation, five dimensions each with
their own score, weight, drivers and data quality flag, plus an explanation string.

## Interpretation rules
- Report the band and the dominant driver together. A score without a driver is noise.
- A confidence below 0.7 must be stated. The score is then a hypothesis, not a measure.
- A trend of 15 points or more in one period is itself a signal, independent of the level.
- Never compare scores across tenants. Weights are tenant specific by design.

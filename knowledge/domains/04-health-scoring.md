# Customer health scoring

## Design principles
1. **A score is a conversation starter, not a verdict.** Its job is to direct attention.
2. **Lagging indicators alone are useless.** CSAT and renewal tell you about fires you can
   no longer prevent. Weight leading indicators (usage trend, stakeholder coverage,
   outcome progress) at least as heavily.
3. **Missing data must reduce confidence, not score zero.** An account with no telemetry
   is unknown, not unhealthy. Conflating the two destroys trust in the score within a
   quarter.
4. **Every score must decompose.** "72" is worthless. "72, down 11, driven by a 30% drop
   in active users in the claims team" is actionable.
5. **Deterministic and reproducible.** The same inputs must give the same score every time
   and the calculation must be explainable to a sceptical director.

## The five dimensions

**Product usage (typically 25 to 35%)**
Utilisation (active over licensed), trend (month on month change), depth (features
adopted against the ones the use case needs), stickiness (weekly over monthly active).
Watch for the aggregate hiding the truth: total usage flat while the department that
drives the business case has stopped entirely.

**Outcome attainment (15 to 25%)**
Progress against documented success criteria. An account with no documented criteria
scores neutral and raises a risk flag, because the absence is itself the problem.

**Relationship strength (15 to 25%)**
Executive coverage, breadth of contacts, sentiment distribution, recency of contact,
champion concentration. A single champion is a key person risk, not a relationship.

**Support experience (10 to 20%)**
Open critical issues, escalation history, ticket volume against the segment norm, reopen
rate, CSAT. Reopen rate is the most underused signal: it means the fix did not fix it.

**Commercial signals (10 to 20%)**
Renewal proximity against engagement, payment status, downgrade or expansion signals,
contract status. Payment delay is very often a service dispute wearing a finance costume.

## Bands and what they should trigger
- **80 to 100 healthy**: candidate for advocacy and expansion. Verify the score is not
  hiding an unengaged account that is simply quiet.
- **60 to 79 watch**: one specific intervention, with an owner and a date.
- **40 to 59 at risk**: structured recovery plan, internal review, named exec owner.
- **Below 40 critical**: escalate immediately, assume renewal is in play, involve leadership.

## Calibration and failure modes
- **Score inflation**: weights tuned until the portfolio looks green. Test by checking
  whether last year's churned accounts were flagged before they left. If not, the model is
  decorative.
- **Gaming**: when compensation attaches to the score, inputs get managed. Prefer inputs
  the CSM does not control (telemetry, ticket data) over ones they do (sentiment ratings).
- **Threshold cliffs**: an account oscillating across a band boundary generates alert
  fatigue. Require a sustained change or a minimum delta before changing band.
- **One score for everything**: an onboarding account and a mature account need different
  models. Either segment the model by stage or accept the first 90 days will score badly.

## Validating the model
Quarterly, run the only test that matters: take the accounts that churned or contracted,
and check what the score said 90 and 180 days earlier. Report precision and recall
honestly. A health model nobody has backtested is an opinion with a number attached.

# Escalation and incident management

## Severity, defined by customer impact and not by internal effort

| Severity | Definition | Response | Update cadence | Ownership |
|---|---|---|---|---|
| Sev 1 | Production down or unusable, no workaround, business stopped | 30 minutes | Hourly until stable | Incident commander plus exec sponsor |
| Sev 2 | Major function impaired, workaround exists, significant impact | 4 hours | Daily | Support lead plus CSM |
| Sev 3 | Minor function impaired, limited impact | 1 business day | On change | Support queue |
| Sev 4 | Question, request, cosmetic | 2 business days | On resolution | Support queue |

A customer declaring something critical when it is not is usually a communication failure
upstream, not a classification dispute. Fix the communication and the disputes reduce.

## Incident command
One incident commander with authority, not a committee. Their job is coordination and
decision making, not debugging. Separate roles: technical lead, communications lead,
customer liaison. Keep a timestamped log from the first minute, because the post mortem
and in regulated industries the regulator will need it.

## Customer communication during an incident
- First message within the response target, even with nothing to report. "We are on it,
  next update at 14:00" beats silence by a wide margin.
- Every update must contain: current status, impact, what we are doing, what we need from
  you, next update time.
- Never miss a committed update time. Missing updates damages trust more than the outage.
- Be honest about unknowns. "We do not yet know the cause" is acceptable. A wrong cause
  stated confidently is not.
- Separate the fix from the explanation. Customers want the fix first and the cause after.

## After the incident
Written post incident review within 5 working days containing: timeline, root cause,
customer impact quantified, what went wrong in the response, corrective actions with
owners and dates, and preventive actions. Deliver it whether or not they ask.

Then do the corrective actions and tell them when each one is complete. The completion
message is what converts an incident from trust damage into trust building. Most vendors
send the review and never follow up, which is why following up is disproportionately
valuable.

## Escalation paths
Publish the internal escalation ladder and give the customer the equivalent. A customer
who does not know how to escalate will escalate to your CEO, or to their procurement team.

Trigger an executive escalation proactively on: any Sev 1 beyond 24 hours, any missed
commitment on a strategic account, any repeat of a previously remediated failure, and any
mention of contractual remedy or legal involvement.

## The broken commitment
Distinct from an incident and more damaging. When a date, scope or capability commitment
will not be met: tell them at the point of prediction, not the deadline. Explain what
changed, offer the revised commitment with the confidence level attached, and state what
you are doing to reduce the chance of repeating it. Then over deliver on the next one,
however small.

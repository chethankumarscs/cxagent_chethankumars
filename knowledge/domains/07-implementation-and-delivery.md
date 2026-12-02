# Implementation, deployment and programme management

## Choosing the approach
- **Standardised / packaged**: known scope, repeatable, 2 to 6 weeks. Default for anything
  that is not genuinely novel. Resist customising what does not need customising.
- **Phased enterprise**: multiple sites, departments or systems. Land one, prove it, expand.
  The pilot must be chosen for likelihood of success and visibility, not for ease.
- **Agile or iterative**: unclear requirements, evolving workflow. Needs a customer product
  owner with real decision rights, or it degenerates into drift.
- **Forward deployed**: an engineer works inside the customer's environment on their real
  problem. Highest cost, highest trust, reserved for strategic accounts and new product
  categories where the use case is still being discovered.

## Scoping, where the project is won or lost
Document before kickoff:
- Business outcome and how it will be measured, with the baseline captured **before** go live.
- In scope and explicitly out of scope, with the out of scope list signed.
- Technical prerequisites, with owners and dates on the customer side.
- Integration points, data flows, identity and access, and the security review path.
- Decision rights: who can approve scope change, who signs off go live.
- Assumptions, each one a risk if it turns out false.

The baseline is the item most often skipped and most expensive to lose. Without it you
cannot prove value at renewal, and reconstructing it later is never credible.

## RAID, maintained weekly and visible to the customer
- **Risks**: probability, impact, owner, mitigation, review date.
- **Assumptions**: what we are taking as true and what happens if it is not.
- **Issues**: live problems with an owner and a resolution date.
- **Dependencies**: especially customer side ones, with the consequence of delay stated.

A customer side dependency that slips must be escalated in writing at the point of slip,
with the downstream effect named. Silent absorption of customer delay is how a vendor
ends up owning a date it cannot control.

## Go live criteria
Never go live on a date alone. Require: production environment validated, integration
tested with real data volumes, identity and access configured, super users trained and
assessed, support path communicated, rollback plan documented, and the first week
hypercare staffing agreed.

Go live is the start of the risky period, not the end of the project. The two weeks after
go live determine whether users adopt or revert.

## The rescue play for a troubled implementation
1. Stop and run a joint assessment with the customer in the room. Unilateral replanning
   signals that you still do not understand the problem.
2. Reduce scope to the smallest thing that delivers a real outcome, and deliver that.
3. Replace the plan rather than extending it. Extending a failed plan repeats it slower.
4. Change the communication cadence to short, frequent and written.
5. Put a named senior owner on it with authority to decide, on both sides.

## Programme management essentials
Critical path awareness, a single plan of record that both sides work from, written
decision log, and change control that is used rather than bypassed. Status reporting
should lead with what changed and what needs a decision, never with a list of activity.

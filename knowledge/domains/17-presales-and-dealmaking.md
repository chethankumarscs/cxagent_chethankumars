# Pre-sales, qualification and deal making

## Why this sits in a customer experience framework
Most retention problems are manufactured before the contract exists. An unqualified deal,
an undocumented success definition, a promise made in a demo that delivery never heard
about, a POC with no exit criteria. By the time a CSM inherits it the damage is already
priced in. The lifecycle starts at first contact, not at signature.

## The eight qualification dimensions
Every serious methodology names roughly the same things. What matters is that each is
**evidenced**, not assumed, and that absence is treated as a finding.

| Dimension | The question | What absence costs you |
|---|---|---|
| Metric | What number improves, from what baseline, by when? | No baseline now means no provable value at renewal |
| Economic buyer | Who signs, and have we met them? | A deal worked only with a champion is hope with a number |
| Decision criteria | What will they compare options against, in their order? | You get judged on the competitor's criteria |
| Decision process | What steps sit between yes and signature? | Deals slip at procurement steps nobody mapped |
| Pain | What does doing nothing cost them this year? | A nice to have loses to the budget freeze |
| Champion | Who gains personally, and will they spend capital? | Nobody carries this when it gets hard |
| Competition | Who else is in frame, including the status quo? | You cannot differentiate against an unnamed opponent |
| Compliance | Which security, legal or residency review, run by whom? | The most common cause of a slipped close date |

Scored deterministically in `cxagent.domain.presales`. Evidenced counts 1.0, partial 0.5,
assumed 0.25, unknown 0. Below 60 is a deal to qualify, not a deal to forecast.

## Discovery that is worth the meeting
- Ask about the **cost of the current state** before describing anything you sell.
- Ask **what has failed here before**, with other vendors. The organisation's history
  predicts your failure modes better than your own playbook.
- Ask **who else has to agree**, early and repeatedly. The list grows, and finding out at
  week ten is expensive.
- Capture the **baseline** during discovery. It is almost impossible to reconstruct later
  and completely impossible to reconstruct credibly.
- Write down every **verbal commitment** you or the customer makes. Those are what the
  relationship is judged against, and they are never in the contract.

## Solutioning and POCs
A proof of concept without written exit criteria is an unpaid implementation that never
ends. Before any engineering time is committed:
1. What exactly must be true at the end for this to be a pass?
2. Who judges it, and by when?
3. What happens commercially if it passes?
4. What data, access and customer side effort is required, with named owners?

Scope the POC to the narrowest thing that proves the contested point. Proving everything
proves nothing and takes three times as long.

## The deal desk
Commercial structure is a delivery decision as much as a financial one. Ramps, minimums,
uplifts and multi year terms all change what the CSM has to do in year one. Anyone pricing
a deal should be able to say what the customer must achieve for the renewal to be easy.

Discounting during the cycle sets the baseline for every future conversation with that
account and its segment peers. Trade, never concede: term length, reference, case study,
earlier payment, scope reduction, executive access.

## The handover, in six questions
A sales to delivery handover is complete only when the receiving team can answer these
without going back to sales:
1. What business problem did they buy this to solve, in the customer's words?
2. Who signed, who championed, who objected, who was absent?
3. What was promised, including verbally?
4. What did we win against, and why?
5. What is the implicit success definition that was never written down?
6. What is the commercial structure, including ramps, minimums and uplift?

Any unanswered question is a risk item with an owner, not an inconvenience for delivery to
work around. `prepare_handover` produces this pack and marks it incomplete when it is.

## Pre-sales to delivery continuity
The solutions consultant, solutions architect and forward deployed engineer sit on both
sides of signature. Treat the solution outline as a binding document that transfers
verbatim. Anything agreed in a room and left out of it will not be remembered.

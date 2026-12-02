# Technical solutioning, integration and troubleshooting

## Technical discovery questions that actually matter
- What systems does this need to talk to, in which direction, and who owns each one?
- What is the identity and access model, and who approves access changes?
- Where does the data live, which jurisdiction, and what are the residency constraints?
- What is the change control process, and how long does a change window take in practice?
- What volumes, at peak, not on average?
- What is the security review process, who runs it, and how long does it take?
- What has failed here before, with other vendors?

The last question is the most valuable and the least asked. The organisation's previous
failures predict your failure modes better than anything in your own playbook.

## Integration patterns

| Pattern | Use when | Watch for |
|---|---|---|
| REST API, polling | Simple, low volume, tolerant of latency | Rate limits, pagination, silent data drift |
| Webhooks / events | Real time, moderate volume | Delivery guarantees, replay, ordering, signature verification |
| Message queue | High volume, decoupling needed | Dead letter handling, poison messages, backpressure |
| Batch file transfer | Legacy systems, bulk data | Partial files, encoding, timezone handling, silent failure |
| Direct database | Last resort | Coupling to a schema you do not control |
| Embedded / SDK | Deep workflow integration | Version skew across the customer estate |
| iPaaS / middleware | Customer already has one | Ownership of the mapping logic becomes ambiguous |

Always agree, in writing, who owns the integration when it breaks at 2am. Unassigned
integration ownership is the most reliable source of escalation in enterprise deployments.

## Troubleshooting method
1. **Reproduce, or establish that you cannot.** "Works for me" is not a finding.
2. **Establish the timeline.** When did it last work, what changed between then and now.
   Most incidents are change induced.
3. **Isolate the layer.** Client, network, identity, application, data, integration,
   downstream system. Test to divide the space in half, not to confirm a hunch.
4. **Check the boring causes first.** Expired credentials, certificate expiry, clock skew,
   quota exhaustion, a full disk, a changed permission. These are most incidents.
5. **Form one hypothesis and test it.** Changing several things at once destroys your
   ability to learn from the result.
6. **Document as you go.** The log is the deliverable almost as much as the fix.

## Working inside the customer's environment
Forward deployed work has different rules. You are a guest with production access.
- Read before write. Always, every time.
- Never change anything outside the agreed scope, however obviously broken it is. Report it.
- Use their change process even when it is slower than yours.
- Leave the environment better documented than you found it.
- Assume everything you do will be reviewed by their security team six months from now.

## Solution design principles for customer facing architects
Design for the operator, not the demo. Prefer boring, well understood components. Make
failure visible rather than silent. Document the assumptions, because the assumptions are
what break. And never design a solution whose ongoing operation requires a specific
individual on either side, because that person will leave.

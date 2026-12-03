# Production readiness checklist

Work top to bottom. Anything unticked is a known risk you are accepting deliberately.

## Configuration
- [ ] `config/agent.yaml` reflects your real segments, metrics and escalation policy
- [ ] Health weights sum to 1.0 and match what your business actually cares about
- [ ] Autonomy level set appropriately per user, starting at `advisor` or `copilot`
- [ ] Account overrides in place for regulated, strategic or sensitive accounts
- [ ] Retention period set to your policy, not the default
- [ ] `privacy.allowed_model_regions` matches your data residency obligations
- [ ] Budget limits set to a number that would be noticed if exceeded

## Data
- [ ] Account records populated with usage, stakeholders, tickets and success criteria
- [ ] Success criteria exist with **baselines**, not just targets
- [ ] Document sources ingested and classified, with authority levels reviewed
- [ ] A spot check of ten retrievals returns the right source for the question
- [ ] PII mode set, and verified against a sample of your real documents
- [ ] Account hierarchy defined (parent, subsidiary, site, billing entity)

## Model
- [ ] `cxagent doctor` shows the intended provider reachable
- [ ] Model identifiers verified against the live provider catalogue, not the config file
- [ ] Task routing reviewed: deep reasoning on a capable model, classification on a cheap one
- [ ] Fallback chain tested by disabling the primary and confirming graceful degradation
- [ ] Sensitive task classes routed locally with `require_local: true` where required
- [ ] Provider data handling terms reviewed, including training on inputs

## Governance
- [ ] `config/autonomy.yaml` reviewed line by line by someone accountable
- [ ] Approver roles map to real people with real authority
- [ ] Dual control confirmed for commercial and destructive classes
- [ ] Autopilot allowlist contains only reversible internal actions
- [ ] Hard stop list reviewed and extended for your context
- [ ] `cxagent audit verify` returns intact
- [ ] Audit export tested and retention meets your obligation

## Security
- [ ] No credentials in any config file or in version control
- [ ] `.env` excluded from git and from backups that leave your boundary
- [ ] `CXAGENT_API_TOKEN` set, or authentication terminated at a gateway
- [ ] API not exposed beyond localhost without TLS and authentication in front
- [ ] Connector scopes are the narrowest that work
- [ ] Database connectors point at a read replica with a read only role
- [ ] Running as a non root user
- [ ] Log redaction verified by searching your logs for key prefixes

## Validation
- [ ] `make check` passes: 110 tests and 10 evaluation checks
- [ ] Evaluation suite extended with cases from **your** data, not just the sample tenant
- [ ] Health model backtested against accounts that actually churned
- [ ] Renewal forecast compared against two quarters of real outcomes
- [ ] Ten answers reviewed by an experienced practitioner for correctness and tone
- [ ] One deliberate prompt injection attempted through a real ingestion path

## Operations
- [ ] Database backed up, and restore tested rather than assumed
- [ ] Scheduler running where it will actually run, not only on a laptop
- [ ] Monitoring on: model errors, budget consumption, approval queue depth, sync failures
- [ ] An owner named for the health model and for the playbooks
- [ ] A process for reviewing and acting on the approval queue, with an SLA
- [ ] Escalation path when the agent is wrong in a way that reaches a customer

## People
- [ ] Users understand that drafts are drafts and the model can be wrong
- [ ] Users know how to read the `Gaps` section and why it matters
- [ ] Users know how to challenge a conclusion and what a weak answer looks like
- [ ] Someone owns the quarterly calibration of the health model
- [ ] A customer facing position agreed on whether and how AI assistance is disclosed

## Sign off
- [ ] Security review complete
- [ ] Privacy and data protection review complete, including any transfer mechanism
- [ ] The accountable leader has read `docs/LIMITATIONS.md` and accepted the residual risk

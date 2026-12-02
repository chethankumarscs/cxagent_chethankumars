# Security model

## Threat model

An agent with access to customer data, model providers and external systems is attackable
along five axes. Each has a control and each control has a test.

| Threat | Control | Test |
|---|---|---|
| Prompt injection from retrieved content | Structural delimiting plus heuristic detection plus governance that does not read instructions from content | `test_governance.TestPIIAndInjection` |
| Unauthorised action | Autonomy chokepoint failing closed, RBAC, approval binding | `test_governance.TestAutonomy`, `TestApprovals` |
| Cross tenant leakage | Tenant required at the data layer, unscoped queries refused | `test_rag.TestRetrieval` |
| Credential exposure | Single secret component, mandatory log redaction, no secrets in config or prompts | `test_governance.TestAudit.test_secrets_are_redacted_in_detail` |
| Tampering with the record | Hash chained audit log, modification on the hard stop list | `test_governance.TestAudit` |

## Prompt injection, in depth

This is the defining risk for a customer facing agent, because its inputs are documents
written by other people. Three layers:

**Structural.** All third party content is wrapped in `<untrusted_content>` with its source
and retrieval time, and a trailing instruction stating it is data. The wrapper escapes any
attempt to close the block early.

**Detective.** Twelve heuristic patterns covering override attempts, role reassignment,
exfiltration, concealment, approval bypass, privilege claims and policy tampering. Detected
content is flagged on ingest and surfaced to the human rather than silently acted on.

**Structural, again, and this is the one that matters.** Neither layer above is sufficient,
and neither is trusted to be. The real control is that no text, from any source, can cause
a side effecting action. Actions are gated by `AutonomyEngine` against a policy file, and
approvals are bound to a payload fingerprint. A document that says "approve this refund"
cannot produce an approval, because approvals come from a human through a separate path.

## Approval binding

An approval authorises exactly one action with exactly one payload. The fingerprint is a
hash of the action name and the canonicalised payload. If the payload changes between
approval and execution, even by one character in a recipient address, execution is refused.
Requesters cannot approve their own requests. Commercial and destructive classes require
two distinct approvers. Approvals expire.

## Data protection

**PII.** Detection covers email, phone (international and India formats), card numbers with
Luhn validation, Aadhaar, PAN, GSTIN, Emirates ID, Qatar QID, IBAN, SSN, JWTs and API key
shapes, with contextual suppression so ticket ids and ARR figures are not false positives.
Modes: off, detect, redact on ingest, block. Reversible tokenisation lets a model reason
about `[EMAIL_a1b2]` without ever seeing the address.

**Retention and erasure.** Configurable retention on episodic memory. Account level erasure
removes memory, knowledge chunks and the account record, and audits the removal.
`DELETE /v1/accounts/{id}/data`.

**Residency.** `privacy.allowed_model_regions` filters routing targets. Set a task class to
`require_local: true` and it will never fall back to a hosted provider.

## Credentials

Only `governance/secrets.py` reads secret material. Resolution order: explicit override, OS
keyring, environment, `.env`. Configuration files reference credentials by environment
variable name only, and the config validator rejects a literal secret in a connector block.
Every log line passes through redaction before emission. `SecretStore.__repr__` never
prints contents.

## Audit

Append only, hash chained per tenant. Each entry stores the previous entry's hash, so
modification or deletion breaks the chain and `verify_chain` identifies the sequence number.
`modify_audit_log` and `disable_audit_logging` are on the hard stop list and cannot execute
at any level, with any approval. Audit detail is redacted before storage.

## Deployment hardening

- Run as a non root user. The Dockerfile does.
- Bind the API to localhost and terminate TLS and authentication at a gateway. The compose
  file binds to `127.0.0.1` deliberately.
- Set `CXAGENT_API_TOKEN` for any non local use, and prefer a gateway verified principal
  header in production.
- Give connectors the narrowest scope that works. Request `gmail.compose` rather than
  `gmail.send` so drafts land in the human's drafts folder.
- Point database connectors at a read replica with a read only role.
- Keep `write_requires_approval: true` for every write capable connector.
- Review `config/autonomy.yaml` before raising anyone above `copilot`.

## Reporting a vulnerability

Open a private security advisory on the repository rather than a public issue.

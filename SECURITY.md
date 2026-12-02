# Security policy

## Reporting a vulnerability

Please open a **private security advisory** on this repository rather than a public issue.
Include what you found, how to reproduce it, and what an attacker could achieve.

Expect an acknowledgement within a few days. This is maintained by one person alongside a
full time job, so please be patient with the timeline, and please do not disclose publicly
before a fix is available.

## What is in scope

- Bypassing the autonomy engine, the approval binding or RBAC
- Cross tenant data access
- Credential exposure through logs, prompts, memory or API responses
- Audit log tampering that `verify_chain` does not detect
- Prompt injection that results in a side effecting action rather than a surfaced warning

## What is out of scope

- A language model producing a wrong or low quality answer. That is a quality issue, not a
  security one, and `docs/LIMITATIONS.md` is honest about where the model is weak.
- Heuristic PII or injection detection missing an edge case. Both are documented as
  defence in depth layers, not as the control that holds. The control that holds is that
  no text from any source can cause a side effecting action.
- Anything requiring an attacker to already have write access to `config/` or `.env`.

## The security model

Full detail in `docs/SECURITY.md`: threat model, the five attack axes, the control for
each and the test that proves it.

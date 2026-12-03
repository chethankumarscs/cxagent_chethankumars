# Capability matrix

## Role coverage

| Role | Primary support | Where |
|---|---|---|
| Customer Success Manager | Health, risk, adoption, value, QBR, renewal prep | `account-intelligence`, most playbooks |
| Customer Success Leader | Portfolio triage, forecast roll up, ARR bridge, capacity | `portfolio_triage`, `01-b2b-saas-economics` |
| Account Manager | Relationship map, expansion qualification, commercial position | `commercial` agent, `expansion-discovery` |
| Customer Support Specialist | Escalation response, severity handling, ticket pattern analysis | `support-escalation`, `12-escalation-and-incident` |
| Technical Account Manager | Technical context, integration health, escalation ownership | `support-escalation`, `14-technical-solutioning` |
| Onboarding Specialist | Time to first value, stalled onboarding recovery | `onboarding-recovery`, `02-lifecycle-and-journey` |
| Implementation Consultant | Scoping, RAID, go live criteria, project rescue | `implementation`, `07-implementation-and-delivery` |
| Solutions Consultant | Discovery questions, solution fit, pre sales to delivery continuity | `14-technical-solutioning`, `sales-to-cs-handover` |
| Solutions Architect | Integration patterns, architecture decisions, security review paths | `implementation`, `14-technical-solutioning` |
| Forward Deployed Engineer | Working inside the customer environment, rules of engagement | `14-technical-solutioning` |
| Professional Services Consultant | Scoped delivery, change control, programme management | `implementation`, `07-implementation-and-delivery` |
| Customer Experience Manager | Journey orchestration, VoC, cross functional signal routing | `voc-analyst`, `02`, `13` |
| Customer Success Operations | Data model, tooling, capacity, compensation, reporting | `15-cs-operations` |
| Renewal Manager | Renewal motion, forecasting, procurement preparation | `commercial`, `renewal-motion` |
| Expansion Manager | Whitespace, qualification, timing discipline | `expansion-discovery`, `11` |
| Customer Enablement Specialist | Adoption diagnosis, enablement design, change management | `enablement`, `08-adoption-and-change` |
| Value Engineer | Baselines, attribution, ROI, business cases | `value-engineer`, `09-value-and-roi` |
| Customer Advocacy Manager | Advocacy readiness, reference management, fatigue tracking | `voc-analyst`, `13-voc-and-advocacy` |

## Lifecycle coverage

| Stage | Capability | Deterministic | Playbook |
|---|---|---|---|
| Pre sales and solutioning | Discovery framework, technical fit, promise capture | | |
| Sales to CS handover | Six question completeness check, gap to action conversion | | `sales-to-cs-handover` |
| Implementation | Scoping, RAID, go live readiness, rescue | | `onboarding-recovery` |
| Technical integration | Pattern selection, troubleshooting method, ownership | | |
| Onboarding | Time to first value tracking, stall detection | yes | `onboarding-recovery` |
| Enablement | Role based design, super user programmes, 30 day measurement | | |
| Adoption | Utilisation, trend, depth, stickiness, decline diagnosis | yes | `adoption-decline` |
| Support and escalation | Severity, incident communication, post incident review | | `escalation-response` |
| Value realisation | Four part value claim, attainment, ROI, evidence gaps | yes | |
| Executive engagement | QBR assembly, exec writing, difficult conversations | | `qbr-preparation` |
| Health management | Five dimension scoring with confidence and decomposition | yes | `portfolio-review` |
| Risk and churn | 16 rules, churn taxonomy, save sequencing | yes | `churn-save` |
| Renewal | Explainable forecast, 120 day motion, procurement prep | yes | `renewal-motion` |
| Expansion | Signal detection gated on health, qualification | yes | `expansion-discovery` |
| Advocacy | Readiness ladder, fatigue tracking | | |
| Offboarding | Obligation checklist, clean exit, post mortem | | `offboarding` |

## Technical capability

| Capability | Status | Notes |
|---|---|---|
| Model abstraction | complete | 4 adapters, covers most providers |
| Task based routing with fallback | complete | per task targets, automatic degradation |
| Budget enforcement | complete | per request, daily, monthly, per tenant |
| Data residency filtering | complete | `require_local`, allowed regions |
| Document ingestion | complete | md, txt, html, csv, json native; pdf, docx with extra |
| Hybrid retrieval | complete | dense plus FTS5, RRF fusion |
| Reranking | complete | LLM with heuristic fallback |
| Citation verification | complete | invalid refs and uncited material claims |
| Conflict detection | complete | cross document, authority ranked |
| Knowledge graph | not implemented | relationships are modelled relationally |
| Four memory types | complete | with approval gated promotion |
| Temporal awareness | complete | supersession with queryable history |
| Tool registry with risk declaration | complete | registration fails without it |
| MCP client | complete | 2026-07-28 stateless plus legacy fallback |
| MCP server | complete | stdio JSON-RPC 2.0, exposes the governed tool registry (`cxagent mcp-serve`) |
| Connectors | partial | base, REST, local files implemented; 25 configured with patterns |
| Autonomy levels | complete | four, enforced at a single chokepoint |
| Approvals with payload binding | complete | dual control, expiry, no self approval |
| RBAC | complete | eight roles, account allowlists |
| PII detection | complete | global plus India and GCC formats |
| Injection defence | complete | structural plus detective plus governance |
| Hash chained audit | complete | tamper evident |
| Right to erasure | complete | memory, knowledge and record |
| Scheduling and events | complete | cron, autopilot allowlist, webhook intake |
| Multi agent | partial | 8 definitions, orchestrator delegates by playbook |
| Evaluation harness | complete | 10 checks across 7 dimensions |
| HTTP API | complete | 16 routes, FastAPI or stdlib |
| Reference UI | complete | self contained, upgrades to live data |

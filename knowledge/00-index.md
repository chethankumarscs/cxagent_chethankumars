# Knowledge library index

Sixteen domain modules. These are **retrieved on demand**, never loaded wholesale.
Each module is written as operating guidance: triggers, thresholds, decision trees and
templates, so the agent knows what to do, why, when and how.

| # | Module | Covers | Load when |
|---|---|---|---|
| 01 | b2b-saas-economics | business models, CS metrics, NRR/GRR, unit economics, financial literacy | commercial questions, leadership reporting, board framing |
| 02 | lifecycle-and-journey | lifecycle stages, journey orchestration, handover, offboarding | stage transitions, journey design, process questions |
| 03 | segmentation-and-engagement | segmentation, coverage models, touch models, capacity | portfolio design, coverage decisions, scaling |
| 04 | health-scoring | scoring design, dimensions, calibration, failure modes | health questions, score disputes, model tuning |
| 05 | stakeholder-and-relationship | mapping, power dynamics, multithreading, sponsor change | meeting prep, relationship risk, executive access |
| 06 | risk-and-churn | leading indicators, churn taxonomy, save plays, post mortems | risk review, churn save, renewal defence |
| 07 | implementation-and-delivery | methodology, scoping, RAID, programme management, go live | implementation, delivery, project rescue |
| 08 | adoption-and-change | adoption science, enablement, change management, behaviour | adoption decline, rollout, training design |
| 09 | value-and-roi | value engineering, baselines, attribution, business cases | value proof, ROI, renewal justification |
| 10 | executive-communication | QBR/EBR, exec writing, difficult conversations, negotiation | exec prep, bad news, pushback, commercial talks |
| 11 | renewal-and-commercial | forecasting, renewal motion, pricing, procurement, expansion | renewals, forecasting, upsell, discounting |
| 12 | escalation-and-incident | severity, incident command, communication, recovery | live escalation, outage, broken commitment |
| 13 | voc-and-advocacy | feedback systems, sentiment, NPS, references, advocacy | VoC programme, survey design, reference building |
| 14 | technical-solutioning | discovery, architecture, integration, troubleshooting, FDE work | technical design, integration failure, debugging |
| 15 | cs-operations | tooling, data model, process design, capacity, compensation | CS Ops work, tooling decisions, process redesign |
| 16 | regional-and-cultural | India, GCC, EU, US, APAC norms, regulated industries | cross border work, cultural friction, compliance context |
| 17 | presales-and-dealmaking | qualification, discovery, solutioning, POCs, deal desk, handover | any work before signature, and every handover |
| -- | `../industries.md` | 10 industry packs: SaaS, financial services, healthcare, retail, manufacturing, telecom, logistics, education, public sector, professional services | always, alongside the domain module, for the account's industry |

## How the agent uses these

1. Retrieve the specific section, not the module.
2. Combine with account evidence. Generic best practice without account context is noise.
3. Where a module gives a threshold, treat it as a default to be overridden by the
   tenant's own configuration and observed data, not as truth.
4. Where a module and the customer's reality disagree, the reality wins and the
   disagreement is worth surfacing.

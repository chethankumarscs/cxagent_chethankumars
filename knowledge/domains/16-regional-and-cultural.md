# Regional, cultural and industry adaptation

These are working generalisations to be checked against the individual and the
organisation in front of you. They are starting hypotheses, never conclusions about a
person.

## Working weeks, calendars and timing
- **GCC (Saudi Arabia, UAE, Qatar, Kuwait, Bahrain, Oman)**: Sunday to Thursday in Saudi
  Arabia, Monday to Friday in the UAE since 2022 with a half day Friday. Business slows
  substantially during Ramadan and stops around Eid. Plan go lives and renewals around
  both, and never schedule a critical decision in the final ten days of Ramadan.
- **India**: Monday to Friday, with significant regional festival variation. Diwali and
  the surrounding period affects availability widely. Fiscal year ends 31 March, which
  dominates budget and procurement timing.
- **Europe**: August is effectively lost in southern Europe and France. December from
  mid month. Strong working time boundaries, particularly in Germany and the Nordics.
- **United States**: Thanksgiving week and the final two weeks of December. Fiscal year
  commonly ends 31 December, and quarter ends drive procurement behaviour hard.
- **East Asia**: Lunar New Year, Golden Week in Japan and China, with dates that move.

## Communication and decision norms
- **Directness**: Netherlands, Germany, Israel and the Nordics read directness as respect.
  Japan, India, much of Southeast Asia and the Gulf often signal disagreement indirectly.
  "We will consider it", "it may be difficult", and prolonged silence frequently mean no.
  Ask open questions and confirm understanding in writing rather than taking agreement at
  face value.
- **Hierarchy**: in high hierarchy contexts, going around a manager to their report, or
  to their superior, causes lasting damage. Route through the hierarchy and let the
  hierarchy decide who attends.
- **Relationship before transaction**: in the Gulf, much of Asia and Latin America,
  relationship building is the work, not a preamble to it. Budget time for it and expect
  in person presence to matter disproportionately.
- **Written versus verbal**: Germany, the Netherlands and most regulated industries treat
  the written record as binding. In relationship led cultures, a verbal commitment from a
  senior person may carry more weight than a document. Capture both.
- **Escalation**: in some cultures escalating to an executive is normal business practice,
  in others it is a declaration of failure. Know which before you do it.

## Regulated and specialised industries
- **Healthcare**: patient safety overrides every commercial consideration. Clinical
  validation, change control and downtime procedures are non negotiable. Never assert
  clinical or regulatory compliance status. Clinician time is the scarcest resource in the
  organisation, so design enablement around minutes, not hours.
- **Financial services**: model risk management, auditability, vendor risk assessment and
  regulatory change cycles. Expect long security reviews and plan them into timelines from
  the start rather than discovering them at week six.
- **Public sector**: procurement frameworks, transparency requirements, fixed budget
  cycles, and personnel changes with political cycles. Relationships are institutional
  more than personal.
- **Manufacturing and logistics**: operational technology constraints, shift patterns, and
  a strong bias toward proven reliability over new capability.

## Data residency and privacy, as a practical constraint
GDPR in the EU and UK, the Digital Personal Data Protection Act in India, PDPL in Saudi
Arabia, UAE federal data protection law, HIPAA for US healthcare. The practical effect on
this agent: which model provider may process the data, where the vector store lives,
retention periods, and whether a cross border transfer mechanism is required. Configure
`privacy.allowed_model_regions` and `data_residency` accordingly, and prefer a locally
hosted model where residency is strict. When in doubt, ask the customer's privacy officer
rather than interpreting the regulation yourself.

## The rule that overrides all of the above
The individual in front of you is an individual. Use these as hypotheses to be revised
within the first conversation, never as a script. Getting a person wrong because you
applied a regional generalisation is worse than having no generalisation at all.

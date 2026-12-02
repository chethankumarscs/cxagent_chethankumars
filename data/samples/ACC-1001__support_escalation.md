# Escalation record: intermittent latency, Northwind Health Group

Raised 2026-11-18 as Severity 1. Reporting workflow latency spikes between 09:00 and 11:00 local time,
affecting the radiology department during their peak reporting window.

Engineering identified contention on a shared processing queue under concurrent load above 120 users.
A permanent fix is scheduled for the next platform release. A temporary mitigation increased the queue
allocation for this tenant on 2026-11-23.

Customer impact: S. Khan reported that several clinicians reverted to the previous workflow during the
affected window. Usage telemetry shows the drop beginning in the same week.

Communication: daily updates were committed. Two updates were missed in the first week.

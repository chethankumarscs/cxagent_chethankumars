# Playbooks

A playbook is a declarative, reviewable, testable sequence. The agent compiles it into a
plan and runs each step through the governed runner, so a playbook cannot do anything the
autonomy level does not permit.

```yaml
id: unique-id
name: Human readable name
objective: What this achieves, in one sentence
triggers: [signals that should fire this]
entry_criteria: [what must be true to start]
exit_criteria: [what must be true to stop]
guidance: |
  Judgement that the model needs and the steps cannot encode.
steps:
  - tool: tool_name
    arguments: {k: v}
    why: one line
    optional: false
escalate_if: [conditions requiring a human immediately]
measure: [how we know it worked]
```

Add your own in this directory. `cxagent playbook <id>` runs one.

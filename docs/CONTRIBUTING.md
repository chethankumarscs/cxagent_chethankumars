# Contributing

Maintained by [Chethan Kumar S](https://chethankumar.in/). Issues and pull requests are
welcome. Domain knowledge and risk rule contributions are reviewed personally, because that
content is what the project's credibility rests on.

## Before you change anything

```bash
make check     # must pass before and after your change
```

## The rules that are not negotiable

1. **Tests are the specification** for `governance/`, `models/router.py` and
   `rag/retrieve.py`. Write the test first. If a governance test fails, the change is wrong
   until proven otherwise.
2. **Zero required dependencies in the core.** `src/cxagent/` runs on the standard library
   plus PyYAML. Optional extras are lazy imported and declared in `pyproject.toml`.
3. **Every tool declares risk, scopes and reversibility.** Registration rejects anything
   that does not.
4. **Deterministic where it counts.** Anything producing a number used in a money decision
   is Python with pinned tests, not model output.
5. **Fail closed.** Governance ambiguity denies and asks. Answer ambiguity states what is
   unknown.
6. **No vendor specific code outside `models/providers/` and `adapters/`.**
7. **Audit every tool execution, approval decision, memory promotion and config change.**

## Good contributions, in rough order of value

- A concrete connector for one of the 25 configured but unimplemented systems.
- A domain module for a vertical we do not cover (legal tech, industrial, education).
- Risk rules from your own churn post mortems. One decorated function each.
- Evaluation cases that catch a failure mode we miss.
- A model provider adapter for something that does not speak the OpenAI shape.
- Playbooks for motions we have not encoded.

## Style

Follow the existing code. Comments explain **why**, not what. Where a threshold or a
default encodes judgement, say whose judgement and on what basis, so the next person can
disagree with it knowingly.

Documentation uses plain language and avoids em dashes.

## Knowledge module contributions

Domain modules must be operational, not encyclopaedic. Triggers, thresholds, decision
trees, and what to do when the guidance and reality disagree. If a section does not change
what someone would do on a Tuesday afternoon, cut it.

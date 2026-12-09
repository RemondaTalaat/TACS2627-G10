# Retrospective

Short and personal (Assignment, sections 5 and 7). Fill in through the four weeks; finalise in week 4.

## What worked well

- **The specification and expected logs were the contract.** Writing them before the code, and reviewing the code against them, made disagreements concrete.
- **Ids and traceability.** J/A/E/P/D/T/S ids kept the documents, code and log entries pointing at the same item.
- **Review that could fail.** Tests were checked against deliberately broken code, and expected logs were re-derived without the source code, so weak tests were caught rather than accepted.
- **Cheap verification.** `pytest`, `ruff` and `mypy` made it easy to check a change before opening a pull request.

## What did not

- **Duplicate work.** At least twice, two members worked on the same area without knowing — the controller and its tests, and test coverage — which meant redoing and discarding work. A shared, visible claim on a component would have avoided it.
- **Long-lived and overlapping branches.** Some branches and pull requests carried the same change or unrelated work, which produced conflicts and reviews that had to separate concerns by hand.
- **Documentation drifted from the code.** Counts, test lists and API names were updated late, or in a separate documentation pull request, instead of with the change that made them stale.
- **Coordination lived in chat and memory.** Who was doing what and which branch was current was not written down until the agent log, which is how the duplicate work happened.
- **Agent summaries were sometimes taken as evidence.** A count, a type check or a test assertion was reported before it had been run; each was caught only by re-running the check or reading the result against TEST.md.

## What we would improve

- Claim a component, file or shared artefact before starting, and say when it is done.
- Keep branches short, rebase on `main`, and close or link a superseded pull request instead of opening a second one.
- Update derived documents in the same pull request as the change, and review specification-facing tests with the specification open.
- Ask the agent for the command and its output, not for a summary.
- Keep the independent-oracle review: it caught assumptions that code review missed.

## People and agents

How the collaboration between people and agents worked; the agent's mistakes and how they were caught (cross-reference AGENT_LOG.md).

- The agent was good at turning a reviewed design into code and tests quickly, and at the mechanical parts of a change.
- It needed checking when it stated an unrun result, invented an order the specification did not require, or left a document describing an API the code no longer had; these are in AGENT_LOG.md.
- The collaboration worked because the specification and expected logs were ours, results were checked with a command or by tracing a scenario, and a code-blind session reviewed the expected logs independently.

## Role rotation

The roles (oracles for the properties, scenarios and expected logs; the controller; and the test driver), and how they were rotated at least once.

| Week | Oracles | Controller | Test driver |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |
| 4 | | | |

## Personal reflections

- **Remonda:**
- **Tiago Oliveira:**
- **Tiago Simões:**
- **Leandro:** I mainly worked on the parser tests and the verification passes. I had completed some work that I did not communicate, and a teammate redid it, which wasted effort. The main lesson was to run the check myself instead of trusting an agent summary, and to communicate early what has already been done.

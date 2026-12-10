# Retrospective

Short and personal (Assignment, sections 5 and 7).

## What worked well

- **The specification and expected logs were the contract.** Writing them before the code, and reviewing the code against them, made disagreements concrete.
- **Ids and traceability.** J/A/E/P/D/T/S ids kept the documents, code and log entries pointing at the same item.
- **Review that could fail.** Tests were checked against deliberately broken code, and expected logs were re-derived without the source code, so weak tests were caught rather than accepted.
- **Cheap verification.** `pytest`, `ruff` and `mypy` made it easy to check a change before opening a pull request.

## What did not

- **Duplicate work.** At least twice, two members worked on the same area without knowing: the controller and its tests, and test coverage, which meant redoing and discarding work. A shared, visible claim on a component would have avoided it.
- **Long-lived and overlapping branches.** Some branches and pull requests carried the same change or unrelated work, which produced conflicts and reviews that had to separate concerns by hand. Fourteen remote branches for four weeks, and the superseded ones were only merged at the end, to keep their authorship in the history.
- **Documentation drifted from the code.** Counts, test lists and API names were updated late, or in a separate documentation pull request, instead of with the change that made them stale. Test counts, the unit-test list in TEST.md and the module APIs in SPEC.md Table 5 each spent days disagreeing with the code.
- **Coordination lived in chat and memory.** Who was doing what and which branch was current was not written down until the agent log, which is how the duplicate work happened.
- **Findings we had written down were slow to close.** Our review of 22 November found that `SLACK` was equal to `STOP_LIMIT`, so P4's one second bound accepted a stop twice as late as the specification allows, and that TEST.md described S5 as reporting which outcome each run matched when the test never did. The review is why we knew about either, and both are closed now, but neither carried an owner or a date and both were still open on 10 December.
- **Agent summaries were sometimes taken as evidence.** A count, a type check or a test assertion was reported before it had been run; each was caught only by re-running the check or reading the result against TEST.md. One was caught only because `mypy` turned out not to be on the agent's PATH at all.

## What we would improve

- Claim a component, file or shared artefact before starting, and say when it is done.
- Keep branches short, rebase on `main`, and close or link a superseded pull request instead of opening a second one.
- Update derived documents in the same pull request as the change, and review specification-facing tests with the specification open.
- Give every open finding an owner and a date, and keep that list where the
  whole group can see it.
- Check a document against the thing it describes rather than against our
  memory of it, since no test fails when a document overstates what it checks.
- Ask the agent for the command and its output, not for a summary.
- Keep the independent-oracle review: it caught assumptions that code review missed.

## People and agents

How the collaboration between people and agents worked; the agent's mistakes and how they were caught (cross-reference AGENT_LOG.md).

- The agent was good at turning a reviewed design into code and tests quickly, and at the mechanical parts of a change.
- It needed checking in three ways, and each was caught differently. It stated results it had not run (a test count, a clean type check, a finished task), caught by running the command ourselves and reading its output. It invented detail the specification did not require (a dispatch ordering, an expected log that assumed hardware behaviour nothing had written down, a claim that a scenario checked a transition its log cannot show), caught by tracing the scenario back through SPEC.md rather than accepting the code it had just written. And it left documents describing an API the code no longer had, caught by grepping the names in the documents against the code. All of them are in AGENT_LOG.md, with what we did about each.
- The collaboration worked because the specification and expected logs were ours, results were checked with a command or by tracing a scenario, and a code-blind session reviewed the expected logs independently.

## Role rotation

The roles (oracles for the properties, scenarios and expected logs; the controller; and the test driver), and how they were rotated at least once.

| Week | Oracles (properties, scenarios, expected logs) | Controller | Test driver |
|---|---|---|---|
| 1 | Remonda: SPEC.md, TEST.md, P1 to P4, M1 and M2 | Remonda: the two `on_input` functions | Remonda: the skeleton, left as the test-first target |
| 2 | Remonda: P2 split into P2 and P3, E1 widened, S7 and S8 | Remonda: the coordinator's run loop, T8 and T9 | Remonda: the P1 oracle and its own test, the toolchain, CI |
| 3 | Tiago Oliveira: P6, S3 and S9. Tiago Simões: S10 and S11 | Tiago Oliveira: T15, T16, T17 and the move timers. Tiago Simões: `Cell` | Tiago Simões: the `Cell` and test-driver tests |
| 4 | Leandro: the B-side P6 scenarios and S15. Remonda: S12, S13, S14, S16 and the reset (E2) | Remonda: T19 to T23 and the reset | Leandro: the fake-hardware tests, the M2 sneak-path grid, the parser tests. Tiago Simões: `scripts/check.py` and the B-side alarm test |

Each of the three roles changed hands at least once: the oracles went from
Remonda in weeks 1 and 2 to Tiago Oliveira and Tiago Simões in week 3 and to
Leandro in week 4; the test driver from Remonda to Tiago Simões to Leandro; the
controller from Remonda to Tiago Oliveira and Tiago Simões and back. Weeks 1
and 2 went into turning the decisions the group had agreed into the
specification and the test plan, which had to exist before the work could be
split along these three roles at all. Once it was split, the thing we had not
done was write down who held which role at any given moment, and that is how
the duplicate work above happened.

## Personal reflections

- **Remonda:** After the group had agreed the language and the first design decisions, I wrote SPEC.md, TEST.md and both state machines, and kept them as the contract the code had to meet. What I would keep is reviewing my own work hard: my first P1 check had its window at the wrong end and was blind to the violations P1 forbids, and I found that myself and gave the oracle a test of its own. What went badly was that on a couple of occasions I started on something without checking first whether anyone else was already on it, and a teammate and I ended up building the same piece in parallel, so one of the two versions was discarded. Next time I would say what I am picking up before I start it.
- **Tiago Oliveira:** I worked mainly on the P6 move-timeout specification and test-first implementation (`S3`, `S9`), and on aligning the timing docs with the scaled-clock `RunContext`. Treating the state machines as a strict contract helped me catch and reject a missing `StopTimer` in `T4` and insist on an end-to-end scenario for `T16`. On the other hand, the agent skipped `mypy` when it was off its `PATH` (leaving a type error I caught locally) and overwrote a teammate's entry in `AGENT_LOG.md`. The main takeaway was to always run the full checks locally and review diffs on shared files before committing.
- **Tiago Simões:** I worked on the Cell and the test driver. Next I went onto testing those cases that were not tested in the other scenarios, which include S10, that is a test with P2 and P3 almost at their boundaries; S11 and B-side alarm testing, that makes sure that the stopped/alarm robot is the correct one; and scripts/check.py. The most useful thing I did was break the code on purpose to see if a test would catch it. When I changed the controller to always raise Alarm(A), all 99 tests still passed, and reading through the tests hadn't shown that. I also checked the agent's expected log for S10 against SPEC.md. The code cancels a pending Done on Move(Out), but the spec never said so, so we fixed the spec and left the log as it was. My Cell was the mistake. I started it from my local main without looking at the other branches, and a teammate's version was already there, so mine was dropped. Next time I'll fetch and check the open branches, and say what I'm picking up, before I start.
- **Leandro:** I mainly worked on the parser tests and the verification passes. I had completed some work that I did not communicate, and a teammate redid it, which wasted effort. The main lesson was to run the check myself instead of trusting an agent summary, and to communicate early what has already been done.

# Agent log

Our record of how group G10 used AI agents on this project, under our own
direction (Assignment, section 7). For each significant task we note the tool
and model, our goal, the context we gave, a summary of what we asked, what we
accepted and how we checked it, and what we rejected or corrected. **Each
member records at least two agent changes they rejected or corrected.**

We work one small task at a time: we decide the specification and the design,
the agent proposes, and we review each step before the next. The expected logs
are ours; where the agent drafted one, a member re-derives it from the
specification, in a session that has not seen the code, before we trust it.

---

## 2026-11-20: Setting up the specification and the skeleton

### What we decided (before asking the agent for anything)

- **Problem and architecture.** We read the brief and the airlock worked
  example and settled that problem 10 maps onto the airlock almost one-to-one:
  the interlocker becomes a zone coordinator, the doors become robots, and the
  "two doors never both open" safety property becomes "two robots never both in
  the zone".
- **Language: Python 3.12.** We chose it over the airlock's Rust/Java, knowing
  we would port the architecture rather than copy it, and that Python's GIL
  forces a wider timing tolerance in the tests.
- **Three design decisions** (recorded as D10, D11, P4/T5 and the v1 scope in
  SPEC.md):
  1. the coordinator owns the light curtain and drives the emergency stop,
     because it knows which robot holds the zone;
  2. a robot auto-leaves the zone at `MAX_DWELL` (T5), which bounds P2;
  3. a lean version 1, in which the curtain is handled only while a robot is in
     the zone, and the movement-timeout fault (P5) is deferred to week 3.

### What we asked the agent to do

- **Tool / model:** Claude (Opus 4.8), agent session, under our direction.
- **Goal:** turn the decisions above into first drafts of the deliverables,
  following the airlock templates.
- **Context we gave:** the assignment brief; the airlock repository (SPEC.md,
  TEST.md, AGENTS.md, scenarios, tracecheck); and the five decisions above.
- **What we asked, in summary:** draft SPEC.md and TEST.md for problem 10, the
  agent context file, the scenario files with expected logs, and a Python
  skeleton with the two decision functions implemented and the plumbing left as
  the test-first target.

### What we accepted, and how we checked it

- The SPEC/TEST structure, the message table, and the two state machines. We
  checked these against the airlock templates and our own design decisions.
- `tracecheck/` copied verbatim (MIT; recorded here as reuse).
- The two decision functions (`on_input`). We traced S1 through them by hand
  and confirmed each transition matches Figures 5 and 6 in SPEC.md.

### What we rejected / corrected, or still have to verify

- [ ] **Expected logs** were drafted by the agent from the spec. Our oracle
      member must re-derive at least S1 and S2 independently (no sight of the
      code) and confirm them, per section 7. Until then we do not treat them as
      checked.
- [ ] **`GRANT_LIMIT` = 11 s** was carried over from the airlock's worst-case
      chain; we must confirm it against our own times during calibration rather
      than accept the inherited number.
- [ ] **Airlock assumptions that must not survive the port**: two *doors*, a
      *passage* sensor, door-specific timings. We checked the drafts for these
      and must keep checking as we extend.

### Rejected / corrected changes (per member, at least two each)

- **<member 1>:** 1) …  2) …
- **<member 2>:** 1) …  2) …
- **<member 3>:** 1) …  2) …

# ADR024: Load budgets and baseline ratchet

Status: accepted (2026-11-14, master plan task M2-13).

## Context and problem

The scorecard axis D6 has no enforced latency, error or memory budget and no load
test. `docs/master-plan/testing.md` section 3 sets the targets. The numbers cannot be
measured on a developer host (3 CPUs, heavily loaded), so the first trustworthy
numbers come from the nightly runner.

## Considered options

1. Enforce the testing.md budgets from day one and fail the nightly on any miss.
2. Run the nightly report-only until a baseline exists.
3. Enforce the budgets, and let a recorded baseline relax a metric until it is tightened.

## Decision

Option 3. `tests/load/budgets.json` holds the budgets and an initially empty
`baseline` map. The nightly (`load-nightly.yml`, Locust with an httpx SSE client over the
stubbed-provider app, 30 users for 15 minutes) fails when a measured metric exceeds its
limit, where the limit is the baseline value if one is recorded, else the budget.

| Metric | Budget |
| --- | --- |
| Time to first delta (`message.delta`) p95 | 1500 ms |
| Inter-event gap p95 | 500 ms |
| Error plus premature close rate | 0.5% |
| Concurrent streams | 30 (3 times the expected 10) |
| RSS growth over the 15-minute soak | 20% |

Ratchet rule: `baseline` holds the limit that is enforced instead of the budget. The first
nightly run on the CI runner sets a baseline for a metric that misses its budget (a relaxation,
by a PR that edits `baseline` and links the report artifact); a baseline may also be set below
the budget to tighten the gate, from measured data with headroom. A baseline may only move
toward the budget when it is above it, and only down when it is below; it is removed once the
metric meets the budget. Raising a baseline needs a new ADR and the owner. A 20-second smoke
profile is for local verification and does not check RSS growth.

## Consequences

- The load run exercises routers, middleware and workflow, not PostgreSQL, Neo4j or a
  provider; it bounds API overhead, not end-to-end latency.
- The local smoke run (5 users, 20 s) met every budget; the soak numbers are measured by the hosted nightly. Three recent hosted full-profile nightlies (2026-12-02 to 12-04) are seeded in `tests/load/reference.json`: ttfe p95 9 to 15 ms, gap p95 21 to 22 ms, no errors, RSS growth 6.5 to 6.8 percent, about 70,000 streams each, all far inside the budgets.

Update (2026-12-06): the load client reports `ttfe` at the first `message.delta`, not the
first event (`run.started` arrives before any answer text), and each failure is counted once in
the error-rate denominator. `baseline` is seeded only for the definition-independent metrics,
below the budgets: error rate 0.1% and RSS growth 12% (reference worst: 0 and 6.8%).
`ttfe` and `gap` are deliberately not seeded: `reference.json` holds first-event data, and a
smoke run showed first-delta p95 near 100 ms (about 500 ms at 30 users on the stub app), so a
tight baseline could turn the nightly red with no way to raise it without an ADR and the owner.

Follow-up (in-repo, owner-free): the first hosted nightly or manual dispatch of
`load-nightly.yml` after this change produces first-delta numbers. Add a first-delta entry to
`reference.json` from that artifact, then seed `ttfe_p95_ms` and `gap_p95_ms` baselines at
about 2 to 3 times the measured p95.

## Confirmation

`tests/load/test_budgets.py` covers the budget comparison, the minimum completed streams, missing samples and that `budgets.json` defines exactly the four budgets with baseline keys among them; the lower-only rule for baselines is enforced in review;
`load-nightly.yml` uploads `load-report.json` each night.

The nightly adds `ZPL-2.1` to the dependency-review allowlist: locust pulls in `zope.event` and `zope.interface` (ZPL-2.1, permissive and OSI-approved) in the `load` group only, which is not shipped in the image.

# Scorecard tooling

The `scorecard/` package (stdlib only, not copied into the runtime image because `.dockerignore`
excludes everything not named by a Dockerfile) turns CI artifacts into `artifacts/scorecard.json` and
enforces ratchets. engineering-standards v1.0.0 has no scorecard tooling, so it lives here and may move to
the shared package later. Design: [master-plan/scorecard.md](../master-plan/scorecard.md) section 5.

## Run it

```bash
just score    # ruff and mypy outputs, offline tests with junit, collect, check (slow)
uv run python -m scorecard collect --artifacts artifacts --out artifacts/scorecard.json
uv run python -m scorecard check --current artifacts/scorecard.json --ratchets scorecard/ratchets
uv run python -m scorecard tighten --current artifacts/scorecard.json --ratchets scorecard/ratchets
```

Inputs in `artifacts/` (each optional): `ruff.json` (`ruff check --output-format json`), `mypy.txt`, `mypy-strict-app.txt` (`mypy --strict src`, the M3-5 typing ratchet), `import-linter.txt` (`lint-imports` output, parsed for `Contracts: N kept, M broken.`), `ruff-cc.json` (`ruff check --select C901` with `lint.extend-select=[]`, so only complexity over 10 counts, over `src scripts evals scorecard contracts`), `vulture.txt` (`vulture` output ending in an `exit=N` line, 0 clean or 3 findings), `ruff-backlog.json` (`python -m scripts.ruff_backlog`: findings of the full standards.md ruleset by family; every family is at zero and the same ruleset is enforced by `extend-select`, so the backlog ceilings only guard against drift),
`unit.xml` and `integration.xml` (junit), `coverage.xml`, `mutation.json` (`{"score": 84.43}`, the killed share of the last weekly campaign),
`image-sizes.json` (`{"api_bytes": 0, "worker_bytes": 0}`), `golden.json` (`{"passed": 0, "total": 0}`), `receipts.json` (see below).
`coverage.xml`, `integration.xml`, `image-sizes.json` and `mutation.json` are not produced by the nightly itself: `scripts/ci_receipts.py` downloads them from CI.
Judged axes come from the latest `docs/evidence/scores/<date>.md`, else `not yet scored`.

A missing input is recorded as `null` with status `missing`, and its criterion is `unmet`, never `pass`.
Criteria without a collector yet (guard violations and negative fixtures in D1, diff coverage in D3, and most of D4, D5, D7, D8) are listed as `unmet`.

Collected from the nightly's own artifacts (criteria only, no ratchet): `D1.import_linter` passes with 0 broken and at
least 5 kept contracts, `D2.max_cc` and `D2.dead_code` pass at 0 findings. `D3.mutation_score` compares the receipt-bound
`mutation.score` (the aggregate killed share of the weekly campaign) with the strictest per-group `target` in
`tests/mutation-baseline.json` (85, graders). It is a coarse aggregate check: the per-group floors and ratchets are enforced
by `scripts/mutation_gate.py` against that same file, not by the scorecard; an unreadable baseline, a missing score or a score without a receipt stays `unmet`.
A tool that did not finish (no `Contracts:` line, no `exit=` line, invalid JSON) is `missing`, never zero findings.

## CI artifacts bound to a commit

`python -m scripts.ci_receipts --repo OWNER/REPO --sha SHA --out artifacts [--wait-minutes N]` fetches, through `gh`,
the `coverage-combined` (offline plus integration lanes), `coverage-integration` (carries `integration.xml`) and
`image-sizes` artifacts of the successful `CI` run whose head commit is exactly `SHA`, and the `mutation-results`
artifact of the latest successful `Weekly mutation tests` run. It writes the files above and `receipts.json`
(`{input file: {sha, run, artifact}}`). A run of another commit, a failed run or a missing artifact leaves the input
absent, so its metric stays `missing`; a number is never borrowed from a different commit. The weekly mutation run is
the one exception by design: it keeps its own commit, and the metric records it. `scorecard collect --sha SHA` stores the
commit under `sha` (omit it for a local collect, which then records none), each CI-backed metric carries `sha` and `run`, and the README rows show the short commit.
When `receipts.json` exists, collect reads a CI input only if it has a receipt and, given `--sha`, only if the receipt names that commit; a stale file without one stays `missing`. `tests.integration_share` is computed whenever this run's `unit.xml` and a trusted `integration.xml` both exist and is reported for information. It has no ratchet: the old floor (0.0513, from 48/934) never ran because the nightly had no integration lane, and the share falls whenever unit tests are added (886 to 2952 unit tests against 48 to 54 integration), so it rewards fewer tests. The real floors are `tests.integration.total` (54) and `tests.unit.total` (2950). `ci_receipts` fetches each source on its own and always writes `receipts.json`. Lookups use `event=push` for the commit and `branch=develop&event=schedule` for the weekly run. `tests/tooling/test_ci_receipts.py` covers this on a fake `gh`, including a `scorecard check` that exits 0 on CI-fed inputs.

## README results table

The results table in `README.md` is generated from a committed, dated snapshot
(`docs/evidence/scorecard-<date>.json`, the output of `scorecard collect`) by `scripts/readme_results.py`.
A metric the snapshot did not measure renders as "not measured in this snapshot"; no number is typed by hand.
To refresh it, collect new artifacts, write the snapshot, then update the README:

```bash
uv run python -m scorecard collect --artifacts <dir> --out docs/evidence/scorecard-<date>.json
uv run python -m scripts.readme_results --write   # --check exits 1 on drift (tests/tooling/test_readme_results.py)
```

## Ratchets

`scorecard/ratchets/*.json` declare, per metric, a `direction` (`lower` or `higher` is better), a `value`
(`null` means not yet measurable; the `source` note says why) and optionally a `pointer` to another file
(`image.json` points at `infra/docker/app/image.json`, which stays the owner of the size ratchet).
`check` exits 1 when a metric is worse than its ratchet and prints a table; `unmet` and `unseeded` rows do
not fail unless `--strict` is given. `tighten` rewrites a ratchet only when the measured value is better
(or seeds a `null`), never the other way. A metric marked `"required": true` (ruff, mypy, unit test totals: what the nightly always produces) fails
`check` when missing, so a crashed tool cannot pass the gate; the nightly and `just score` accept only exit
code 0 or 1 from ruff and mypy. `tests.unit.total` is an exact floor: consolidating or deleting tests
needs a deliberate ratchet edit in the same PR. Loosening a ratchet needs an ADR and the owner.

## Nightly

`.github/workflows/nightly.yml` (cron `0 6 * * *`, 03:00 ART, plus manual dispatch) runs ruff, mypy and the
offline suite, fetches the CI artifacts of the same commit (waiting up to 25 minutes for its `CI` run), collects, uploads `scorecard.json` and `receipts.json` as the `scorecard` artifact (30 days; numbers only, in line
with the artifact privacy boundary in [ci.md](ci.md)) and fails the job on a regression.

`scorecard` is part of the global ruff paths (justfile, `ci.yml`, AGENTS.md, CONTRIBUTING); it is also in the mypy `files` list, with a shrink-only offender list (`tests/tooling/test_mypy_ratchet.py`).

The judged axes include the `Recruiter` lens (`judged.Recruiter`) next to D1 to D8 and P1 to P6.

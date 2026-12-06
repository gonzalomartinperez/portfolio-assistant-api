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

Inputs in `artifacts/` (each optional): `ruff.json` (`ruff check --output-format json`), `mypy.txt`, `mypy-strict-app.txt` (`mypy --strict src`, the M3-5 typing ratchet), `ruff-backlog.json` (`python -m scripts.ruff_backlog`: findings of the full standards.md ruleset by family; every family is at zero and the same ruleset is enforced by `extend-select`, so the backlog ceilings only guard against drift),
`unit.xml` and `integration.xml` (junit), `coverage.xml`, `mutation.json` (`{"score": 0.0}` placeholder),
`image-sizes.json` (`{"api_bytes": 0, "worker_bytes": 0}`), `golden.json` (`{"passed": 0, "total": 0}`).
Judged axes come from the latest `docs/evidence/scores/<date>.md`, else `not yet scored`.

A missing input is recorded as `null` with status `missing`, and its criterion is `unmet`, never `pass`.
Criteria without a collector yet (most of D1, D4, D5, D7, D8) are listed as `unmet`.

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
offline suite, collects, uploads `scorecard.json` as the `scorecard` artifact (30 days; numbers only, in line
with the artifact privacy boundary in [ci.md](ci.md)) and fails the job on a regression.

`scorecard` is part of the global ruff paths (justfile, `ci.yml`, AGENTS.md, CONTRIBUTING); it is also in the mypy `files` list, with a shrink-only offender list (`tests/tooling/test_mypy_ratchet.py`).

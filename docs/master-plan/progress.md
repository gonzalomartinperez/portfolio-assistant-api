# Progress log

Milestone log updated at milestones (ecosystem 3A); the In-flight table is updated on every task merge. A new session reads [RESUME.md](RESUME.md) first, then this file, then runs the resume command (RESUME.md section 3) and continues with the first `todo` row of [roadmap.md](roadmap.md) or the in-progress task below.

## Current state

| Field | Value |
|---|---|
| Current milestone | M6 in-repo work complete on `develop` (2026-12-05); the exit is blocked on external items (paid cassettes and owner judge labels for P3, owner repo toggles and a published Release for D4 and D5, vps-ops for the build-once digest and production SLOs, consumer and sibling repos for P5 and P6, real-provider latency); parked items: M6-1, M6-2 and M6-7 (repository part) done; M6-6 repository part done (release candidates, secrets inventory), vps-ops part handed off and the VM rehearsal parked; M6-3 and M6-4 parked (paid answers or judge runs, owner spot check); M6-5 independent re-score recorded, two consecutive green nightlies pending. Awaiting the orchestrator's verification and tag `checkpoint/M6` (`checkpoint/M1` to `checkpoint/M5` are the orchestrator's too) |
| Date | 2026-11-22 |
| `develop` SHA at M6 end | `1486c67` (PR #232) before this docs PR; M6 start was `d3bd450` (M5 end) |
| Last tag | `checkpoint/M0` |
| **Next item** | **Orchestrator: verify two consecutive green nightly scorecards after this docs PR, then `checkpoint/M6`. Owner: approve the copy draft (`docs/evidence/copy-refresh-2026-11-22.md`) so the lead can run `gh repo edit`; authorize the disposable VM for the MV-R rehearsal; spend for M2-16 and M2-7 (unblocks ADR 018 confirmation, golden 100%, M6-3 and M6-4). M7 only with explicit approval** |
| `engineering-standards` (E1) | Consumed at **v1.0.0** (`1f33be4`); pins are bumped by the weekly dependency PR (#193 merged; `develop` still pins v1.0.0, `1f33be4`, in `ci.yml`) |
| Known issues | Post-M6 hardening merged to `develop` (PRs #254 and #255 on 2026-12-05; #256, #258 and #259 on 2026-12-06): privacy and scanner strict xfails removed (PR #254), strict mypy widened over scripts, scorecard and contracts (#255), flake report matches the real workflow names (#256), adapter and independence import contracts with `allow_indirect_imports` dropped (#258), tightened coverage floors with missing evidence failing and mutation reaching `ci-gate` (#259). Other post-M6 PRs are tracked in `gh pr list`. The 2026-12-07/08 excellence-gap work (PRs #254 to #290) also landed: contract v1.2 with `run.failed` problem members (#266), `Accept` q-value negotiation (#264), first-delta load budgets with a seeded baseline (#261, #274), Prometheus alert rules as code (#267), 12 black-box container journeys (#268), mutation pins that raised the hosted weekly score from 84.43 to 98.63 (#269 to #272, #283), a deterministic golden lane (#260), a generated and drift-checked API reference (#275), the scorecard fed from CI artifacts bound to the producing commit (#263, #276), `lingua` replaced by a function-word detector (the api image fell from 565 MB to 269 MB, #280), a private-data retrieval gate (#279: no-answer queries still returning evidence 10/21 to 5/21; the 0.85 `answerable_core` Recall@5 and at-most-2 targets are NOT met), and the mypy and C901 offender lists emptied (#255, #281 to #290). Open owner items: merge the weekly Dependabot PR #206, golden cassettes (paid), the release, consumer adoption of contract 1.2.0, and the engineering-standards SECURITY.md template link (Scorecard alert #5). Golden replay is not 80/80 yet because no cassettes are committed (recording is paid, owner). The package lives in `src/portfolio_assistant`; the deprecated `src/app` namespace keeps `python -m app.*` and `uvicorn app.main:app` working until vps-ops switches to the `assistant-*` console scripts (ADR 028). The first CI rule ablation (fixture regime, 131 queries) is recorded in `docs/explanation/retrieval.md`. `test_sigterm_replay_unwinds_external_fixture_cleanup` now waits on a readiness event (PR #251; 100/100 runs at nice 15 under load). Ruff backlog is 0 and the whole target ruleset is enforced in CI (PR #250). The published 422 schema now matches the server (PR #249). Open Scorecard alerts are owner or standards items: SecurityPolicy (needs links in the engineering-standards SECURITY.md template, handoff), BranchProtection (required approvers), CIIBestPractices (badge), Fuzzing (not detected), Maintained (time-based); CodeReview was dismissed as won't fix (single maintainer). M5: the nightly scorecard was red from `92e83a6` until PR #219 (`efd1685`) because of the ruff PT and RUF ratchets (fixed by PR #219, which also gates every ruff family on PRs). The portfolio site parser at `3785df8` rejects unknown SSE types, so `run.progress` stays opt-in until the site adopts it. Dependency review now allows `BSD-2-Clause-Views` for grimp (dev-only, import-linter). M6: the weekly mutation gate is enforced and the floors live in `tests/mutation-baseline.json` (ratchets domain 97, application 96, ai 97.5, graders 98 since PR #283, set from the hosted weekly run 47853934308: 98.71, 97.84, 99.29, 98.55; PR runs use the 60% break floor); ADR 018 decided to retire Neo4j after a confirmation run on real embeddings, so Neo4j stays until then |
| Owner toggles pending (input 2, `docs/reference/repo-settings.md`, re-read 2026-12-06) | Require full-SHA pinning (off); immutable releases before M7 (off); merge-commit-only, suggest-update-branch and delete-head-branch settings (merge commit, squash and rebase are all still allowed). Already set: secret scanning, push protection, CodeQL default setup, and the `standard-develop` ruleset that requires `ci-gate` (strict) |
| Pending owner decisions | (1) PAA-D5 20% spot check of bootstrapped judge labels (DR-05); (2) release approvals: M7 promotion and the repo-settings checklist; (3) MV VPS purchase; (4) spend for the parked paid items (M2-16 embeddings snapshot, M2-7 cassette recording campaign), which also unblocks golden 100% (M4-2) and PAA-M4-X; (5) scheduling of PAA-M2-X and PAA-M4-X (52 h of flag-gated assistant-experience work); (6) vps-ops: schedule the console scripts in `releases/production.lock` (M4-5 contract phase); (7) M6: approve the copy draft before `gh repo edit` (M6-7); (8) authorize the disposable Ubuntu 26.04 VM once for the MV-R rehearsal (M6-6) |

## Scorecard snapshot at M0 (baseline, rubrics v2; judged axes are planner estimates until the M3 independent evaluator)

| Axis | Score | Axis | Score |
|---|---|---|---|
| D1 Architecture | 82 | P1 Error contract | 78 |
| D2 Code quality | 58 | P2 Streaming UX | 80 |
| D3 Tests | 66 | P3 Assistant message quality | 50 |
| D4 CI/CD | 70 | P4 Contract docs | 80 |
| D5 Security and supply chain | 68 | P5 Consumer consistency | 74 |
| D6 Performance | 62 | P6 Cross-API consistency | 70 |
| D7 Observability | 72 | Recruiter lens | 66 |
| D8 Docs and DX | 64 | | |

Targets: 95 on every axis; floor 90 only for D7 (VPS, until MV) and P3 (provisional until the owner spot check). Details and evidence: [scorecard.md](scorecard.md), [audit.md](audit.md).

## Independent evaluation at M3 (M3-7, 2026-11-15, commit `5ca4647`)

Scores from [docs/evidence/scores/2026-11-15.md](../evidence/scores/2026-11-15.md) (independent evaluator agent, fresh context, did not see planner scores); they replace the judged M0 numbers above.

| Axis | M3 forecast | Evaluator | Gap tasks (owner: repo lead unless marked) |
|---|---|---|---|
| D1 Architecture | 85 | **89** | met |
| D2 Code quality | 82 | 58 | M4-1 (strict mypy 89 to 0), M4-2 (`search` CC 49), M4-4 (vulture), ruff backlog ratchet burn-down (1,572), C901 gate |
| D3 Tests | 92 | 70 | M6-1 (mutation at target, end warn mode), golden replay after the cassette campaign (owner spend), flake report from nightlies |
| D4 CI/CD | 94 | 78 | M6-6 (release-candidate image with SBOM, provenance, digest), M7-3; scheduled workflows accumulate runs |
| D5 Security | 92 | 76 | M6-6 (SBOM and provenance), owner toggles (full-SHA pinning, immutable releases; secret scanning, push protection and CodeQL are set) |
| D6 Performance | 90 | 50 | `load-nightly.yml` first runs and report (M2-13 follow-up), M4-6 async cleanup |
| D7 Observability | 80 (floor) | 72 | SLOs and inbound `X-Request-ID` propagation (new M4 follow-up), MV for the VPS floor |
| D8 Docs and DX | 92 | 82 | M5-3 (contract docs), M6-7 (copy refresh), first GitHub Release (M7-1, M7-3), one-command fixture demo |
| P1 Error contract | 80 | 55 | M5-1 (RFC 9457, EN and ES messages) |
| P2 Streaming UX | 82 | 76 | M5-2 (`run.progress`), TTFE from the load nightly |
| P3 Message quality | 88 (floor 90 until spot check) | 48 | M2-7 recording campaign (owner spend), M6-3 (judge calibration, owner spot check), M6-4 (live golden pass^3) |
| P4 Contract docs | 94 | 72 | M5-3 (operation descriptions and executable examples) |
| P5 Consumer consistency | 90 | 64 | M5-5 (consumer refresh PRs), first `cross-repo.yml` runs |
| P6 Cross-API consistency | 90 | 70 | M5-1, M4-5 (entry points and health contract phase) |
| Recruiter | 90 | 75 | M6-7, M7-1/M7-3 (release badge), golden replay proof row |

Milestone acceptance rule: M3 is not "reached" by score; this gap list (task IDs above) is the condition for the orchestrator's `checkpoint/M3` decision.

## In-flight tasks (update on every task merge; Status values `todo`, `in-progress`, `done (PR #, SHA)`)

| Task ID | Branch | PR | Status | Notes |
|---|---|---|---|---|
| M0-1 | `docs/master-plan-2026-11` | #140 | done (PR #140, `6766d6a`) | docs-only replacement of `docs/master-plan/` |
| M1 carry-over | `docs/m1-plan-resync` | #144 | done (PR #144, `bb05bef`) | readme-template resync (single-quoted attributes), OD-76 copy, M0 status |
| develop fix | `fix/m1-postgres-fixable-high` | #145 | done (PR #145, `45c6923`) | new fixable HIGH advisories in the Alpine PostgreSQL fixture (krb5-libs, libxslt) |
| M1-1 | `fix/m1-canonical-keys`, `fix/m1-layout-test-ties` | #148, #156 | done (`1aaa0ca`, `9c41993`) | canonical keys, qrels, both-layout integration test, ADR012 |
| M1-2 | `fix/m1-p0-repro-quality-keys` | #154 | done (`b14ebd5`) | P0-2 issue #152; P0-3 not reproducible; evidence `docs/evidence/m1-p0-reproduction-2026-11-14.md` |
| M1-3 | `feat/m1-ci-profiles` | #157 | done (`736f3ff`) | classify + ci-gate (E1 v1.0.0); `Required checks` alias until the owner switches |
| M1-4 | `feat/m1-image-targets`, `chore/m1-image-checks` | #158, #162 | done (`9770548`, `1be2848`) | api/worker targets, bake, hadolint, dockle, structure tests, size ratchet, ADR017 |
| M1-5 | `docs/m1-image-size-spike` | #153 | done (`8734f73`) | `docs/evidence/image-size-spike-2026-11-14.md` |
| M1-6 | `chore/m1-dependabot-weekly` | #159 | done (`45f511b`) | weekly group, guard, policy scripts retired, ADR019 |
| M1-7 | `chore/m1-security-workflows` | #160 | done (`a431468`) | security job, Scorecard, vuln-daily; zizmor 0 high |
| M1-8 | `docs/m1-repo-settings` | #147 | done (`c3c890c`) | `docs/reference/repo-settings.md` with the owner checklist |
| M1-9 | `chore/m1-skills-layout`, `chore/m1-justfile`, `chore/m1-harness-assets` | #150, #151, #161 | done (`e956aa4`, `a507238`, `6b139ee`) | `agent-review.yml` parked (needs an owner-granted provider secret) |
| M1-10 | `docs/m1-psycopg-license-adr` | #146 | done (`a7be65c`) | ADR009, verified licence table |
| M1-11 | `feat/m1-health-entrypoints` | #155 | done (`3025a0d`) | `/healthz`, `/readyz`, console scripts (expand) |

| M2-16 | | | parked | paid embeddings call (DR-04, USD 0.05); the M3 brief forbids paid calls |
| M2-1 | `chore/m2-test-lanes` | #168 | done (`f3cb00b`) | |
| M2-2 | `feat/m2-corpus-snapshot` | #165 | done (`8c48319`) | ADR016 |
| M2-3 | `feat/m2-eval-harness`, `feat/m2-eval-runner` | #170, #171 | done (`f596bcb`, `b2a1673`) | ADR011 |
| M2-4 | `feat/m2-golden-v1`, `feat/m2-full-set` | #173, #181 | done (`27e8ec0`, `93badba`) | sealed holdout (P0-6) |
| M2-5 | `feat/m2-retrieval-harness` | #184 | done (`0ed17bb`) | ranx licences allowed in dependency review (dev-only `eval` group) |
| M2-6, M2-6b | `feat/m2-prompt-registry`, `docs/m2-tracing-adr` | #166, #164 | done (`5c1fef4`, `24b3ec1`) | ADR014, ADR021 |
| M2-7 | `feat/m2-cassettes` | #176 | partial (`7511c8c`) | recording campaign parked (paid, owner) |
| M2-8 | `feat/m2-attack-pack` | #180 | done (`108819a`) | |
| M2-9 | `feat/m2-coverage-gates` | #179 | done (`d3cf6de`) | floors at measured values, diff coverage 90% |
| M2-10 | `feat/m2-property-tests` | #172 | done (`9ea89f6`) | |
| M2-11 | `feat/m2-mutation` | #177 | done (`064a9dc`) | ADR023, warn mode until 2026-11-28 |
| M2-12 | `feat/m2-contract-lane` | #174 | done (`b008399`) | |
| M2-13 | `feat/m2-load-resilience` | #182 | done (`77dbafa`) | ADR024 |
| M2-14 | `feat/m2-scorecard` | #169 | done (`10a6bf3`) | nightly scorecard |
| M2-15 | `feat/m2-judge-scaffolding` | #167 | done (`6a82356`) | |
| M2 fixes | `fix/m2-run-timeout`, `ci/m2-push-concurrency` | #178, #183 | done (`be5e0b0`, `1712b87`) | |
| M3-1 | `docs/m3-readme` | #191 | done (`66090eb`) | results table generated from the scorecard snapshot |
| M3-2 | `docs/m3-diataxis`, `test/m3-doc-links` | #188, #196 | done (`6f3e5f7`, `f282add`) | links test enforces 0 broken links |
| M3-3 | `docs/m3-community-files` | #186 | done (`c549f89`) | release automation per OD-78 |
| M3-4 | `style/m3-ruff-format-100`, `ci/m3-format-only-diff-cover`, `chore/m3-ruff-families` | #194, #192, #195 | done (`8f03851`, `1f4ab7b`, `5ca4647`) | backlog 1,572, ratcheted per family |
| M3-5 | `chore/m3-mypy-scope` | #187 | done (`2e07bbc`) | strict app 202 to 89 |
| M3-6 | `chore/m3-skills-catalog` | #189 | done (`ef205be`) | 15 skills, accuracy 1.00 |
| M3-7 | `docs/m3-progress` | this PR | done | independent evaluator scores |
| M4-1 | `chore/m4-mypy-presentation`, `chore/m4-mypy-bootstrap`, `chore/m4-mypy-scope` | #198, #199, #201 | done | strict mypy over all of `src`, 0 errors |
| M4-2 | `refactor/m4-retrieval-pipeline`, `refactor/m4-complexity-config-web`, `refactor/m4-complexity-indexing-b`, `feat/m4-retrieval-rules`, `refactor/m4-complexity-runs` | #202, #203, #208, #210, #211 | partial | staged pipeline, `rules.toml` and ablation (ADR 015), C901 <= 10 gate over the app; golden 100% (cassettes, owner spend), rule deletions and `evidence_sufficient` open |
| M4-3 | `refactor/m4-source-format`, `refactor/m4-clock-port` | #200, #207 | done | TypeScript parsing in adapters, `Clock` port and wall-clock guard (ADR 022) |
| M4-4 | `chore/m4-import-linter`, `refactor/m4-src-layout` | #212, #214 | done | import-linter contracts, vulture, residual AST guard (ADR 010); `src/portfolio_assistant` rename with `app` shims (ADR 028) |
| M4-5 | `refactor/m4-entrypoints` | #204 | partial | expand phase done; vps-ops lock PR and contract phase parked (vps-ops is outside this repository) |
| M4-6 | `docs/m4-async-boundary` | #213 | done | `to_thread` residual and ratchet, langsmith and prometheus reviews (ADR 029) |
| M4 fixes | `refactor/ruff-backlog-ratchet`, `fix/m4-postgres-libxml2` | #205, #209 | done | ruff backlog back under its ratchets; libxml2 CVE-2026-86144 in the PostgreSQL fixture |
| PAA-M2-X, PAA-M4-X | | | parked | acceptance needs golden 100% on cassettes (owner spend); scheduling needs the owner |
| M4 docs | `docs/m4-progress` | #215 | done (`151b110`) | progress, roadmap statuses, first ablation table |
| M5-1 | `feat/m5-problem-documents`, `feat/m5-stream-failure-messages` | #216, #220 | done (`92e83a6`, `5c6d711`) | RFC 9457 problem documents, Accept negotiation, closed code enum, EN and ES messages; `run.failed` retry advice and messages; ADR 030 |
| M5-2 | `feat/m5-run-progress` | #217 | done (`f52ea90`) | opt-in `run.progress` via `X-Assistant-Progress: 1`; cross-repo `site-stream` job; ADR 020 |
| M5-3 | `docs/m5-contract-docs` | #218 | done (`493563b`) | operation descriptions, validated schema examples, v1.1 frontend handoff |
| M5 fix | `fix/m5-ruff-backlog` | #219 | done (`efd1685`) | ruff PT and RUF back under ratchets; PR-time family ratchet test |
| M5-4 | `docs/m5-progress` | this PR | done (gap list) | independent evaluator: P1 90, P2 72, P3 50, P4 90, P5 55, P6 68 (`docs/evidence/scores/2026-11-22.md`) |
| M5-5 | | | handoff | consumer refresh PRs are the portfolio and backoffice leads'; this repo's handoff and snapshot `5c6d711` are done |
| PAA-M5-X | | | parked | needs PAA-M2-X and PAA-M4-X (owner scheduling); `run.progress` part delivered by M5-2 |
| M6-1 | `test/m6-mutation-scope`, `test/m6-mutation-application`, `test/m6-mutation-graders`, `test/m6-mutation-enforce` | #226, #229, #230, #232 | done (`1486c67`) | full scope (25 files, 3,206 mutants); domain 76.78, application 82.45, ai 81.67, graders 98.42, budget 100; gate enforced; holdout never copied into the sandbox. Acceptance "two consecutive weekly runs" waits for the scheduled runs of 2026-11-23 and 2026-11-30 |
| M6-2 | `docs/m6-neo4j-spike` | #222 (re-applied by #225) | done (`0ae1261`) | ADR 018: multi-hop graph marginal Recall@5 -4.17 points (keep rule +5), retirement gated on the M2-16 confirmation run |
| M6-3 | | | parked | 160 labels need real model answers (cassettes or live runs) and validating the judge needs paid judge calls; agents run no paid evaluation (AGENTS.md); owner 20% spot check (PAA-D5). P3 stays judged |
| M6-4 | | | parked | the full-set replay lane refuses `--scope full` until cassettes exist, and live golden pass^3 is a paid run; both need owner-run `eval-live` jobs under DR-04 |
| M6-5 | `docs/m6-progress` | this PR | done (re-score) | independent re-score `docs/evidence/scores/2026-11-22_m6.md`; two consecutive green nightlies pending (orchestrator) |
| M6-6 | `feat/m6-release-candidate` | #223 | partial (`eb6824e`) | api and worker OCI release candidates with SPDX SBOM, SLSA v1 provenance, verified digest bound to the tested layers, kept as CI artifacts (no push, DR-13); secrets inventory (names only). vps-ops registry entry and Coolify config as code are vps-ops tasks (handoff); the disposable Ubuntu 26.04 VM rehearsal waits for the owner's one-time VM authorization |
| M6-7 | `docs/m6-copy-refresh` | #228 | done in repo (`6f15e06`) | README refreshed; description and topics drafted in `docs/evidence/copy-refresh-2026-11-22.md`; `gh repo edit` waits for owner approval |
| M6 gaps | `feat/m6-inbound-request-id`, `docs/m6-slos` | #227, #231 | done (`10f76ae`, `dbfbd6f`) | D7: inbound X-Request-ID from trusted proxies; SLOs with error budgets |
| M6 rollback rehearsal | `revert/m6-rehearsal-222`, `docs/m6-rollback-reapply` | #224, #225 | done (`62262a2`, `0349630`) | revert merged green, re-applied green; `docs/how-to/roll-back-a-change.md` |

Resume: `git log --oneline --grep 'M4-'`, `gh pr list --state all --search 'M4-'`, then the first `todo` row of roadmap.md.

## Ecosystem status table (nine rows, copy; updated only at milestones; a drift check compares copies)

| Repo | Plan v2 | Milestone reached | Default/integration branch SHA (`develop`; `main` for main-only repos) | Note |
|---|---|---|---|---|
| portfolio | written 2026-11-09 | none | `0a1ff56` (`origin/develop`) |  |
| portfolio-assistant-api | written 2026-11-09 | M6 in-repo work complete, exit blocked on external items (see Current milestone), awaiting checkpoints | `1486c67` (`origin/develop`) | this repo |
| portfolio-backoffice | written 2026-11-09 | none | `e356b13` (`origin/develop`) |  |
| pequeverso | written 2026-11-09 | none | `cbf519c` (`origin/develop`) |  |
| pequeverso-assistant-api | written 2026-11-09 | none | `6912579` (`origin/develop`) |  |
| pequeverso-backoffice | written 2026-11-09 | none | `4d4fb96` (`origin/develop`) |  |
| vps-ops | written 2026-11-09 | none | `f52c3e6` (`origin/main`) | main-only, private |
| pequeverso-marketing | written 2026-11-09 | none | `7d26bf4` (`origin/main`) | main-only, private |
| dropshipping-ops | written 2026-11-09 | none | `8ff0283` (`origin/main`) | main-only, private |

## Milestone log

| Milestone | Date | develop SHA | Scorecard snapshot | What changed | Next item | Known issues | Pending decisions |
|---|---|---|---|---|---|---|---|
| M0 | 2026-11-09 | `6766d6a` (tag `checkpoint/M0`) | see above | v2 plan merged (PR #140) | M1-1 | see above | see above |
| M1 | 2026-11-14 | `1be2848` (tag pending, orchestrator) | not re-scored (scorecard.json arrives with M2-14) | CI profiles and ci-gate, canonical image targets with gates, weekly Dependabot rule, security workflows, harness and skills, health aliases, P0-1/P0-4/P0-5 fixed | M2-16 | P0-2 (#152), P0-6, image budget | owner toggles in repo-settings.md |
| M2 | 2026-11-15 | merged through `0ed17bb` (PR #184) and `b008399` (PR #174) | see the M3 evaluation | test lanes, frozen corpus, eval harness and runner, golden 80 and full 384 + sealed 100, retrieval harness, prompt registry, cassette replayer, attack pack, coverage, property, mutation, contract, load and resilience lanes, scorecard | M3-1 | M2-16 and the M2-7 recording parked (paid) | owner spend for parked items |
| M3 | 2026-11-15 | `f282add` (tag pending, orchestrator) | [scores/2026-11-15.md](../evidence/scores/2026-11-15.md) | README template and results table, Diataxis docs, community files and release automation, ruff 100/double plus family ratchet, strict mypy widened, 15-skill catalog, independent re-score | M4-1 | gap list above | owner toggles and spend |
| M4 | 2026-11-21 | `087aba5` (tag pending, orchestrator) | not re-scored (orchestrator) | strict mypy over all of the app, staged retrieval with declarative rules and ablation, C901 gate, Clock port, import-linter and vulture, `src/portfolio_assistant` layout, async boundary ratchet | M5 | golden waits for cassettes; `src/app` shims until vps-ops switches | owner spend, PAA-M4-X scheduling, vps-ops console scripts |
| M5 | 2026-11-22 | `5c6d711` (tag pending, orchestrator) | [scores/2026-11-22.md](../evidence/scores/2026-11-22.md) (P axes only) | contract v1.1: RFC 9457 problem documents (EN and ES, closed codes, Accept negotiation), `run.failed` retry advice, opt-in `run.progress`, operation descriptions and validated examples, v1.1 frontend handoff, cross-repo site parser job, PR-time ruff ratchet | M6 | consumer adoption pending (site parser rejects `run.progress`); P3 waits for cassettes | owner spend, PAA-X scheduling, vps-ops console scripts |
| M6 | 2026-11-22 | `1486c67` (tag pending, orchestrator) | [scores/2026-11-22_m6.md](../evidence/scores/2026-11-22_m6.md) | mutation at target and enforced, ADR 018 Neo4j spike, release candidates with SBOM and provenance, secrets inventory, rollback rehearsal, inbound request IDs, SLOs, README copy refresh, skills activation 1.00 | two green nightlies, then checkpoint/M6 | M6-3 and M6-4 need paid runs; VM rehearsal needs the owner | copy approval, VM authorization, spend |

# Repository settings (live record)

Recorded 2026-11-14 from the GitHub REST API (read-only `gh api` calls against
`gonzalomartinperez/portfolio-assistant-api`). This file records the live settings;
it does not change them. Agents cannot change repository settings, so every
difference from the target is an owner toggle in the checklist below (master plan
M1-8, owner input 2). A scorecard criterion that depends on an unset toggle stays
unmet until the toggle is set and this file is updated with the new reading.

Re-read the settings with:

```sh
gh api repos/gonzalomartinperez/portfolio-assistant-api \
  -q '{visibility,default_branch,allow_merge_commit,allow_squash_merge,allow_rebase_merge,delete_branch_on_merge,allow_update_branch,security_and_analysis}'
gh api repos/gonzalomartinperez/portfolio-assistant-api/branches/develop/protection
gh api repos/gonzalomartinperez/portfolio-assistant-api/rulesets
gh api repos/gonzalomartinperez/portfolio-assistant-api/code-scanning/default-setup
gh api repos/gonzalomartinperez/portfolio-assistant-api/immutable-releases
gh api repos/gonzalomartinperez/portfolio-assistant-api/actions/permissions
```

## Re-read 2026-12-06

Read-only `gh api` calls on 2026-12-06. Newer than both tables below.

| Setting | Live value (2026-12-06) | Status against target |
|---|---|---|
| Rulesets | `standard-develop`, `standard-main` (branch), `standard-release-tags` (tag), all active; `standard-develop` requires `ci-gate`, strict | met |
| Classic branch protection on `develop` | none (404); the ruleset is the only gate, so the `Required checks` alias in `ci.yml` is no longer required by anything | met, alias removable |
| Secret scanning / push protection | enabled / enabled | met |
| CodeQL default setup | configured | met |
| Dependabot security updates | disabled | met (OD-22) |
| Require full-SHA pinning | off (`sha_pinning_required: false`) | owner toggle open |
| Immutable releases | disabled | owner toggle open (before M7) |
| Merge commit / squash / rebase | allowed / allowed / allowed | owner toggle open (merge commit only) |
| Delete head branch on merge / suggest updating branches | off / off | owner toggle open |
| Secret scanning validity checks / non-provider patterns | disabled / disabled | owner toggle open |

## Re-read 2026-11-22 (M6)

Read-only `gh api` calls on 2026-11-22. Where a value below differs from the 2026-11-14 table, the newer
reading wins.

| Setting | Live value (2026-11-22) | Status against target |
|---|---|---|
| Rulesets | `standard-develop` and `standard-main` (branch) and `standard-release-tags` (tag), all active; `develop` requires `ci-gate` with no bypass actors | met |
| Secret scanning / push protection | enabled / enabled | met |
| Secret scanning validity checks / non-provider patterns | disabled / disabled | owner toggle open |
| CodeQL default setup | configured (`actions`, `python`, `javascript-typescript`) | met |
| Immutable releases | disabled | owner toggle open (before M7) |
| Require full-SHA pinning | off (`sha_pinning_required: false`; every workflow already pins) | owner toggle open |

## Live settings

| Area | Setting | Live value (2026-11-14) | Target (master plan) |
|---|---|---|---|
| Repository | Visibility | public | public |
| Repository | Default branch | `main` | `main` (integration branch `develop`) |
| Merging | Merge commit / squash / rebase | allowed / allowed / allowed | merge commit only (ecosystem 3, PR title as Conventional Commit) |
| Merging | Auto-merge | off | off |
| Merging | Delete head branch on merge | off | on |
| Merging | Suggest updating PR branches | off | on |
| Branch protection `develop` | Required check | `Required checks` (job `checks` in `quality.yml`), strict | `ci-gate`, strict (renamed in M1-3 with a transition PR that requires both names) |
| Branch protection `develop` | Enforce for admins | on | on, no bypass actors |
| Branch protection `develop` | Required approvals | 0 | 0 (solo repository; the agent review chain replaces human review) |
| Branch protection `develop` | Force push / deletion | blocked / blocked | blocked / blocked |
| Branch protection `main` | Same as `develop` | same values as `develop` | same as `develop` |
| Rulesets | Branch and tag rulesets | none (classic branch protection only) | rulesets for `develop`, `main` and tags `v*`, applied by the `engineering-standards` script |
| Security | Secret scanning | disabled | enabled |
| Security | Push protection | disabled | enabled |
| Security | Secret scanning validity checks / non-provider patterns | disabled / disabled | enabled / enabled |
| Security | Dependabot alerts | enabled | enabled |
| Security | Dependabot security updates (PRs) | disabled | disabled (OD-22: criticals ride the weekly PR) |
| Security | Private vulnerability reporting | enabled | enabled |
| Security | CodeQL default setup | not configured (languages detected: actions, python) | configured for `actions` and `python` |
| Releases | Immutable releases | disabled | enabled before the first release (M7) |
| Actions | Allowed actions | all | all, with full-SHA pinning required |
| Actions | Require full-SHA pinning | off | on (every workflow already pins full SHAs) |
| Actions | Default `GITHUB_TOKEN` permission | read | read |
| Actions | Actions may approve PR reviews | no | no |
| Environments | `eval-live`, `production` | none exist | `eval-live` (branch restriction, no reviewer, separate provider key, DR-04 caps in code); `production` (owner as required reviewer), created at MV |
| Apps | GitHub App for release-please | none | not needed: releases follow engineering-standards ADR 0003 (OD-78), a version-bump PR plus `release.yml` with `GITHUB_TOKEN` |

## Owner checklist (one pass; none of these blocks agent work)

Settings ▸ General:

- [ ] Pull requests: allow merge commits only (untick squash and rebase).
- [ ] Pull requests: tick "Always suggest updating pull request branches".
- [ ] Pull requests: tick "Automatically delete head branches".

Settings ▸ Advanced Security (Code security):

- [x] Secret scanning and push protection: enabled (confirmed 2026-12-06). [ ] Validity checks and non-provider patterns: disabled (re-read 2026-12-06), owner toggle open.
- [x] CodeQL analysis: default setup configured (confirmed 2026-12-06).
- [ ] Keep Dependabot alerts on and Dependabot security updates off (already correct).

Settings ▸ Actions ▸ General:

- [ ] Tick "Require actions to be pinned to a full-length commit SHA".

Settings ▸ General ▸ Releases:

- [ ] Enable immutable releases (any time before M7; needed before the first tag).

Later, when the matching task lands (an agent records the request in the PR):

- [x] M1-3: the `standard-develop` ruleset requires `ci-gate` (strict); only removing the transitional `Required checks` job from `ci.yml` is left (a repository change, no owner toggle).
- [x] Rulesets: `standard-develop`, `standard-main` and `standard-release-tags` are active.
- [ ] Create environments `eval-live` (M2 recording) and `production` (MV).

## Criteria that stay unmet until the toggles are set

| Criterion | Depends on |
|---|---|
| D5 secret scanning, push protection and CodeQL on | Set (2026-12-06); no longer blocking |
| D5 full-SHA pinning enforced by policy | Actions pinning toggle (already true in every workflow, checked by zizmor) |
| D4 single required check `ci-gate` | Met by the ruleset; dropping the `Required checks` alias job is the remaining repository cleanup |
| D5 immutable releases | Immutable releases toggle (needed by M7) |

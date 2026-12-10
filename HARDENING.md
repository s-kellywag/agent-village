# Hardening: each original objective and how this public version meets it

Before this kit was written, the owner's engineering agent audited 18 objectives of the private
multi-agent system it comes from (its charters, interface spec, autonomy rules, new-agent playbook,
status-page design notes and incident log) against the code and tests. Verdicts are for the private
system; the right-hand column is what this repository does. "Test" names a file in `tests/`.

| # | Objective | Private system | This version |
|---|---|---|---|
| 1 | Five message types, one route each | Partly: prose only; one handoff went to an inbox its agent never reads | `village lint-routes` checks type, sender, target and the exact registered inbox path (a handoff must record the path it was written to); misroutes, handoffs to the human, questions to agents and unregistered questions fail. The five routes are fixed by the interface spec, not configurable. Test: `test_checks.RouteTests` |
| 2 | One writer per surface or job | Works on two machines via git claim refs; a cloud runner cannot push a ref | Claim files `state/claims/<job>/<date>.json`, created with `O_EXCL`, usable by any scheduler (`village claim`, exit 3 if taken). Test: `test_runner_claims.ClaimTests`. Cross-machine locking still relies on push order (see README limits) |
| 3 | Payloads are closed-key files with validators | Works | Kept: the config, question register, status overrides and task rows are closed schemas; unknown keys are refused by name. Tests: `test_config`, `test_questions`, `test_derive.OverrideTests` |
| 4 | States derived from the task system, not self-reported | Works, but tests ran only inside a manual step; a parity test failed on the main branch | Derivation in `village/derive.py`; every test runs in CI (`.github/workflows/ci.yml`, `scripts/check-all.sh`); the parity test was not carried over. Test: `test_derive.StateTests` |
| 5 | An agent's own status file wins for 3 days | Works, unused | Kept as optional `agents/<id>/status.json`, `overrideMaxAgeDays` (default 3); lapsed, future-dated, unknown-key and leaky overrides are ignored and reported. Test: `test_derive.OverrideTests` |
| 6 | Questions reach the human as dated tasks with context and a recommendation | Not enforced | Question register with required `due`, `options` (2+), `recommendation`, `links`, `reversible`; `village questions lint`. Schema: `schemas/questions.schema.json`. Test: `test_questions.LintTests` |
| 7 | Answers read back through a register | Partly: script, no tests, no fixed field names; many answers never marked acted on | Fixed field names; `village questions unread` lists answers with no `actedOn`, flags stale ones (`answeredStaleAfterDays`), `--strict` exits 1. Test: `test_questions.UnreadTests` |
| 8 | Every agent reads its inbox at start and finish | Not enforced | `village read-inbox <id> --when start/finish` logs a receipt; the page shows "Inbox unread since <date>". Test: `test_derive.InboxTests`. Honest limit: the page shows a missed read, it cannot force one |
| 9 | Never end an unattended run on a question | Not enforced; tasks re-dated 8 to 12 times | `village redate` caps re-dates (`redateCap`, default 2) and turns the next one into one decision question; `lint-tasks` fails on a task past the cap; the runner prompt template says never to end on a question. Test: `test_runner_claims.RedateTests` |
| 10 | Autonomy classes | Partly | `templates/AUTONOMY.md` and `templates/policy.yaml` (decide-and-log, do-then-tell, ask-first; the 3-day silence rule as an option). No claim of machine enforcement beyond what the CLI checks |
| 11 | Every agent has a charter and is registered | Partly: the check passed silently when its input was missing; one agent had an empty charter path | `village check` fails on an agent with no charter, an empty charter, no inbox or no task source, on a charter with no agent, and on a charter folder that matches nothing. Broken fixtures: `tests/fixtures/broken-no-charter`, `broken-orphan-charter`. Test: `test_checks.RegistryCheckTests` |
| 12 | Morning chain cloud-first with claims | Not delivered | Out of scope for a kit. `docs/SCHEDULING.md` documents scheduler examples and the claim pattern |
| 13 | A broken critical system becomes a critical task | Partly, manual | `village health` (and the page banner) turns a stale task source or a failed or missed job log into a critical item; exit 1; optional `--notify` to the configured sink. Test: `test_build.HealthTests` |
| 14 | The human's task cap | Not enforced; two documents disagreed | Optional `human.cap` (`perDay`, `perWeek`); the page shows load against it. Test: `test_derive.HumanLoadTests`. It reports, it does not block filing |
| 15 | "Done when" on every task | Not enforced, not yet approved | Optional: `village lint-tasks --done-when` / `check --done-when`. Off by default. Test: `test_checks.TaskLintTests` |
| 16 | Done means done, with a completed date | Partly: most finish dates were inferred | Adapters supply `completedAt`; a last-edited fallback is labeled "Date is a guess" on the page. Test: `test_derive.StateTests.test_last_done_prefers_completed_and_labels_guess` |
| 17 | Stale surfaces never shown as green | Works on the page; watchdog not armed | The page shows data age and goes amber/red past `dataAmberAfterDays` / `dataRedAfterDays`; undated data is red. No separate watchdog. Test: `test_build.HealthTests` |
| 18 | Privacy-safe inputs for cloud agents | Not built | Documented as a pattern, not code: the public card guard (no digits, links, `@`, `$`, or `publicDeny` words; never a task title) is the only privacy code here. Test: `test_build.PublicGuardTests` |

## Known failures in the private system that this version removes by design

- **Page built before the scene it embeds.** The order lived in a skill's prose and build output was
  committed. Here `village build` runs fetch, derive, cast, layout and render as one function in a fixed
  order, and `dist/` is in `.gitignore`.
- **A test pinned to a commit hash failed on shallow clones.** No test here reads git history; CI runs
  `scripts/check-all.sh` on a fresh checkout.
- **Fixtures crashed on a day with no overdue human task.** The demo data comes from
  `examples/demo-household/make_demo.py` with dates relative to a pinned day, and tests build villages
  with no tasks, no human tasks and no questions.
- **An expired login still claimed the morning slot.** Documented in `docs/SCHEDULING.md`: check your
  credentials before you claim.
- **Hard-coded person, labels and time zone.** The human's id and name, the time zone (IANA) and every
  threshold come from the config; agents map to tasks only by an explicit field or label.

## Must-fix list from the build spec

| # | Item | Where |
|---|---|---|
| 1 | Clean extraction: written fresh, no private data, names, IDs or third-party code | whole tree; `scripts/scan-secrets.py` runs in CI (tokens, keys, 32-hex ids, non-reserved emails, real-looking phone numbers); the owner's private-terms scan (not shipped, since it lists private terms) was run before the push |
| 2 | One registry config replacing the separate looks and rules files | `examples/demo-household/village.yaml`, `village/config.py` |
| 3 | Task-source adapters behind one interface | `village/adapters/` (local, github-issues, notion) |
| 4 | Human configurable, no hard-coded name or labels | `human: {id, name}`; the page says "Needs <first name>" |
| 5 | One build command, one order, no committed output | `village build`; `.gitignore` |
| 6 | CI: tests, layout test, `village check` on the demo, no commit-hash tests | `.github/workflows/ci.yml`, `scripts/check-all.sh`, `tests/browser/layout.mjs` |
| 7 | Time zone and thresholds from config | `timezone`, `thresholds` |
| 8 | Demo household with every state, an override, open and answered-unacted questions | `examples/demo-household/`: the five agents the spec names plus a sixth, a sub-agent, because "just arrived" needs an agent with no tasks |
| 9 | Templates | `templates/` |
| 10 | Register and checks with failing-input tests | `tests/test_checks.py`, `tests/test_questions.py`, `tests/test_runner_claims.py` |
| 11 | Public card sanitizer with a deny list from config | `village/sanitize.py`, `publicDeny` |
| 12 | MIT; canvas art drawn in code | `LICENSE`, `ASSETS.md` |

## Nice-to-haves

- Done: scheduler examples and the claim pattern (`docs/SCHEDULING.md`); notification interface with
  console and file sinks; sample runner prompt (`templates/AGENT-RUNNER-PROMPT.md`); task-cap display;
  Done-when linter (opt-in); `policy.yaml`.
- Roadmap: email or chat notification adapters (left to the user on purpose: nothing here sends
  anything); a runner that reads `policy.yaml` itself; the route and Done-when linters on by default.

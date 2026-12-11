# Agent Village

> **About this repo:** a de-identified, generally adoptable version of a system of agents its author runs every day. Real agents, people, tasks and private notes are replaced with an invented demo household, and everything specific to one household now lives in one config file so anyone can adopt it.

A small kit for running a household of AI agents the way you would run a small team: each agent has a
written **charter**, an **inbox** other agents write to, and tasks in a **task source** you already use.
A set of tested **coordination checks** catches the ways such a setup quietly breaks, and a **status
page** draws every agent as a character in a pixel village: busy, idle, waiting on you, overloaded,
quiet, or just arrived.

It is for anyone running several Claude agents (or any agents) on a schedule who wants to see at a
glance who is stuck and why, and to stop work getting lost between agents. It works with any set of
agents: you describe them in one config file. A made-up demo household ships with it.

![The demo household's village page](docs/screenshots/village-full.png)

## What an "agent village" is

- **Agents** are long-running roles (a coordinator, a study coach, a trip planner...), each a scheduled
  or on-demand AI session with one job.
- **The human** is the one person they all work for. Questions go to them; nothing else does.
- **The village** is the set of rules that keeps the agents from tripping over each other, and the page
  that shows how each one is doing. The page is a status page, not an orchestrator: it never runs an
  agent, it reads what the agents and their tasks say.

## Quick start (about two minutes)

```bash
git clone <this repo> agent-village && cd agent-village
python3 -m venv .venv && source .venv/bin/activate   # needs Python 3.10+; macOS ships 3.9, so there use python3.12 -m venv .venv
python3 -m pip install -e .            # the only dependency is PyYAML
python3 -m village --config examples/demo-household/village.yaml build
open dist/village.html                 # or xdg-open / start; it is a single static file
```

No accounts, tokens or network calls are needed for the demo. Then try the checks:

```bash
python3 -m village -c examples/demo-household/village.yaml check             # every coordination check
python3 -m village -c examples/demo-household/village.yaml questions unread  # answers nobody acted on
python3 -m village -c examples/demo-household/village.yaml health            # stale data, failed jobs
python3 -m village -c tests/fixtures/broken-orphan-charter/village.json check # fails: a charter with no agent
```

Watch a state change: in `examples/demo-household/tasks.yaml` set `STU-1` and `STU-2` to
`status: done` with `completedAt: 2026-12-10`, run `build` again, and Study Coach moves from
"Waiting" to "Idle". (`python3 examples/demo-household/make_demo.py` puts the demo back.)

## Screenshots (demo household, synthetic data)

| Scene and card | Public card |
|---|---|
| ![Hovering the overloaded agent](docs/screenshots/village-hover-overloaded.png) | ![The public card shows only generic lines](docs/screenshots/public-card.png) |

The full page adds a critical-items banner (a failed scheduled job), the human's load against their
cap, the question register (an answer not acted on, a question past its silence window) and a card per
agent. The **public card** is the same scene with fixed, generic lines only: no titles, links, dates or
counts, and the build refuses if any public text has a digit, a link, `@`, `$` or a denied word.

## Concepts

| Thing | Where it lives | What checks it |
|---|---|---|
| Agent | an entry in `village.yaml` | the config schema (closed: an unknown key is an error) |
| Charter | `agents/<id>/CHARTER.md` (from `templates/CHARTER.md`) | `village check`: no agent without a charter, no charter without an agent |
| Inbox | `agents/<id>/INBOX.md`, one `## YYYY-MM-DD from <agent>:` entry per message | `village check` (exists), `lint-routes` (handoffs go to the registered inbox), read receipts on the page |
| Task source | local YAML/JSON file, GitHub Issues, or Notion | adapter contract tests; states are derived from it |
| Question | `state/questions.json` (schema in `schemas/`) | `village questions lint` and `questions unread` |
| Message log | `state/handoffs.jsonl` | `village lint-routes` |
| Schedule and claims | `schedule:` per agent; `state/claims/<job>/<date>.json` | `village check` (cron syntax); `village claim` (one runner per job per day) |
| Status override | `agents/<id>/status.json` (optional) | honored for 3 days, then lapses; leaky or future-dated ones are ignored and reported |

**States** are derived from tasks rather than reported by the agent (thresholds are in the config;
the one exception is the optional status override above, which lapses after three days):
overloaded (3+ of its own tasks past due), busy (in progress or due within 3 days), waiting (on the
human, or on another agent), idle (nothing due soon, finished something this week), quiet (nothing
finished for a week), new (no tasks yet). The page ranks agents that need the human first, then overdue,
then active, and shows at most `cast.max` of them; the rest are listed as resting off-stage.

## Architecture

```mermaid
flowchart LR
  subgraph config[village.yaml]
    A[agents: charter, inbox, taskSource, schedule, look]
    H[human, timezone, thresholds, cap]
  end
  subgraph sources[Task-source adapters]
    L[local file]
    G[GitHub Issues]
    N[Notion - experimental]
  end
  config --> F[fetch]
  sources --> F
  F --> D[derive states]
  D --> C[cast: who is on stage]
  C --> P[layout: every box registered, overlaps refused]
  P --> R[render]
  R --> O1[dist/village.html]
  R --> O2[dist/village-card.html]
  R --> O3[dist/public/village-card.html]
  config --> K[village check / lint-routes / questions / health]
  S[(state/: questions, handoffs, inbox reads, job logs, claims)] --> K
  S --> D
```

`village build` runs fetch, derive, cast, layout and render in one process, in that order, so a page
can never be rendered from a stale scene. `dist/` is build output and is never committed.

Code map: `village/config.py` (schema), `adapters/` (one interface, three sources), `derive.py`
(states), `cast.py` (ranking), `layout.py` (placement and overlap checks), `build.py` (pipeline and
public guard), `checks.py`, `questions.py`, `health.py`, `runner.py` (re-date cap), `claims.py`,
`notify.py` (console and file sinks only), `template/village.html` (the page; canvas art drawn in code).

## Bring your own agents (about five minutes)

1. Copy `examples/demo-household/` to a folder of your own and delete its `agents/*` and `state/*`.
2. For each agent: copy `templates/CHARTER.md` to `agents/<id>/CHARTER.md` and fill it in; create
   `agents/<id>/INBOX.md`.
3. Edit `village.yaml`: set `human` (your id and name), `timezone`, delete the `today:` line, and list
   your agents (`id`, `name`, `role`, `publicRole`, `charter`, `inbox`, `taskSource: {}`, and optionally
   `schedule`, `look`, `parent`).
4. Pick a task source:
   - **local** (default): a `tasks.yaml` with rows `{id, title, agent, status, owner, due, completedAt}`.
   - **GitHub Issues**: `taskSource: {adapter: github-issues, repo: owner/name}`; label issues
     `agent:<id>`, `status:doing|waiting`, `owner:<your id>`, `due:YYYY-MM-DD`. Token from `GITHUB_TOKEN`.
   - **Notion** (experimental): `taskSource: {adapter: notion, database: <id>, properties: {...}}`, token
     from `NOTION_TOKEN`. Tasks map to agents through a select property, never by title keywords.
   - Map your status words with `statusMap` (to `todo`, `doing`, `waiting`, `done`, `cancelled`).
5. Run `python3 -m village -c your/village.yaml check`, then `build`. `templates/NEW-AGENT.md` is the
   same procedure for each agent you add later; its last step is `village check`.

Give your agents `templates/INTERFACE-SPEC.md` and `templates/AUTONOMY.md` (or your edited copies) to
read at the start of every run. `templates/AGENT-RUNNER-PROMPT.md` is a sample prompt for an unattended
run that uses the CLI (claim the job, act on answers, work the due tasks, re-date through the cap, never
end on a question). Scheduling examples: [docs/SCHEDULING.md](docs/SCHEDULING.md).

## What the hardening sweep found and fixed

This is the public, generic version of a private village that has run a real household of about 16
agents for months. Before writing it, the owner's engineering agent audited 18 objectives of the
private system against its code, tests and incident notes. The short version: the page and the state
derivation were solid; most coordination rules were written down but nothing checked them. This kit
turns those rules into tested checks:

- A handoff written to the wrong inbox sat unread for days: **`village lint-routes`** now checks every
  logged handoff targets a registered inbox at its exact path.
- Answered questions were not marked as acted on (19 of 51), with drifting field names: the **question
  register has a fixed schema**, and `questions unread` reports unacted and stale answers.
- Unattended runs re-dated the same task 8 to 12 times: **`village redate`** enforces a cap (default 2)
  and turns the next attempt into one decision question with a recommendation.
- The charter check passed silently when its input was missing: **`village check` fails** on an agent
  without a charter, inbox or task source, a charter without an agent, and a charter folder it cannot find.
- Tests ran only inside a manual step, one test was pinned to a commit hash, and build output was
  committed: **all tests run in CI from a fresh clone**, nothing depends on git history, `dist/` is ignored,
  and the build order is code.
- Hard-coded person, labels and time zone: the **human, time zone and thresholds come from the config**.

Every objective, with its verdict and what this version does about it: [HARDENING.md](HARDENING.md).

## How Claude built it

- **The private system** behind this kit was built over several months with **Claude Code**: about 16
  agents, each a Claude Code session or a scheduled cloud routine with its own charter, using
  **MCP connectors** to read the task list and calendar, **Skills** for the repeatable routines, and
  **Artifacts** published from Claude Code for decision pages. Claude Code wrote the original village page, its
  state derivation and several hundred tests.
- **This repository** was written fresh by a Claude Code build agent (Claude Opus) in one session, from a
  written spec and the hardening audit. Nothing was copied from the private repositories: the code,
  templates, demo household and pixel art were written new and generic, with the private system used only
  as reference for what to build. The canvas art is drawn in code (see [ASSETS.md](ASSETS.md)).
- **Review loop:** the build agent ran the tests, the browser layout check and the privacy scan, then a
  separate Claude reviewer agent read the code against the spec before anything was pushed. It found
  three bugs (a layout case with sub-agents, re-dating finished tasks, an unchecked public title), which were
  fixed with tests before the first commit. The author of a change does not sign it off.
- **What a human decided:** that this should exist and be generic, the rules themselves (charters, the
  five message routes, the autonomy classes, the 3-day silence rule, the task cap), what counts as done,
  and whether and when to publish.

## Limits and known issues

- It is a status page and a set of checks, **not an orchestrator**. It does not run agents, and nothing
  enforces the autonomy policy beyond what the CLI checks (re-date cap, claims, routes, register). The
  agents read the policy and are expected to follow it.
- The GitHub and Notion adapters are **read-only**; `village redate` writes to the local task file only.
  The Notion adapter is **experimental**: tested against a recorded response, not a live workspace.
- Claim files lock one machine with `O_EXCL`; across machines they rely on committing and pushing the
  claim before working (a rejected push means someone else has the slot).
- Inbox read receipts and "unread since" work for file inboxes; URL inboxes show the last receipt only.
- Notification adapters are console and file only. Email, chat or phone pushes are left to you (subclass
  `Notifier`); nothing in this repository sends a message anywhere.
- Name-tag widths are estimated at build time and re-checked in the browser test; very long names in a
  narrow card can still crowd.

Roadmap: a done-when linter in CI by default, a machine-readable policy consumed by the runner, write-back
for the GitHub adapter, and scheduler templates generated from the config.

## Development

```bash
bash scripts/check-all.sh                 # everything CI runs (Python only)
npm ci && npx playwright install chromium
BROWSER=1 bash scripts/check-all.sh       # plus the browser layout check
npm run screenshots                       # re-take docs/screenshots from dist/
```

## License

MIT, see [LICENSE](LICENSE). The demo household, templates and sample data are invented; you may also
reuse their text under CC BY 4.0.

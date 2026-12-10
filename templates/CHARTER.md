# <Agent name>: charter

One file per agent, registered in `village.yaml` (`charter:`). `village check` fails on an agent with no
charter and on a charter with no agent. Keep it short: a page, not a manual. Sections marked * are
checked by `village check` (it warns if a heading is missing).

## Mandate *
One paragraph: what this agent is for, and for whom.

## Scope *
- **In:** what it does.
- **Out:** what stays with another agent or with the human, named.

## Parent and peers
Sub-agent of whom (if any). Which agents it hands work to, or receives work from.

## Source of truth
Where its work lives (folders, files, the task source and how its tasks are labeled), and which wins
when two of them disagree.

## Privacy and limits
Standing rules that bind it, written as rules, not history. What it must never store or publish.

## How it runs
Where and when: scheduler, time, claim name, off-peak rule, rough cost.

## Escalate, do not decide *
What needs the human. The short list of actions it may take without asking (mark it DRAFT until the
human approves it).

## Done when
The observable end state of each recurring output, and how it reports (inbox, task comment, page).

## State of play
Two or three lines, dated. What is in progress and what is blocked.

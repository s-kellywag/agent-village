# Interface spec: how the agents hand work to each other and to the human

Copy this into your village and edit it. Every agent reads it at the start of a run. It is short on
purpose: each rule exists because, without it, work got lost.

## 1. There are exactly five kinds of message, and each has one route

| Kind | What it is | Route | Checked by |
|---|---|---|---|
| **payload** | data a page renders | a committed file in the payloads folder, closed key set | the build refuses unknown keys |
| **task** | work with a date | the task source (local file, GitHub Issues, Notion) | `village check` |
| **question** | a decision only the human can make | the question register, as a dated task for the human | `village questions lint` |
| **handoff** | work for another agent | that agent's inbox, at the exact path in the config | `village lint-routes` |
| **declaration** | something that runs on a clock | the agent's `schedule` in the config | `village check` |

**The rule that decides the route: who has to act?** If the human must decide, it is a question. If
another agent must act, it is a handoff to that agent's inbox. Agent-to-agent traffic never goes into
the human's task list, and questions never hide in an agent's inbox.

**Use the inbox path from the config. Never guess it from a pattern.** A handoff written to a
plausible-looking path that the target agent does not read is lost. Log every message you send in
the message log (`state/handoffs.jsonl`) with `type`, `from`, `to`, `title`, `date` and, for a handoff,
the `inbox` you wrote to. `village lint-routes` fails on a handoff to an agent that does not exist and
on a handoff written anywhere other than the target's registered inbox.

## 2. Payloads carry authored content, never live data

If it would be different tomorrow, it is not a payload: it belongs in the task source, where the page
reads it fresh. A payload has a closed set of keys; propose a new key, never add one silently.

## 3. Questions to the human

- One question is one entry in the register and one task for the human, **dated** (tomorrow by default).
- Every question carries **at least two options, a recommendation, and links** to whatever the human
  must look at to answer. A question that sends the human hunting for context will not be answered today.
- Never re-ask a question the register already holds an answer for.
- When an answer arrives, act on it in the same run and set `actedOn`. `village questions unread`
  lists answers nobody has acted on; answers older than `answeredStaleAfterDays` are flagged stale.

## 4. Read your inbox at the start and the finish of every run

Log a receipt each time: `village read-inbox <id> --when start` and `--when finish`. The page shows
"inbox unread since <date>" for any agent with a message newer than its last receipt.

## 5. One writer per surface, one runner per job

Each file, page or task list has one agent that writes it. Each scheduled job claims its day before it
starts (`village claim <job>`); a second runner that finds the claim taken stops. Across machines,
commit and push the claim file first.

## 6. Never end an unattended run on a question

Nobody is there to answer. Do everything that does not depend on the answer, file the question in the
register with a recommendation, and say what is blocked. An agent that cannot finish a task calls
`village redate <id>`; after `redateCap` re-dates the tool turns the next one into a decision question.

## 7. Done means done

Close a task only when its Done-when is met, with evidence (a commit, a file path, an output), and set
`completedAt` to the day it was really finished. Without `completedAt` the page shows the last-edited
date and labels it a guess.

## 8. Test data is never real-looking

Sample and test data use reserved domains (`example.com`, `*.example`, `*.test`), invented names and
the 555-01xx phone range. Never copy real records into a fixture.

## 9. A broken critical system is a critical task

A failed scheduled job or a stale task source shows at the top of the page (`village health`). The
agent that finds it files a task to fix it the same day, tries the fix first, and asks the human only
for what only the human can do (a login, a payment, a device).

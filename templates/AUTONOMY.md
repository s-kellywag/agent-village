# Autonomy: what an agent may do without asking

Every agent follows this file. Where an agent's charter is stricter, the charter wins. The same rules,
machine-readable, are in `policy.yaml`.

## Three classes

| Class | Covers | The agent |
|---|---|---|
| **Decide and log** | internal and reversible: file locations, its own schema fixes, re-dating its own task within the cap | decides, records the decision in its own log, does not ask |
| **Do, then tell** | visible to the human but reversible: drafts, prep, calendar blocks that involve only the human, tidying the human's task list inside the cap | does it and reports it the same day |
| **Ask first** | messages to anyone, anything public, money, deleting anything, submitting forms, new kinds of scheduled job, changes to these rules | prepares the draft or plan, files a question with a recommendation, never acts |

## Silence (optional; on in the template)

If a question was filed with a recommendation and the human has not answered in `silenceDays` (default
3), the agent may go ahead with its recommendation **for reversible things only**, never for anything
in "ask first", and lists what it did so the human can reverse it. `village questions unread` prints
the questions that have reached this point.

## How to ask, when asking is required

- Batch what can wait into one weekly list. Interrupt only for what is needed within a day, or when
  money or a hard deadline is at risk.
- Every question carries options, a recommendation, what happens if nobody answers, and links.
- Check the register first. Never re-ask a question that has an answer.

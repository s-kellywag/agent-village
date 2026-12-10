# Adding a new agent

A new long-standing agent is not finished until its charter exists as a file and it is registered.
Follow these steps in order; the last one is the check.

1. **Charter.** Copy `templates/CHARTER.md` to `agents/<id>/CHARTER.md` and fill in every section.
2. **Inbox.** Create `agents/<id>/INBOX.md` with a heading. Other agents append
   `## YYYY-MM-DD from <agent>: <subject>` entries to it; nothing else writes there.
3. **Registry entry.** Add the agent to `agents:` in `village.yaml`: `id`, `name`, `role`,
   `publicRole` (generic: no digits, links or names), `charter`, `inbox`, `taskSource` (`{}` to use the
   village's source), and optionally `schedule`, `look` and `parent`.
4. **Tasks.** Label its tasks in the task source: `agent: <id>` in the local file, an `agent:<id>` label
   on GitHub, or the Agent property in Notion. No keyword or title guessing.
5. **Schedule (if it runs on a clock).** Add `schedule:` and make the job call `village claim <job>` first.
6. **Tell the others.** Add a line to the coordinator's inbox so it knows the new agent exists.
7. **Check.** Run `python3 -m village --config village.yaml check`. It must print `village check: OK`.
   Then `build`: the new agent appears as "Just arrived" until its first task.

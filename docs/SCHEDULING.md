# Scheduling agents, and the claim pattern

The village does not run agents; your scheduler does. Whatever runs the job, the first step is a claim,
so two schedulers (say a laptop and a cloud runner) never both do today's run.

```bash
python3 -m village -c village.yaml claim nightly-runner --by laptop || exit 0   # exit 3 = someone else has it
```

The claim is `state/claims/nightly-runner/<date>.json`, created atomically. On one machine that is the
whole lock. Across machines, commit and push the claim file before doing the work; if the push is
rejected, pull: if the claim is now someone else's, stop.

**Check credentials before you claim.** A runner whose login has expired must not take the slot and then
fail; check access (a cheap read of the task source) first, then claim.

Record each job's outcome so `village health` can see it:

```bash
echo '{"job": "nightly-runner", "lastRun": "'"$(date +%F)"'", "status": "ok", "maxAgeDays": 1}' > state/jobs/nightly-runner.json
```

## cron (Linux, macOS)

```cron
30 5 * * *  cd /path/to/village && ./run-agents.sh >> state/runner.log 2>&1
```

## launchd (macOS)

```xml
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
  <key>Label</key><string>example.village.nightly</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>-lc</string><string>cd ~/village &amp;&amp; ./run-agents.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>5</integer><key>Minute</key><integer>30</integer></dict>
  <key>StandardOutPath</key><string>/tmp/village-nightly.log</string>
  <key>StandardErrorPath</key><string>/tmp/village-nightly.log</string>
</dict></plist>
```

## GitHub Actions schedule

```yaml
on:
  schedule: [{cron: "30 5 * * *"}]
jobs:
  run:
    runs-on: ubuntu-latest
    permissions: {contents: write}
    steps:
      - uses: actions/checkout@v4
      - run: pip install -e .
      - run: python3 -m village -c village.yaml claim nightly-runner --by actions
      - run: git add state/claims && git commit -m "claim nightly-runner" && git push   # a rejected push means another runner has it
      - run: ./run-agents.sh
```

## A scheduled Claude Code session or cloud routine

Point its prompt at `templates/AGENT-RUNNER-PROMPT.md` (or save that file as a Claude Code skill). The
prompt's first step is the claim, and it ends with a short report, never with a question.

## `run-agents.sh` (sketch)

```bash
#!/usr/bin/env bash
set -euo pipefail
python3 -m village -c village.yaml claim nightly-runner --by "$(hostname)" || exit 0
python3 -m village -c village.yaml questions unread
python3 -m village -c village.yaml runner
# ... start your agent session(s) here, e.g. a headless Claude Code run with the runner prompt ...
python3 -m village -c village.yaml check
python3 -m village -c village.yaml build
python3 -m village -c village.yaml health --notify || true
```

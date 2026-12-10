#!/usr/bin/env bash
# Everything CI runs, in order. Run from the repo root on a fresh clone:  bash scripts/check-all.sh
# Set BROWSER=1 to add the browser layout test (needs `npm ci` and `npx playwright install chromium`).
set -euo pipefail
PY=${PYTHON:-python3}
DEMO=examples/demo-household/village.yaml

echo "== secrets and contact-detail scan"
$PY scripts/scan-secrets.py .

echo "== unit tests"
$PY -m unittest discover -s tests -t . -v 2>&1 | tail -3

echo "== demo data is what make_demo.py generates"
$PY examples/demo-household/make_demo.py --check

echo "== village check on the demo (must pass)"
$PY -m village -c "$DEMO" check

echo "== village check on the broken fixtures (must fail)"
for f in tests/fixtures/broken-*/village.json; do
  set +e; $PY -m village -c "$f" check >/dev/null; code=$?; set -e
  if [ "$code" != "1" ]; then echo "FAIL: $f exited $code; it must fail its checks with exit 1"; exit 1; else echo "ok: $f fails its checks as it should"; fi
done

echo "== lint-routes, questions lint, lint-tasks on the demo"
$PY -m village -c "$DEMO" lint-routes
$PY -m village -c "$DEMO" questions lint
$PY -m village -c "$DEMO" lint-tasks

echo "== build: the demo and the two adapter examples"
$PY -m village -c "$DEMO" build --out dist
$PY -m village -c examples/github-issues/village.json build --out dist/github-issues
$PY -m village -c examples/notion/village.json build --out dist/notion
test -s dist/village.html && test -s dist/village-card.html && test -s dist/public/village-card.html
if grep -rlE "/Users/|/home/runner" dist/*.html dist/public/*.html; then echo "FAIL: absolute path in output"; exit 1; fi

if [ "${BROWSER:-0}" = "1" ]; then
  echo "== browser layout test"
  node tests/browser/layout.mjs dist
  node tests/browser/layout.mjs dist/github-issues
fi
echo "== all checks passed"

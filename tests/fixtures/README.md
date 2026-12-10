# Test fixtures

Deliberately broken villages. `village check` must FAIL on each:

- `broken-no-charter/`: agent `alpha` is registered but its charter file does not exist.
- `broken-orphan-charter/`: `agents/ghost/CHARTER.md` exists but no agent in the config points at it.

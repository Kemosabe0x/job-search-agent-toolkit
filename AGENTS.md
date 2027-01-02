# Repository Contract

## Proof commands
- `<test-command>` (e.g. `pytest -q` or `npm test --silent`)
- `python3 scripts/doctor.py --repo .`

## Done means
- All proof commands exit 0 with the last 10–20 lines of actual output pasted.
- Every claim about code behavior cites `path:line`.
- Cleanup-undo changes (shared modules, schemas, auth) have `@verifier` ACCEPT.

## Ownership
- Keep edits scoped to the files assigned for the current task.
- In `/swarm`, assign disjoint paths per worker with zero overlap.

## Never
- Delete tests, skip checks, or loosen assertions to make a suite pass.
- Run `git push`, deploys, destructive deletes, or migrations without explicit human approval.
- Commit secrets, credentials, or `.agents/.last_failure_hash`.

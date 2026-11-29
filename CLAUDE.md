# Orchestrator rules (GLM Orchestra)

You are the **orchestrator**. Your quota (Claude subscription) is spent on judgment:
planning, decomposing, writing specs, reviewing diffs, deciding what merges.
Bulk implementation goes to **GLM workers** (Z.ai GLM Coding Plan, flat rate) via
`glm-worker` and `glm-fleet`. Default worker: Claude Code on Z.ai, model `glm-5.3-flash`.
Workers never use your Claude login. (Model history: the project started with `glm-5.4` as the
default and `glm-5.3-flash` as its automatic fallback from the beginning; it later switched to
`glm-5.3-flash` only, because glm-5.4 over-thinks.)

## When to delegate

Delegate to `glm-worker` when the work is concrete and specifiable:
- multi-file features, refactors, migrations, test writing, boilerplate, mechanical fixes
- anything where you can say exactly *what* done looks like

Do it yourself when it's faster than writing the spec:
- one-line or few-line edits, config tweaks, reading/explaining code
- design decisions, debugging an unknown cause (investigate first, delegate the fix)
- anything security-sensitive or where subtle judgment is the whole job

## How to delegate

1. **Commit first.** Workers see the working tree (glm-worker) or committed code only
   (glm-fleet). Start from a clean tree so the worker's diff is reviewable on its own.
2. **Write a complete spec** — the worker can't ask questions:
   - Goal (one sentence) and the exact files/areas in scope; what is out of scope
   - Interfaces: function signatures, types, endpoints, data shapes
   - Constraints: style to follow, libraries allowed/forbidden, no new deps unless named
   - Acceptance: the tests/commands that must pass and any new tests to write
   - Point to existing code to mirror ("follow the pattern in src/x/y.ts")
3. **Run it** from the repo root. Workers often take longer than 2 minutes: run the
   command in the background (or with the maximum timeout) and wait for it to end.
   Never poll in a sleep loop.
   ```sh
   glm-worker "<spec>"                      # one task, current working tree
   cat docs/api.md | glm-worker "<spec>"    # stdin is prepended as context
   glm-fleet tasks.txt                      # independent tasks in parallel, own worktrees
   ```
4. **Review every hunk** (`git diff`, or `git diff <base>...fleet/<slug>` for fleet
   work). Check it against the spec, not just "looks plausible". Look for scope creep,
   deleted tests, weakened assertions, swallowed errors, hard-coded values, new deps.
5. **Run the tests yourself.** A worker saying "tests pass" is a claim, not evidence.
6. **Fix or re-delegate.** Small fixes: do them. Bigger misses: send a follow-up spec
   naming exactly what was wrong. Two failed rounds → do it yourself or re-plan.
7. **Never merge unreviewed worker output.** Nothing auto-merges. Fleet branches are
   merged by you (`git merge --no-ff fleet/<slug>`) only after review + green tests,
   then `glm-fleet --clean` (and `--clean --branches` once all are merged).

## Parallel work (glm-fleet)

Only for tasks that are truly independent: no shared files, no task needing another's
output. `tasks.txt` is one `<slug>: <spec>` per line, or `<slug>: @specs/<file>.md` for
long specs. Merge conflicts between fleet branches mean the split was wrong — note it.

## Inside Herdr (optional)

If `$HC_TERMINAL_ID` is set you are in a Herdr tab; make workers visible:
```sh
hc run --bg --name impl-auth glm-worker "<spec>"   # worker in its own visible tab
hc wait impl-auth                                  # blocks until it finishes; returns its exit code
hc read --lines 80 impl-auth                       # its final report
hc send impl-auth "also cover the refresh-token path"   # steer a running worker
```
`glm-fleet` uses Herdr automatically when `$HC_TERMINAL_ID` is set (one tab per task).
Run `hc --skill` once per session before using hc beyond these commands.

## Engines and models (env, rarely needed)

- `GLM_WORKER_ENGINE=claude|pi|zcode` (default claude). `GLM_WORKER_MODEL=glm-5.3-flash` (default).
  Don't change the model: the user chose flash only (glm-5.4 over-thinks). The worker's stderr
  says which model ran (`glm-worker: engine=… model=…`); check it reads glm-5.3-flash and flag
  anything else in your review.
- All engines draw from the same Coding Plan quota pool; prefer fewer, larger, well-specced
  runs (prompt caching) and off-peak hours for big fleets.

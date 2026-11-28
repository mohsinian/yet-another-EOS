---
description: Split work into independent tasks and run them in parallel with glm-fleet, then review each branch
argument-hint: <the larger piece of work to split up>
---

Run this as a GLM fleet, following CLAUDE.md:

$ARGUMENTS

Steps:
1. Plan the split. Each task must be independent: no shared files, no task needing
   another's output. If it doesn't split cleanly, say so and use /implement instead.
2. Commit any pending changes. Workers only see committed code.
3. Write `tasks.txt` at the repo root, one `<slug>: <spec>` per line. Put long specs in
   `specs/<slug>.md` and reference them as `<slug>: @specs/<slug>.md`. Each spec is
   complete on its own (goal, scope, interfaces, constraints, acceptance tests).
4. Show me the task list (slugs + one line each), then run `glm-fleet tasks.txt` as a
   background/long-timeout command. In Herdr it opens one tab per task automatically.
5. For each `fleet/<slug>` branch: read the worker report (log path in the summary),
   review `git diff <base>...fleet/<slug>` hunk by hunk, and run the tests in its worktree.
6. Report per branch: ready to merge / needs fixes (what) / reject (why).
   Do not merge until I say so. After merging: `glm-fleet --clean`, then
   `glm-fleet --clean --branches`.

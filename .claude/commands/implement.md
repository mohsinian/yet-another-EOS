---
description: Plan a change, delegate the implementation to a GLM worker, then review and test it
argument-hint: <what to build or change>
---

Implement this with the orchestrator/implementor split from CLAUDE.md:

$ARGUMENTS

Steps:
1. Read just enough of the codebase to plan. If the task is tiny (a few lines), do it
   yourself and stop here.
2. Make sure the working tree is clean (commit or stash first, and tell me if you did).
3. Write a complete worker spec: goal, files in scope and out of scope, interfaces,
   constraints, acceptance commands/tests, existing code to mirror. Show me the spec
   in one short block before running it.
4. If the task splits into 2+ truly independent parts (no shared files), write
   `tasks.txt` and use `glm-fleet tasks.txt` instead; otherwise run one worker:
   - In Herdr (`$HC_TERMINAL_ID` set): `hc run --bg --name impl-<slug> glm-worker "<spec>"`,
     then `hc wait impl-<slug>` and `hc read --lines 80 impl-<slug>`.
   - Otherwise: `glm-worker "<spec>"` as a background/long-timeout command.
5. Review every hunk of the diff against the spec. Run the tests/build yourself.
6. Fix small issues directly; re-delegate bigger misses with a precise follow-up spec.
7. Report: what changed, test results, anything you fixed or doubt. Do not commit or
   merge until I say so (fleet branches stay unmerged).

# Start prompt for feature 1

Open the folder `C:\Enclave` in Claude Code with the account that writes the code. If the app offers a worktree, leave it off. Paste the text below as the first message.

```text
Build feature 1 of Enclave ("Docker stack and first page") in this folder, C:\Enclave.
I approved the plan. The setup is done and tested, and the first code exists:
the checked boxes in the plan show what is done.

Read these first, completely:
1. CLAUDE.md
2. docs/handover.md
3. docs/plans/2026-12-31-feature-01-docker-stack.md
Look into docs/spec/ whenever the plan points there.

Start:
1. Check four things: you work in C:\Enclave itself and not in a worktree (the secret file
   and the venv are only here), Docker Desktop runs (docker compose ps), you are on the
   branch feature/01-docker-stack, and git status shows nothing except my own small piece,
   if I have just written it.
2. Begin at the first open box of the plan. Go on task by task, until task 8, step 5 is done.

For every task:
1. Tell me in a few short, plain sentences what we build and why. I am learning.
2. Follow the steps in their order: write the test, run it, see it fail for the right reason,
   write the code, see it pass. Compare every result with "Expected" in the plan.
3. Run all checks of the task. Then check off its boxes in the plan, and commit with the
   message from the plan.
4. Tell me what works now and how I can try it. Then go on with the next task.

Two small pieces are mine: overall() in api/src/enclave/health.py (task 2) and badgeFor() in
web/src/shell/badge.ts (task 6). Write the test, leave TODO(human) with the hint from the plan,
then stop and tell me that it is my turn. If I answer "you do it", write it yourself.

If something in the plan does not work: find the cause, make the smallest change that still
fits docs/spec/, and write it down in docs/features/01-docker-stack.md under
"What is different from the plan".

Stop and ask me before you
- send anything to GitHub. The repository was public on 2026-12-31 and must be private first
  (task 8, step 6),
- change a rule in CLAUDE.md or in docs/spec/,
- delete something that you did not make.

If your account has the skills superpowers:executing-plans and
superpowers:test-driven-development, use them. If not, the steps above are enough.

You are done when every box up to task 8, step 5 is checked, every command in the list of
task 8, step 1 ends with 0 on this PC, and I have seen the page with the card "Running".
```

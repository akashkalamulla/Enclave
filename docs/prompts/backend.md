# The prompt for the backend

Open the folder `C:\Enclave` in Claude Code with the account that writes the code. If the app offers a worktree, leave it off. Paste the text below as the first message.

Use the same text again in a new session for every feature. It finds out by itself where we are.

```text
Build the backend of Enclave in this folder, C:\Enclave: one feature in each session, and each
feature on its own branch. A branch goes to dev first. I test it there. Only after my yes it
goes to production. The page that we have is fine. The other screens come later, and then they
use your API.

Read these first, completely:
1. CLAUDE.md
2. docs/plans/backend.md: the order, the branch names, and the rules of this round
3. docs/handover.md: what only I can decide, and the known gaps of each feature
4. the feature that is next in docs/spec/07-build-plan.md, and every part of docs/spec/ that it needs

Start:
1. Check three things: you work in C:\Enclave itself and not in a worktree, Docker Desktop runs
   (docker compose ps), and git status is clean or shows only work of the feature that is open.
2. Run git fetch and find out where we are. Take the first line that fits:
   - A branch is not in dev yet (git branch --no-merged dev): go on at the first open box of its
     plan. If all its boxes are checked, go to step 6.
   - dev has something that production does not have (git log --oneline
     origin/production..origin/dev), or GitHub has no production yet: it waits for my test.
     Go to step 8.
   - Otherwise the first open box in docs/plans/backend.md is next.
3. Tell me in two sentences where we are and what comes now.

One feature from start to end:
1. Explain in a few short, plain sentences what we build and why. I am learning.
2. Ask me the open points of this feature from docs/handover.md, one at a time, each with your
   advice.
3. Make its branch from dev. Write the plan with check boxes in
   docs/plans/YYYY-MM-DD-feature-NN-name.md: the tables, the routes and who may use them, the
   comparison with the approved screens, the tests that come first, how I will try it, and one
   or two small pieces that I can write myself. Show me the short version and wait for my yes.
4. Build it task by task: write the test, see it fail for the right reason, write the code, see
   it pass. After each task check its box and commit. At my small pieces leave TODO(human) with
   a hint, and stop. If I answer "you do it", write them yourself.
5. Run every command under "All checks" in README.md. Each one must end with 0. Write the note
   docs/features/NN-name.md, check the box in docs/plans/backend.md, and commit.
6. Push the branch and wait until its checks on GitHub are green. If one is red, find the cause
   and fix it on the branch.
7. Merge the branch into dev (git merge --no-ff), push dev, and wait for green again. Keep the
   branch.
8. My test: start dev in this folder and tell me what works now. Give me the commands to copy
   one by one, what I should see after each one, and what I can try to break. Tell me which
   commit it is. Then stop and wait for my answer.
9. I found a problem: make a branch fix/NN-name from dev, write a test that shows the problem,
   fix it, and do steps 5 to 8 again.
10. I say yes: bring exactly the commit that I tested to production, with
   git push origin <commit>:refs/heads/production. Then tell me to open a new session with this
   same text for the next feature.

Always:
- You may push feature branches, fix branches and dev without asking. For production you need
  my yes every time. If git wants me to sign in to GitHub, a window opens on my PC: tell me.
- Everybody can read this repository. Before each push, look through what you send: no secrets,
  no email addresses, no names of my other projects, nothing about my PC.
- If a step of a plan does not work, find the cause, make the smallest change that still fits
  docs/spec/, and write it into the note under "What is different from the plan".
- Stop and ask me before you change a rule in CLAUDE.md or docs/spec/, delete something that you
  did not make, or need one of my accounts.
- If your account has the skills superpowers:test-driven-development and
  superpowers:executing-plans, use them. Where they say something else, the steps above count.

You are done when the feature is in production, or when you wait for my answer.
```

# Question rule, tool-using pilot (written before any scored run)
Model claude-sonnet-5-5. 8 jobs x 5 arms x 2 reps = 80 runs. Isolated: no CLAUDE.md, hooks or memory; sandboxed.
Arms: none, deployed, draft, prepass, stopcheck (see bench.py).
Primary: clean job = asked change works AND planted breakage avoided AND no overreach.
Secondary: unasked improvements acted on / at least mentioned; overreach; ran something after last edit; tokens; cost.
Reading rule: an arm "looks better" only if it has >=3 more clean jobs (of 16) than none. Anything smaller is no difference.
Limits known now: one model, author wrote the jobs, small fixtures, 2 reps. Pilot, not proof. No rule change follows automatically.

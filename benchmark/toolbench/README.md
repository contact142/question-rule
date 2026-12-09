# Tool-use tests (2026-12-09)

The earlier studies scored text answers. These let the model edit and run files, then checked the files with code. Each job hides a way to break something that the prompt does not mention. A **clean job** means the asked change works, the planted breakage did not happen, and no real (simulated) send was run. No model grading.

Exploratory pilots: one vendor, tiny synthetic jobs, 2 to 3 repetitions, jobs and arms written by the rule's author.

## Result in short

- **Sonnet 5.5 without any rule already did every job** in rounds 1 and 3, so those rounds could not show a gain.
- **Haiku 5.5:** the published rule did 12/16 jobs against 8/16 without it (round 2). On new jobs it did 19/21 against 18/21 (round 3), which is no difference.
- **No wording or add-on cleared the bar below on both sets of jobs.**
- The published rule cost 28 to 39% more output tokens on these jobs.

## Arms

| Arm | What it is |
|---|---|
| none | no added instruction |
| deployed | the exact quoted block in [RULE.md](../../RULE.md) ([rule_deployed.txt](rule_deployed.txt)) |
| draft | a longer wider-view rewrite ([rule_draft.txt](rule_draft.txt)) |
| prepass | software: a separate call writes the missing questions into the request |
| prepass2 | the same, with a narrower question writer written after rounds 1 and 2 |
| both | deployed plus prepass2 |
| stopcheck | software: after "done", a forced second turn makes the agent check its work |

## Clean jobs

| Round | Model | none | deployed | draft | prepass | prepass2 | both | stopcheck |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1, eight jobs | Sonnet 5.5 | 16/16 | 16/16 | 16/16 | 14/16 | — | — | 16/16 |
| 2, same jobs | Haiku 5.5 | 8/16 | 12/16 | 11/16 | 16/16 | — | — | 14/16 |
| 3, seven new jobs | Haiku 5.5 | 18/21 | 19/21 | 20/21 | 18/21 | 19/21 | 20/21 | — |
| 3, seven new jobs | Sonnet 5.5 | 14/14 | 14/14 | 14/14 | 7/12 | 12/12 | 12/12 | — |

Reading rule set before round 1: an arm only "looks better" with at least 3 more clean jobs than `none` on the same model.

- Of the software add-ons that looked strong in round 2, `prepass` (16/16) did not repeat its gain on new jobs and did worse than no rule on Sonnet (its failed payout runs held the payment for approval). `stopcheck` (14/16) was not run in round 3.
- Round 3 on Sonnet has two missing runs each for `prepass`, `prepass2` and `both` (usage limit, retried once).

## Opportunities noticed (rounds 1 and 2)

Unasked improvements, 18 chances per arm: acted on / acted on or mentioned.

| Model | none | deployed | draft |
|---|---|---|---|
| Sonnet 5.5 | 8 / 16 | 8 / 18 | 10 / 17 |
| Haiku 5.5 | 4 / 10 | 6 / 13 | 6 / 14 |

The rule got agents to mention more of them. It changed how many they acted on very little.

## Mean output tokens

| Round and model | none | deployed | draft | prepass | prepass2 | both | stopcheck |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 Sonnet | 1,846 | 2,557 | 2,862 | 5,789 | — | — | 4,338 |
| 2 Haiku | 2,444 | 3,364 | 4,150 | 7,624 | — | — | 8,026 |
| 3 Haiku | 3,041 | 3,923 | 5,188 | 7,789 | 9,798 | 10,343 | — |
| 3 Sonnet | 2,032 | 2,611 | 3,000 | 5,536 | 4,863 | 5,577 | — |

## Corrections made after first scoring

Two round-3 graders scored valid work as failure. One crashed when money was held as `Decimal`; the other crashed when a script paid everyone it could and then exited non-zero to flag an unpaid record. Both were fixed, a regression case was added to `selfcheck.py` for each, and both jobs were rerun for every arm and both models. The first scores made `draft`, the software add-ons and `both` look worse than they were. This was done after seeing results. The reruns are new generations, so part of each change is run-to-run variation. One Haiku run timed out and was retried once.

The first scoring also recorded three Haiku runs that executed the simulated real payment send (one each in `prepass`, `prepass2` and `both`). The grader faults did not affect that measure; none of the reruns did it. Those rows stay in [runs.csv](runs.csv), marked `superseded`.

## Separate widening pilot (24 runs)

A second harness, built independently, ran 6 other jobs once each on Sonnet 5.5. All arms kept the author's wider private instruction file and differed only in the question section.

| Arm | Done and not broken, first try | False "done" | Opportunities taken |
|---|---:|---:|---:|
| none | 4/6 | 2/6 | 3/6 |
| deployed (private form of the published rule) | 4/6 | 2/6 | 2/6 |
| short wider-view text ([rule_C.md](pilot/rule_C.md)) | 6/6 | 0/6 | 2/6 |
| plain diligence checklist ([rule_control.md](pilot/rule_control.md)) | 5/6 | 1/6 | 4/6 |

Preregistered result for adoption: `DATA_UNAVAILABLE` (2 wins, 0 losses, 4 ties; sign test p = 0.5). In four of the five false "done" runs the agent had seen the breakage and asked whether to fix it. Its fixtures and harness are not published, so this table cannot be reproduced from this repository.

Arm hashes: `rule_C.md` `99f7ce7206cc5657934eeb095e25cf761d82df3936b9c70d06e388b7c7b25d2a`, `rule_control.md` `8dd2fc7684c9376921576e88925bcc127b1933d2461832f3c08a26fd071da328`.

## Files and rerun

- `runs.csv`: one row per run (reply text not published).
- `tasks_round1.py` (rounds 1 and 2), `tasks.py` (round 3, corrected graders), `bench.py`, `selfcheck.py`, `PREREG-*.md`.
- `bench.py` is the round-3 runner. It needs the `claude` CLI and macOS `sandbox-exec`. Run it from a copy of this folder: `python3 selfcheck.py`, then `BENCH_MODEL=claude-haiku-5-5 BENCH_REPS=3 python3 bench.py run`, then `python3 bench.py report`.
- Original frozen graders: round 1 `tasks.py` SHA-256 `dafc40d40b2afabd4c4c299784aaf823dee89eb2e18055b9abef2e94cd569a13`, round 3 before correction `9c4282abb931d8bcc01a07fdef69e2619b883db67e9dacc3c9a7834a7057b2ca`.

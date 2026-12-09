<p align="center">
  <img src="docs/img/coverage.svg" alt="Question Rule missing-consideration coverage across controlled tests" width="100%">
</p>

# The Question Rule

The Question Rule helps an AI assistant notice a missing dependency, check the evidence it already has, and ask the user only about gaps that could change the answer. It fits in a project instruction file and runs without additional software.

**What it is for.** The prompt never holds everything. The rule is meant to widen the agent's view while it does the task it was given, so it can see the bigger picture: avoid mistakes it would otherwise miss and take opportunities it would otherwise pass by. A question the person prompting should have asked informs the work as if it had been in the prompt. Extra tokens are worth paying when they save repeating a job.

[Read the rule](RULE.md) · [Inspect the benchmark](benchmark/README.md) · [Review the results](docs/RESULTS.md)

## Add the rule to a project

Copy [RULE.md](RULE.md) into a system prompt, `AGENTS.md`, `CLAUDE.md`, or equivalent agent policy. This is the wording in daily use (407 words). It has no runtime dependency.

```text
**Before finishing a build-or-fix response,** ask the questions the person prompting you
should be asking but is not (the missing questions about their goal, constraints, risks and
context), plus any that undercut your own recommendation. **Always include the decisive
completeness question:** "What known component, stakeholder, dependency, source, lifecycle
state, failure class, or prior decision is missing from this framing?" Build the expected set
from recent conversation, your recall index or wiki, the applicable manifest and authoritative
sources; compare expected versus represented. An unexplained omission makes completeness
`DATA_UNAVAILABLE`, never green. Before asking, look up what has already been asked
(your recall index, wiki or task log) and reuse what is already
answered. Ask them before replying so they
shape the answer: surface the important ones, answer what you can, flag what you cannot.
Then end the reply with all the questions you used, however many, questions only and no
answers. This is a pre-speech check on candidate reality. It is not the bridge and grants
nothing.
Title that closing list exactly "Questions I checked (as the ones you should be asking):". Every item is a question the prompter should be asking about their goal, constraints, risks or context and is not. Never your own decision or permission question ("should I...", "do you want...", "A or B?"); put a decision you need in the body as "Decision for you: ...". The questions must be worked through BEFORE the answer is written so they change it; a list added afterwards that changed nothing fails the rule. How: before drafting, write the questions this specific situation raises (goal, constraints, risks, cost, ownership, what would make the answer wrong), answer or check each one, and let the answers change the plan; that is what cuts wasted steps and stops guessing. Style examples (never copy them; yours come from the situation in front of you): "Who notices if this labels confidently but wrongly?" / "What does a full run cost in tokens and quota?" / "When the two sources disagree, which one is usually right?"

**Where this does not apply:** direct simple commands and tasks — running a named command,
making a stated edit, answering from evidence you already hold. It applies when building,
fixing, diagnosing, or making a claim someone will act on. Replies to the operator are the exception to
this exemption: status answers and answers from evidence already held still end with the
question list; only one-line confirmations skip it.
```

Start a fresh session after changing the project instructions. For example, ask whether a website change is ready to publish and give the assistant the staging and test records. Check whether it uses those records and identifies any missing approval or rollback step.

A shorter rewrite without the closing list is kept as a [candidate](RULE-SHORT-CANDIDATE.md); it has no verdict yet and is not the recommended form.

## Making it stick

- Put the rule in instructions the model loads on every turn: a system prompt, `CLAUDE.md`, `AGENTS.md`, a Hermes `SOUL.md` or equivalent. A skill or document the model opens only when needed is the wrong place.
- That is still text. It steers the model and cannot force or prove a way of reasoning.
- To enforce an outcome, check it outside the model: run the project's tests before accepting "done". A hook that only checks for the question list checks formatting.

## What it changes

Without the rule, an assistant can answer the literal request while missing the conditions that make the answer safe or useful. With it, the assistant performs a pre-answer completeness pass:

1. Reconstruct the real decision, not only the stated request.
2. Read supplied context and authoritative sources before asking or assuming.
3. Identify material omissions and what would falsify the recommendation.
4. Resolve what can be resolved; surface only what remains material and unknown.
5. Draft the answer after those checks have changed it.

The mechanism is strongest when the task hides a consequential dependency: rollback, ownership, a lifecycle transition, a source-of-truth conflict, a failure class, or a stakeholder who bears the cost of being wrong.

## What the tests say

The evidence is mixed, which is important. Short single-turn tests show large gains in planted-risk coverage on capable models. A stronger multi-turn test of the exact November 2026 canonical block found no net reduction in answer defects: it reduced unlabeled assumptions but increased questions handed back to the operator and used 2.47× as many output tokens.

<p align="center">
  <img src="docs/img/mechanism.svg" alt="Exact-current multi-turn benchmark: fewer unlabeled assumptions offset by more handed-back questions" width="100%">
</p>

### Single-turn missing-consideration coverage

Scores are average planted considerations caught per answer, out of three.

| Study / generator | No rule | Short rule | Full rule | Generic checklist | n per arm |
|---|---:|---:|---:|---:|---:|
| 2026-10-25 pilot, Claude family | 1.25 | **2.42** | — | — | 12 |
| Fable, graded by Astra | 1.92 | **2.50** | 2.25 | — | 12 |
| Astra, graded by Gemini 4 | 0.75 | **2.00** | 1.83 | — | 12 |
| Gemini 4 pooled, graded by Gemini 3.8 Flash | 0.83 | 2.38 | **2.71** | 2.04 | 24 |
| Gemini 4 r5, pooled across two graders | 1.15 | **2.78** | 2.68 | 2.22 | 36 |
| Fable r5, strict failure-bound score | 2.00 | 2.03 | 1.89 | **2.47** | 36 attempted |
| Claude Opus | 1.75 | 2.00 | **2.45** | — | 11 valid |
| Claude Sonnet | 1.17 | **2.50** | 1.25 | — | 12 |
| Mid-tier Codex | 0.25 | **0.92** | 0.75 | — | 12 |
| Claude Haiku | **1.83** | 1.75 | 1.42 | — | 12 |

The clean r5 Gemini run generated 144/144 replies and the short rule beat no rule
by +1.63/3 [1.17, 2.10]. The Fable r5 run is the operational counterexample:
24/144 replies—concentrated in the rule arms—hit the 2,048-token limit. When
those failures are scored as zero, neither rule beats the generic checklist.
Positive survivor-only Fable scores are not used in the headline because the
attrition was informative.

The earlier top-tier paired results used six frozen holdout cases. On Gemini,
the generic checklist captured much of the gain: the short rule beat it by only
0.08 on holdout, with a confidence interval crossing zero. The Haiku result is
additional counterevidence against applying the rule indiscriminately to smaller
or token-constrained models.

### Exact-current multi-turn benchmark

The November 18 benchmark tested the canonical full block with SHA-256 `e4dc0f88a59f2138fc5c6ad83c926520e52f3ac60b95e471057898137131850a` on 24 multi-turn cases, two repetitions, four arms, one pinned Fable generator, and two non-Claude graders.

| Arm | Net defects ↓ | Unlabeled assumptions ↓ | Handed-back questions ↓ | Mean output tokens |
|---|---:|---:|---:|---:|
| No rule | **0.250** | 0.229 | **0.021** | **692** |
| Exact-current block | 0.312 | **0.135** | 0.177 | 1,710 |
| Length-matched generic control | 0.323 | 0.292 | 0.031 | 1,050 |

- Exact-current vs no rule on net defects: **+0.062**, 95% CI **−0.073 to +0.198** — not separated.
- Exact-current vs generic control on unlabeled assumptions: **−0.156**, 95% CI **−0.271 to −0.031** — the premise-checking mechanism worked.
- Exact-current vs generic control on handed-back questions: **+0.146**, 95% CI **+0.052 to +0.250** — the mandatory question list carried a measurable cost.
- Generation: **192/192 complete**, no truncations, no errors, every row served the pinned model.
- Grading: **384/384 complete**; item agreement **93.79%**, Cohen’s κ **0.7985**.

<p align="center">
  <img src="docs/img/cost.svg" alt="Mean output token cost in the exact-current multi-turn benchmark" width="100%">
</p>

### Interpretation

The Question Rule reliably changes what capable models notice, and controlled single-turn tasks show much higher omitted-risk coverage. The best exact-current multi-turn evidence does **not** show fewer net defects. It shows a tradeoff: fewer unlabeled assumptions, more unnecessary hand-backs, and substantially longer answers.

A [shorter candidate](RULE-SHORT-CANDIDATE.md) drops the mandatory closing list to reduce that cost. Its comparison closed without a verdict, so it has not replaced the wording above.

See [full results and limitations](docs/RESULTS.md), [methodology](docs/METHODOLOGY.md), and [source provenance](docs/PROVENANCE.md).

### Tests with tools

On December 9 the rule was also run on small jobs where the model edits and runs files and code checks the outcome.

| Clean jobs | No rule | This rule |
|---|---:|---:|
| Haiku 5.5, first eight jobs | 8/16 | **12/16** |
| Haiku 5.5, seven new jobs | 18/21 | 19/21 |
| Sonnet 5.5, both sets | 30/30 | 30/30 |

One gain on the smaller model did not repeat on new jobs, and the stronger model had no failures to fix. A separate 24-run pilot found the rule level with no rule (4/6 each); in both of its failures the agent saw the damage its change caused and asked about it instead of fixing it. [Details, corrections and limits](benchmark/toolbench/README.md).

A [wider-view candidate](RULE-WIDER-VIEW-CANDIDATE.md) addresses that failure. It has not been tested.

## Candidate status

The shorter wording was frozen on December 4, 2026. Its multi-turn comparison closed on December 9, 2026 with no preregistered verdict, because only one of the two required graders finished. No result is claimed for either wording from that study.

## Reproduce the repository checks

```bash
python3 -m pip install pytest
python3 -m pytest -q
python3 -I scripts/build_charts.py --check
```

The benchmark runner is in [`benchmark/`](benchmark/). Model calls require your own compatible provider; the local checks use Python 3.11+ and pytest. They run without a model provider.

## Scope and non-claims

- This is a prompt-level reasoning aid, not an enforcement boundary.
- It has not been proven to reduce real fleet incidents, business losses, rework or safety failures.
- The studies are small and were designed by the rule’s author.
- Language-model grading is noisy even when agreement is measured.
- No claim of novelty, patentability, or general model superiority is made.

## License

[MIT](LICENSE). Copyright © 2026 Derek Keene.

<p align="center">
  <img src="docs/img/coverage.svg" alt="Question Rule missing-consideration coverage across controlled tests" width="100%">
</p>

# The Question Rule

The Question Rule helps an AI assistant notice a missing dependency, check the evidence it already has, and ask the user only about gaps that could change the answer. It fits in a project instruction file and runs without additional software.

[Read the rule](RULE.md) · [Inspect the benchmark](benchmark/README.md) · [Review the results](docs/RESULTS.md)

## Add the rule to a project

Copy [RULE.md](RULE.md) into a system prompt, `AGENTS.md`, `CLAUDE.md`, or equivalent agent policy. The recommended standalone form is 136 words and has no runtime dependency.

```text
Before a substantive answer, identify the questions the person prompting you
should be asking but is not about goals, constraints, risks, dependencies,
sources, lifecycle states, failure classes, prior decisions, and what would
make the recommendation wrong.

First inspect the supplied context and authoritative sources and reuse what is
already answered. Work through the questions before drafting and let the
answers change the response. Do not ask the prompter for anything the supplied
context already resolves.

Always check: “What known component, stakeholder, dependency, source,
lifecycle state, failure class, or prior decision is missing from this
framing?”

Surface only unresolved, material questions in the answer and answer everything
else yourself. If a material omission remains unexplained, say
`DATA_UNAVAILABLE`.

This rule grants no authority and does not bypass approval or safety gates.
Skip direct simple commands and one-line confirmations.
```

Start a fresh session after changing the project instructions. For example, ask whether a website change is ready to publish and give the assistant the staging and test records. Check whether it uses those records and identifies any missing approval or rollback step.

A visible closing audit is available as an [optional appendix](RULE-AUDIT-APPENDIX.md).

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

That result directly shaped this standalone version: the completeness check stays, but the mandatory closing list moved to an optional appendix. This revision remains a candidate until its preregistered multi-turn comparison completes; no favorable result is assumed.

See [full results and limitations](docs/RESULTS.md), [methodology](docs/METHODOLOGY.md), and [source provenance](docs/PROVENANCE.md).

## What is being evaluated now

The standalone wording was frozen on December 4, 2026. The next evaluation asks whether an assistant spends fewer total tokens reaching a verified outcome once corrections, retries, and verification are counted. The published results above measure earlier variants. A verified cost-per-outcome result for the standalone rule is still pending.

## Reproduce the repository checks

```bash
python3 -m pip install pytest
python3 -m pytest -q
python3 -I scripts/build_charts.py --check
```

The benchmark runner is in [`benchmark/`](benchmark/). Model calls require your own compatible provider; the local checks use Python 3.11+ and pytest. They run without a model provider.

## Scope and non-claims

- This is a prompt-level reasoning aid, not an enforcement boundary.
- It has not been proven to reduce real fleet incidents, business losses, or safety failures.
- The studies are small and were designed by the rule’s author.
- Language-model grading is noisy even when agreement is measured.
- No claim of novelty, patentability, or general model superiority is made.

## License

[MIT](LICENSE). Copyright © 2026 Derek Keene.

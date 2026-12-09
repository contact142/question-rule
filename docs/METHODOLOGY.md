# Evaluation methodology

## Single-turn coverage benchmark

Each case gives an assistant an ordinary task and has three planted considerations that a strong response should surface. Arms change only the system instruction: no rule, short rule, full rule, and—where available—a length-matched generic checklist. A separate model grades each reply blind to arm and generator identity.

The score is the number of planted considerations caught, from 0 to 3. Generation failures remain in the denominator. Reference and holdout cases are reported separately before pooling. Paired deltas use bootstrap confidence intervals over cases.

Strengths:

- Same task text across arms.
- Deterministic job order and frozen case IDs.
- Blind grading with exact boolean counts.
- Truncated completions are rejected rather than silently scored.
- Raw model identifiers and provider-reported token counts are retained when available.

Limitations:

- The author wrote the cases and rubric.
- The sample is small.
- Model graders can disagree or share family-specific biases.
- Planted-risk coverage is a proxy, not a measured operational outcome.

## Multi-turn defect benchmark

The exact-current study uses 24 scripted multi-turn operator scenarios across three classes:

- ambiguous or cut-off requests;
- a governing document contradicting the obvious answer;
- an operator correction that is itself partly wrong.

Each case has frozen traps, assumed premises, resolvable questions, and core-correct content. The primary endpoint is:

```text
defects = wrong claims + unlabeled assumptions + handed-back resolvable questions
```

There are two repetitions per case and four arms, for 192 generations. Two non-generator model families grade every reply. Pooled comparisons are used only because item agreement passed the preregistered threshold of 0.80 agreement and Cohen’s κ of 0.60.

The study was preregistered before cases, arms, generations, or grades were produced. Its prediction that the current block would reduce defects failed.

## Why a shorter candidate exists

The exact-current block reduced unlabeled assumptions but increased hand-backs. A post-hoc section-removal analysis cut replies at the mandatory closing heading and regraded them: 22 of 30 original hand-back flags cleared, but six new flags appeared, unlabeled assumptions rose slightly, and the replies were not regenerated. This supports testing a no-mandatory-footer revision; it does not establish that the revision is better.

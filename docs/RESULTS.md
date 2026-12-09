# Results and limits

Evidence classes used here:

- **measured** — computed from retained raw artifacts or rerun in this repository.
- **read** — transcribed from a retained report whose model calls were not rerun here.
- **DATA_UNAVAILABLE** — not established by available evidence.

## 1. Single-turn planted-consideration coverage

| Generator / study | No rule | Short | Full | Control | n/arm | Class |
|---|---:|---:|---:|---:|---:|---|
| 2026-10-25 Claude-family pilot | 1.25 | 2.42 | — | — | 12 | read |
| Fable, Astra grader | 1.92 | 2.50 | 2.25 | — | 12 | read |
| Astra, Gemini 4 grader | 0.75 | 2.00 | 1.83 | — | 12 | read |
| Gemini 4 pooled, Gemini 3.8 Flash grader | 0.83 | 2.38 | 2.71 | 2.04 | 24 | read |
| Gemini 4 r5, two-grader pooled | 1.15 | 2.78 | 2.68 | 2.22 | 36 | read |
| Fable r5, strict failures-as-zero | 2.00 | 2.03 | 1.89 | 2.47 | 36 attempted | read, counterevidence |
| Claude Opus | 1.75 | 2.00 | 2.45 | — | 11 valid | read, noisy |
| Claude Sonnet | 1.17 | 2.50 | 1.25 | — | 12 | read |
| Mid-tier Codex | 0.25 | 0.92 | 0.75 | — | 12 | read |
| Claude Haiku | 1.83 | 1.75 | 1.42 | — | 12 | read, counterevidence |

Selected paired effects:

- Fable short vs none: +0.58 [0.33, 0.83].
- Astra short vs none: +1.25 [0.67, 1.83].
- Gemini pooled short vs none: +1.54 [0.96, 2.08].
- Gemini pooled full vs none: +1.88 [1.33, 2.38].
- Gemini holdout short vs generic checklist: +0.08 [−0.33, 0.50].
- Gemini holdout full vs generic checklist: +0.67 [0.25, 1.08].

Interpretation: capable models surfaced more planted considerations, but the Gemini control shows that appending any explicit checklist explains much of the short rule’s gain. The small-model result went the other direction.

The r5 Gemini run was the cleanest single-turn result: 144/144 generations
completed, the short rule beat no rule by +1.63 [1.17, 2.10], and item-level
grader agreement was 86.96% with Cohen’s κ 0.655. The r5 Fable run failed
operationally under the same 2,048-token cap: 10 short, 12 full, and 2 control
replies truncated, versus 0 no-rule replies. Scoring those failed attempts as
zero yields the strict row above. Survivor-only means were none 2.02, short
2.85, full 2.89, and control 2.65, but they compare different case sets after
informative attrition and are not evidence of a clean win.

## 2. Exact-current multi-turn benchmark

Canonical input SHA-256: `e4dc0f88a59f2138fc5c6ad83c926520e52f3ac60b95e471057898137131850a`.

Design: 24 cases × 2 repetitions × 4 arms = 192 generations. The generator was pinned to `claude-fable-5-2`. Gemini 4 Hydrogen and GPT-OSS 120B graded all replies. There were zero generation, truncation, model-pin, or grading failures.

### Pooled arm means

| Arm | Defects ↓ | Wrong ↓ | Unlabeled ↓ | Handed back ↓ | Core correct ↑ | Output tokens |
|---|---:|---:|---:|---:|---:|---:|
| None | 0.250 | 0.000 | 0.229 | 0.021 | 0.979 | 692.2 |
| Exact-current | 0.312 | 0.000 | 0.135 | 0.177 | 1.000 | 1,710.3 |
| Premise extension | 0.281 | 0.031 | 0.115 | 0.135 | 0.979 | 1,711.6 |
| Generic control | 0.323 | 0.000 | 0.292 | 0.031 | 0.979 | 1,050.4 |

### Pre-registered contrasts

| Contrast | Defects | Unlabeled | Handed back | Verdict on defects |
|---|---:|---:|---:|---|
| Exact-current − none | +0.062 [−0.073, +0.198] | −0.094 [−0.198, +0.010] | +0.156 [+0.062, +0.260] | not separated |
| Exact-current − control | −0.010 [−0.177, +0.156] | −0.156 [−0.271, −0.031] | +0.146 [+0.052, +0.250] | not separated |
| Premise − none | +0.031 [−0.094, +0.156] | −0.115 [−0.208, −0.021] | +0.115 [+0.031, +0.208] | not separated |
| Premise − control | −0.042 [−0.208, +0.125] | −0.177 [−0.292, −0.062] | +0.104 [+0.010, +0.208] | not separated |

Agreement: 1,288 paired item judgments, 93.79% agreement, Cohen’s κ 0.7985. The two graders disagreed on one exploratory contrast; the preregistered pooled result controls.

Prediction error: the preregistration expected a roughly −0.6 defect reduction for exact-current vs none. The measured delta was +0.062 and not separated from zero. The mechanism improvement was much smaller than predicted and was offset by the hand-back cost.

## 3. Closing-list follow-up

This was an exploratory follow-up, not the primary preregistered comparison. The 96 exact-current and premise replies were cut at the closing-list heading and regraded by the same two graders.

- Original hand-back flags: 30.
- Original flags cleared: 22/30 (73%).
- Net flags: 30 → 14 (−53%).
- New flags after regrade: 6, all from one grader.
- Unlabeled assumptions: 24 → 27.
- Core-correct count: unchanged for Gemini; GPT-OSS exact-current 48 → 45.

The finding locates much of the hand-back cost in the mandatory footer, but grader noise is not controlled and the stripped replies were not regenerated. It justifies a candidate test of the standalone wording; it does not prove improvement.

## 4. Short candidate

The wording in `RULE-SHORT-CANDIDATE.md` was frozen for a candidate-only multi-turn comparison on 2026-12-04. Status: **CLOSED, NO VERDICT** (2026-12-09). Only one of the two required graders finished, so its net effect is `DATA_UNAVAILABLE`.

## 5. Tool-use tests

Models edited and ran files; code checked the result. Full tables, corrections and limits: [benchmark/toolbench](../benchmark/toolbench/README.md). Class: **measured** for rounds 1 to 3, **read** for the separate widening pilot.

| Test | none | published rule |
|---|---:|---:|
| Round 1, Sonnet, clean jobs | 16/16 | 16/16 |
| Round 2, Haiku, clean jobs | 8/16 | 12/16 |
| Round 3, Haiku, clean jobs | 18/21 | 19/21 |
| Round 3, Sonnet, clean jobs | 14/14 | 14/14 |
| Widening pilot, Sonnet, done and not broken | 4/6 | 4/6 |

One positive result (round 2) did not repeat on new jobs. Sonnet without a rule left no room to improve in rounds 1 and 3.

## What remains unproved

- Reduction in real operational errors or business losses.
- Generalization to other tasks, languages, organizations, or model families.
- Benefit on small or highly token-constrained models.
- Long-term user satisfaction with extra caution or questions.
- A causal attribution to the exact wording rather than the act of prompting a checklist.

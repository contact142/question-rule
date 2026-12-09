# Benchmark runner

This directory contains the single-turn paired benchmark used for the published coverage results.

## Generate replies

```bash
python3 question_rule_benchmark.py generate \
  --cases cases.json \
  --provider openai-compatible \
  --endpoint "$MODEL_ENDPOINT" \
  --auth-env-var MODEL_TOKEN \
  --model your-generator-model \
  --short-rule ../RULE-SHORT-CANDIDATE.md \
  --full-rule ../RULE.md \
  --arms none,short,control \
  --output output/generation.json
```

## Grade blindly

```bash
python3 question_rule_benchmark.py grade \
  --cases cases.json \
  --provider openai-compatible \
  --endpoint "$GRADER_ENDPOINT" \
  --auth-env-var GRADER_TOKEN \
  --model your-grader-model \
  --input output/generation.json \
  --output output/graded.json

python3 report_results.py output/report.md output/graded.json
```

The runner does not record endpoint URLs or credential-variable names. It records exact rule, fixture, and system-prompt hashes; retains failures in the denominator; rejects length-truncated completions; and keeps generation and grading separate.

Generation reports marked `COMPLETE_WITH_ERRORS` remain gradeable. Only completed
replies are sent to the grader, while failed rows stay in the graded artifact and
count against per-attempt coverage. Grader-agreement reports exclude those failed
generations from item agreement and report how many were excluded.

Use a generator and grader from different model families when possible. Pre-register arms, sample size, model pins, output limits, metrics, and stopping rules before calls begin.

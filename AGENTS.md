# Repository guidance

Read `README.md`, `RULE.md`, `docs/RESULTS.md`, and `docs/PROVENANCE.md` before changing rule wording, reported metrics, evaluation code, or charts.

## Evidence discipline

- Do not improve a headline by excluding failed or truncated generations.
- Do not claim that a wording was tested unless the evidence records its exact SHA-256.
- Keep positive results, counterevidence, token cost, grader limitations, and lifecycle status together.
- Treat language-model grades as measurements from that grader, not objective truth.
- New rule wording remains a candidate until a preregistered comparison is complete.

## Verification

Run:

```bash
python3 -m pytest -q
python3 -I scripts/build_charts.py --check
```

If data in `data/results.csv` changes, regenerate charts with `python3 -I scripts/build_charts.py`, inspect every SVG, and update `README.md` and `docs/RESULTS.md` in the same change.

Never commit credentials, provider endpoints, private account identifiers, customer data, or local absolute paths. Raw evidence must be synthetic or independently scrubbed before publication.

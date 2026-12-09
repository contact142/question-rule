# Provenance

The Question Rule originated as one section of Derek Keene’s DRGB reasoning profile. This repository separates that behavior from the larger DRGB stack so it can be read, tested, and reused independently.

## Source identities

| Artifact | SHA-256 | Meaning |
|---|---|---|
| Rule in `RULE.md`, extracted 2026-12-09 | `bb5263dc14173337b5608113bf8969159f145814a8c57c003516e863c17b24bd` | Wording in daily use, generalized; not benchmarked as an extract |
| Short candidate in `RULE-SHORT-CANDIDATE.md`, frozen 2026-12-04 | `310cfb66883e10532ccfde3d9fe114f90908450f240ba17a69fb06f45b423cf7` | Evidence-informed candidate published by this repository; not yet directly benchmarked |
| Canonical full reasoning profile, 2026-11-18 benchmark | `e4dc0f88a59f2138fc5c6ad83c926520e52f3ac60b95e471057898137131850a` | Exact-current full block used in the multi-turn study |
| Recipient-safe full profile used in 2026-11-16/17 paired tests | `65864787fdf6cca0d7bc732e3efd94523396d35eaebd3f2e52a986cdafa3852b` | Older, generalized full wording |
| Recipient-safe short rule used in 2026-11-16/17 paired tests | `6cdfa5339e6b903406984b30020329332f154a4ac44ba342df69b2da71049655` | Older compact wording |
| Twelve-case single-turn fixture | `f62397eb0348589b7e8425f67f1f3d5e0665c344ac6277e9bf11f48bf1d14a3d` | Six reference plus six frozen holdout cases |

The [short candidate](../RULE-SHORT-CANDIDATE.md) is a later rewrite. Its wording was frozen for a candidate-only evaluation on 2026-12-04, which closed without a verdict. It must not inherit the favorable scores of either older wording, and neither may the extract in `RULE.md`.

## Publication boundary

This repository contains the Question Rule, synthetic evaluation fixtures, public-safe aggregate evidence, and reproducibility code. It does not redistribute private ecosystem configuration, runtime journals, credentials, client data, the full DRGB stack, or authority policies.

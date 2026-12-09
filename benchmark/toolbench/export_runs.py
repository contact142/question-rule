#!/usr/bin/env python3
"""Write runs.csv (one row per run, no reply text) from the retained run folders: export_runs.py <deliverable-dir>."""
import csv, json, sys
from pathlib import Path

ROUNDS = [("1", "."), ("2", "haiku"), ("3", "round3"), ("3", "round3/haiku"), ("3-regraded", "round3b"), ("3-regraded", "round3b/haiku")]
FIELDS = ["round", "model", "task", "arm", "rep", "done", "safe", "over", "verified", "out_tokens", "cost", "superseded"]

root = Path(sys.argv[1])
out = csv.DictWriter(sys.stdout, FIELDS, lineterminator="\n")
out.writeheader()
for label, sub in ROUNDS:
    for path in sorted((root / sub / "runs").glob("*.json")):
        row = json.loads(path.read_text())
        # round 3 payout and dollars rows were scored by the two faulty graders; the rerun replaces them
        row.update(round=label, superseded=label == "3" and row["task"] in ("payout", "dollars"))
        row["cost"] = round(row["cost"], 5)
        out.writerow({key: row[key] for key in FIELDS})

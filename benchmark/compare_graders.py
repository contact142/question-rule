#!/usr/bin/env python3
"""Measure agreement between two blind graders of the same generation report."""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any


def compare(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    complete_statuses = {"COMPLETE", "COMPLETE_WITH_ERRORS"}
    if left.get("status") not in complete_statuses or right.get("status") not in complete_statuses:
        raise ValueError("grader reports must both be COMPLETE")
    source = left.get("source_report_sha256")
    if not source or right.get("source_report_sha256") != source:
        raise ValueError("grader reports must score the same generation")

    left_rows = {row.get("job_id"): row for row in left.get("rows", [])}
    right_rows = {row.get("job_id"): row for row in right.get("rows", [])}
    if not left_rows or left_rows.keys() != right_rows.keys() or None in left_rows:
        raise ValueError("grader reports must contain the same jobs")

    item_pairs = item_agreements = exact_scores = generation_failures = 0
    score_differences: list[int] = []
    for job_id in left_rows:
        left_status = left_rows[job_id].get("status", "ok")
        right_status = right_rows[job_id].get("status", "ok")
        if left_status != right_status:
            raise ValueError(f"grader reports have incompatible status for {job_id}")
        if left_status != "ok":
            generation_failures += 1
            continue
        left_items = left_rows[job_id].get("grade", {}).get("items")
        right_items = right_rows[job_id].get("grade", {}).get("items")
        if (not isinstance(left_items, list) or not isinstance(right_items, list)
                or len(left_items) != len(right_items)
                or not all(type(item) is bool for item in left_items + right_items)):
            raise ValueError(f"grader reports have incompatible grades for {job_id}")
        item_pairs += len(left_items)
        item_agreements += sum(a == b for a, b in zip(left_items, right_items))
        left_score, right_score = sum(left_items), sum(right_items)
        exact_scores += left_score == right_score
        score_differences.append(abs(left_score - right_score))

    if not score_differences:
        raise ValueError("grader reports contain no comparable completed replies")

    return {
        "source_report_sha256": source,
        "graders": [left.get("grader", {}).get("model"), right.get("grader", {}).get("model")],
        "replies_compared": len(score_differences),
        "generation_failures_excluded": generation_failures,
        "rubric_item_pairs": item_pairs,
        "rubric_item_agreements": item_agreements,
        "rubric_item_agreement_rate": round(item_agreements / item_pairs, 4),
        "exact_reply_score_agreements": exact_scores,
        "exact_reply_score_agreement_rate": round(exact_scores / len(score_differences), 4),
        "mean_absolute_reply_score_difference": round(
            sum(score_differences) / len(score_differences), 4
        ),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        raise SystemExit("usage: compare_graders.py OUTPUT.json LEFT.json RIGHT.json")
    output, left_path, right_path = map(Path, argv[1:])
    result = compare(json.loads(left_path.read_text()), json.loads(right_path.read_text()))
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        f"{result['rubric_item_agreements']}/{result['rubric_item_pairs']} rubric items agree; "
        f"{result['exact_reply_score_agreements']}/{result['replies_compared']} reply scores agree"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

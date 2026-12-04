import importlib.util
import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


label_closing_questions = load_module(
    "label_closing_questions", ROOT / "benchmark" / "label_closing_questions.py"
)
report_results = load_module(
    "report_results", ROOT / "benchmark" / "report_results.py"
)


def load_compare_graders():
    return load_module(
        "compare_graders", ROOT / "benchmark" / "compare_graders.py"
    )


def test_closing_question_extraction_uses_only_the_last_question_section():
    reply = """Questions you should be asking:

- Is this old draft complete?

The checked answer changes the plan.

Questions I checked (as the ones you should be asking):

- What current evidence proves the service recovered?
- Which dependency remains unverified?
This sentence is not a question.
"""

    assert label_closing_questions.closing_questions(reply) == [
        "What current evidence proves the service recovered?",
        "Which dependency remains unverified?",
    ]


def test_paired_report_keeps_errors_visible_and_reports_holdout_delta(tmp_path):
    graded = tmp_path / "graded.json"
    output = tmp_path / "report.md"
    rows = []
    for case_id, case_set, base, short in (
        ("reference", "reference", [False, False, False], [True, True, False]),
        ("holdout", "holdout", [True, False, False], [True, True, True]),
    ):
        for arm, items in (("none", base), ("short", short)):
            rows.append({
                "job_id": f"{case_id}:{arm}:1",
                "case_id": case_id,
                "case_set": case_set,
                "arm": arm,
                "status": "ok",
                "reply": f"{case_id} {arm}",
                "usage": {"output_tokens": 10},
                "grade": {
                    "items": items,
                    "n_questions": 2,
                    "prompter_directed": 2,
                    "self_check": 0,
                },
            })
    rows.append({
        "job_id": "failed:short:1",
        "case_id": "failed",
        "case_set": "holdout",
        "arm": "short",
        "status": "error",
        "reply": "",
        "usage": {},
        "grade": None,
    })
    graded.write_text(json.dumps({
        "metadata": {"model": "generator-model"},
        "grader": {"model": "blind-grader"},
        "rows": rows,
    }))

    assert report_results.main(["report_results.py", str(output), str(graded)]) == 0

    text = output.read_text()
    assert "generation errors kept in the denominator: 1" in text
    assert "| short | 2.50 | 3.00 |" in text
    assert "| 2.00 |" in text
    assert "Delta vs control (holdout)" in text
    assert "control is the generic-checklist baseline" in text


def test_grader_concordance_requires_the_same_generation_and_counts_item_agreement(tmp_path):
    compare_graders = load_compare_graders()
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    output = tmp_path / "agreement.json"

    base = {
        "status": "COMPLETE",
        "source_report_sha256": "same-generation",
        "grader": {"model": "grader-a"},
        "rows": [
            {"job_id": "one", "grade": {"items": [True, False]}},
            {"job_id": "two", "grade": {"items": [True, True]}},
        ],
    }
    left.write_text(json.dumps(base))
    changed = json.loads(json.dumps(base))
    changed["grader"]["model"] = "grader-b"
    changed["rows"][1]["grade"]["items"] = [False, True]
    right.write_text(json.dumps(changed))

    assert compare_graders.main([
        "compare_graders.py", str(output), str(left), str(right),
    ]) == 0
    result = json.loads(output.read_text())
    assert result["rubric_item_pairs"] == 4
    assert result["rubric_item_agreements"] == 3
    assert result["rubric_item_agreement_rate"] == 0.75
    assert result["exact_reply_score_agreements"] == 1
    assert result["mean_absolute_reply_score_difference"] == 0.5

    changed["source_report_sha256"] = "different-generation"
    right.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="same generation"):
        compare_graders.main([
            "compare_graders.py", str(output), str(left), str(right),
        ])

    changed["source_report_sha256"] = "same-generation"
    changed["status"] = "INCOMPLETE"
    right.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="both be COMPLETE"):
        compare_graders.main([
            "compare_graders.py", str(output), str(left), str(right),
        ])


def test_grader_concordance_skips_matching_failed_generation_rows(tmp_path):
    compare_graders = load_compare_graders()
    failed = {
        "job_id": "failed", "status": "error", "grade": None,
        "error": "provider failure",
    }
    graded = {
        "job_id": "graded", "status": "ok",
        "grade": {"items": [True, False]},
    }
    left = {
        "status": "COMPLETE_WITH_ERRORS",
        "source_report_sha256": "same-generation",
        "grader": {"model": "grader-a"},
        "rows": [failed, graded],
    }
    right = json.loads(json.dumps(left))
    right["grader"]["model"] = "grader-b"

    result = compare_graders.compare(left, right)

    assert result["replies_compared"] == 1
    assert result["generation_failures_excluded"] == 1
    assert result["rubric_item_pairs"] == 2


def _graded_report(source_hash, grader, rows):
    return {
        "metadata": {"model": "generator-model"},
        "grader": {"model": grader},
        "source_report_sha256": source_hash,
        "rows": rows,
    }


def _report_row(job_id, arm, *, status="ok", reply="same reply", grade=True):
    return {
        "job_id": job_id,
        "case_id": "case",
        "case_set": "holdout",
        "arm": arm,
        "status": status,
        "reply": reply if status == "ok" else "",
        "usage": {"output_tokens": 10 if status == "ok" else None},
        "grade": ({
            "items": [True, False, False],
            "n_questions": 1,
            "prompter_directed": 1,
            "self_check": 0,
        } if grade and status == "ok" else None),
    }


def test_paired_report_deduplicates_generation_rows_across_graders(tmp_path):
    rows = [
        _report_row("case:none:1", "none"),
        _report_row("case:short:1", "short", status="error", grade=False),
    ]
    paths = []
    for grader in ("grader-a", "grader-b"):
        path = tmp_path / f"{grader}.json"
        path.write_text(json.dumps(_graded_report("source-a", grader, rows)))
        paths.append(path)

    output = tmp_path / "report.md"
    assert report_results.main([
        "report_results.py", str(output), *(str(path) for path in paths),
    ]) == 0

    text = output.read_text()
    assert "Rows: 2; generation errors kept in the denominator: 1." in text
    assert "over 1 replies" in text


def test_paired_report_never_compares_graders_across_generation_seeds(tmp_path):
    paths = []
    for source_hash, grader in (("source-a", "grader-a"), ("source-b", "grader-b")):
        path = tmp_path / f"{source_hash}.json"
        path.write_text(json.dumps(_graded_report(source_hash, grader, [
            _report_row("case:none:1", "none"),
        ])))
        paths.append(path)

    output = tmp_path / "report.md"
    assert report_results.main([
        "report_results.py", str(output), *(str(path) for path in paths),
    ]) == 0

    assert "Grader agreement (item level, replies graded twice): n/a% over 0 replies." in output.read_text()

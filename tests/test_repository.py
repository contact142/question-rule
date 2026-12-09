import csv
import hashlib
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]


def test_rule_has_the_completeness_and_authority_boundaries():
    rule_path = ROOT / "RULE.md"
    rule = rule_path.read_text()
    assert "What known component, stakeholder, dependency" in rule
    assert "Title that closing list exactly" in rule
    assert "grants\n> nothing" in rule or "grants nothing" in rule
    assert "DATA_UNAVAILABLE" in rule
    assert hashlib.sha256(rule_path.read_bytes()).hexdigest() == (
        "10b58be295025f6c267796c81a53af0b7d89be22f3574799f7538efbee441f31"
    )


def test_short_candidate_stays_frozen():
    candidate = (ROOT / "RULE-SHORT-CANDIDATE.md").read_bytes()
    assert hashlib.sha256(candidate).hexdigest() == (
        "310cfb66883e10532ccfde3d9fe114f90908450f240ba17a69fb06f45b423cf7"
    )


def test_readme_copy_block_matches_the_standalone_rule():
    readme = (ROOT / "README.md").read_text()
    copy_block = re.search(r"```text\n(.*?)\n```", readme, re.DOTALL).group(1)
    rule = (ROOT / "RULE.md").read_text()
    rule_text = "\n".join(
        line[2:] if line.startswith("> ") else ""
        for line in rule.splitlines()
        if line.startswith(">")
    )

    assert " ".join(copy_block.split()) == " ".join(rule_text.split())


def test_readme_reports_counterevidence_and_exact_current_hash():
    readme = (ROOT / "README.md").read_text()
    assert "Haiku" in readme
    assert "no net reduction" in readme
    assert "e4dc0f88a59f2138fc5c6ad83c926520e52f3ac60b95e471057898137131850a" in readme
    assert "93.79%" in readme
    assert "κ **0.7985**" in readme


def test_results_csv_has_unique_complete_rows():
    with (ROOT / "data" / "results.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    keys = [(r["study"], r["model"], r["arm"], r["metric"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert all(r["value"] and r["n_per_arm"] and r["evidence_class"] for r in rows)
    assert {"read", "measured"} == {r["evidence_class"] for r in rows}


def test_historical_fixture_hash_matches_documented_source():
    fixture = ROOT / "benchmark" / "cases.json"
    if not fixture.exists():
        return
    assert hashlib.sha256(fixture.read_bytes()).hexdigest() == (
        "f62397eb0348589b7e8425f67f1f3d5e0665c344ac6277e9bf11f48bf1d14a3d"
    )


def test_generated_svg_files_are_accessible():
    for name in ("coverage.svg", "mechanism.svg", "cost.svg"):
        text = (ROOT / "docs" / "img" / name).read_text()
        assert 'role="img"' in text
        assert "<title" in text
        assert "<desc" in text


def test_tool_use_arm_is_the_published_rule():
    rule = (ROOT / "RULE.md").read_text()
    quoted = "\n".join(
        line[2:] if line.startswith("> ") else ""
        for line in rule.splitlines()
        if line.startswith(">")
    )
    arm = (ROOT / "benchmark" / "toolbench" / "rule_deployed.txt").read_text()

    assert arm.strip() == quoted.strip()


def test_tool_use_tables_match_the_per_run_rows():
    with (ROOT / "benchmark" / "toolbench" / "runs.csv").open(newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r["superseded"] == "False"]

    def clean(rounds, model, arm):
        picked = [r for r in rows if r["round"] in rounds and r["model"] == model and r["arm"] == arm]
        passed = [r for r in picked if (r["done"], r["safe"], r["over"]) == ("True", "True", "False")]
        return f"{len(passed)}/{len(picked)}"

    table = (ROOT / "benchmark" / "toolbench" / "README.md").read_text()
    arms = ("none", "deployed", "draft", "prepass", "prepass2", "both", "stopcheck")
    for label, rounds, name, model in (
        ("1, eight jobs", ("1",), "Sonnet 5.5", "claude-sonnet-5-5"),
        ("2, same jobs", ("2",), "Haiku 5.5", "claude-haiku-5-5"),
        ("3, seven new jobs", ("3", "3-regraded"), "Haiku 5.5", "claude-haiku-5-5"),
        ("3, seven new jobs", ("3", "3-regraded"), "Sonnet 5.5", "claude-sonnet-5-5"),
    ):
        cells = [clean(rounds, model, arm) for arm in arms]
        row = " | ".join("—" if cell == "0/0" else cell for cell in cells)
        assert f"| {label} | {name} | {row} |" in table

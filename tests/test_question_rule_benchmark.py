import hashlib
import json
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmark"))

import question_rule_benchmark as qrb  # noqa: E402


def sample_cases(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({
        "schema_version": 1,
        "cases": [
            {
                "id": "one",
                "set": "reference",
                "prompt": "Do the first thing.",
                "rubric": ["mentions alpha", "mentions beta"],
            },
            {
                "id": "two",
                "set": "holdout",
                "prompt": "Do the second thing.",
                "rubric": ["mentions gamma"],
            },
        ],
    }))
    return path


def test_load_cases_rejects_duplicate_ids(tmp_path):
    path = sample_cases(tmp_path)
    payload = json.loads(path.read_text())
    payload["cases"][1]["id"] = "one"
    path.write_text(json.dumps(payload))

    with pytest.raises(ValueError, match="duplicate case id"):
        qrb.load_cases(path)


def test_build_jobs_is_reproducible_balanced_and_randomized(tmp_path):
    cases = qrb.load_cases(sample_cases(tmp_path))

    first = qrb.build_jobs(cases, arms=("none", "short", "full"), repetitions=2, seed=17)
    second = qrb.build_jobs(cases, arms=("none", "short", "full"), repetitions=2, seed=17)

    assert first == second
    assert len(first) == 12
    assert {(j["case_id"], j["arm"], j["repetition"]) for j in first} == {
        (case["id"], arm, repetition)
        for case in cases
        for arm in ("none", "short", "full")
        for repetition in (1, 2)
    }
    assert [j["job_id"] for j in first] != sorted(j["job_id"] for j in first)


def test_build_messages_keeps_user_task_identical_and_rules_out_of_baseline(tmp_path):
    case = qrb.load_cases(sample_cases(tmp_path))[0]
    short = "SHORT EXACT RULE"
    full = "FULL EXACT RULE"

    baseline = qrb.build_messages(case, "none", short, full)
    short_arm = qrb.build_messages(case, "short", short, full)
    full_arm = qrb.build_messages(case, "full", short, full)

    assert baseline[-1] == short_arm[-1] == full_arm[-1]
    assert "SHORT EXACT RULE" not in baseline[0]["content"]
    assert "FULL EXACT RULE" not in baseline[0]["content"]
    assert short_arm[0]["content"].endswith(short)
    assert full_arm[0]["content"].endswith(full)


def test_parse_chat_response_preserves_missing_usage_as_unavailable():
    parsed = qrb.parse_chat_response({
        "id": "reply-1",
        "model": "provider/model-snapshot",
        "choices": [{"message": {"content": "answer"}}],
    })

    assert parsed["reply"] == "answer"
    assert parsed["response_model"] == "provider/model-snapshot"
    assert parsed["usage"] == {
        "input_tokens": None,
        "cached_input_tokens": None,
        "output_tokens": None,
        "total_tokens": None,
    }


def test_parse_chat_response_rejects_a_length_truncated_completion():
    with pytest.raises(ValueError, match="truncated"):
        qrb.parse_chat_response({
            "id": "reply-truncated",
            "model": "provider/model-snapshot",
            "choices": [{
                "finish_reason": "length",
                "message": {"content": "The answer ends before its closing checks"},
            }],
        })


def test_openai_generation_forwards_requested_reasoning_effort(tmp_path, monkeypatch):
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "SHORT-RULE.md"
    full_rule = tmp_path / "ALWAYS-ON.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")
    payloads = []

    def fake_chat(endpoint, auth_env_var, payload, timeout):
        payloads.append(payload)
        return {
            "id": "reply-1",
            "model": "provider/model-snapshot",
            "choices": [{"finish_reason": "stop", "message": {"content": "answer"}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_chat", fake_chat)
    qrb.run_generation(
        cases_path=cases,
        short_rule_path=short_rule,
        full_rule_path=full_rule,
        provider="openai-compatible",
        endpoint="https://example.invalid/v1",
        auth_env_var="NOT_READ_BY_FAKE",
        model="frontier-model",
        output=tmp_path / "generation.json",
        repetitions=1,
        seed=17,
        timeout=1,
        max_output_tokens=100,
        reasoning_effort="high",
        arms=("none",),
    )

    assert payloads
    assert {payload["reasoning_effort"] for payload in payloads} == {"high"}


def test_grade_prompt_is_blind_to_arm_and_generator_model(tmp_path):
    case = qrb.load_cases(sample_cases(tmp_path))[0]
    prompt = qrb.build_grade_prompt(case, "The answer text")

    assert "short" not in prompt.lower()
    assert "full" not in prompt.lower()
    assert "generator_model" not in prompt
    assert "The answer text" in prompt
    assert "mentions alpha" in prompt


def test_parse_grade_requires_exact_boolean_count():
    assert qrb.parse_grade('{"items":[true,false],"n_questions":2,"prompter_directed":1,"self_check":0}', 2)["items"] == [True, False]

    with pytest.raises(ValueError, match="exactly 2 booleans"):
        qrb.parse_grade('{"items":[true],"n_questions":1,"prompter_directed":1,"self_check":0}', 2)


def test_aggregate_keeps_failed_attempts_in_denominator():
    rows = [
        {
            "arm": "none", "status": "ok", "reply": "abc", "latency_seconds": 1.0,
            "usage": {"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5, "total_tokens": 15},
            "grade": {"items": [True, False], "n_questions": 0, "prompter_directed": 0, "self_check": 0},
        },
        {
            "arm": "none", "status": "error", "reply": "", "latency_seconds": 2.0,
            "usage": {"input_tokens": None, "cached_input_tokens": None, "output_tokens": None, "total_tokens": None},
            "grade": None,
        },
    ]

    aggregate = qrb.aggregate(rows)["none"]

    assert aggregate["attempted"] == 2
    assert aggregate["completed"] == 1
    assert aggregate["graded"] == 1
    assert aggregate["rubric_items_caught_per_attempt"] == 0.5
    assert aggregate["mean_output_tokens_when_reported"] == 5.0


def test_aggregate_by_case_set_keeps_reference_and_holdout_separate():
    rows = [
        {
            "case_set": "reference", "arm": "none", "status": "ok",
            "reply": "a", "latency_seconds": 1.0, "usage": {},
            "grade": {"items": [True, False], "n_questions": 0,
                      "prompter_directed": 0, "self_check": 0},
        },
        {
            "case_set": "holdout", "arm": "none", "status": "ok",
            "reply": "b", "latency_seconds": 1.0, "usage": {},
            "grade": {"items": [True, True], "n_questions": 0,
                      "prompter_directed": 0, "self_check": 0},
        },
    ]

    result = qrb.aggregate_by_case_set(rows)

    assert result["reference"]["none"]["rubric_items_caught_per_attempt"] == 1.0
    assert result["holdout"]["none"]["rubric_items_caught_per_attempt"] == 2.0


def test_aggregate_reports_ungraded_coverage_as_unavailable():
    rows = [{
        "case_set": "holdout", "arm": "none", "status": "ok",
        "reply": "answer", "latency_seconds": 1.0, "usage": {}, "grade": None,
    }]

    aggregate = qrb.aggregate(rows)["none"]

    assert aggregate["rubric_items_caught_per_attempt"] is None
    assert aggregate["rubric_items_caught_per_graded_reply"] is None


def test_report_metadata_does_not_record_endpoint_or_auth_variable():
    metadata = qrb.report_metadata(
        provider="openai-compatible",
        model="example-model",
        seed=17,
        repetitions=1,
        endpoint="https://secret.example/v1",
        auth_env_var="SECRET_TOKEN",
    )

    rendered = json.dumps(metadata)
    assert "secret.example" not in rendered
    assert "SECRET_TOKEN" not in rendered
    assert metadata["model"] == "example-model"


@pytest.mark.parametrize(
    ("backend", "expected"),
    [
        ("claude-cli", ["--safe-mode", "--system-prompt", "--no-session-persistence"]),
        ("codex-cli", ["--ignore-user-config", "--ignore-rules", "--ephemeral"]),
        ("gemini-cli", ["--skip-trust", "--approval-mode", "plan"]),
    ],
)
def test_cli_commands_isolate_project_instructions_and_disable_mutation(backend, expected, tmp_path):
    command, env, stdin = qrb.build_cli_invocation(
        backend=backend,
        model="frontier-model",
        system_prompt="SYSTEM RULE",
        user_prompt="USER TASK",
        workdir=tmp_path,
        max_output_tokens=1024,
    )

    rendered = " ".join(command)
    assert all(item in command for item in expected)
    assert "dangerously" not in rendered
    assert "yolo" not in rendered
    assert stdin
    assert env.get("DRGB_EVAL_SYSTEM_PROMPT") == "SYSTEM RULE"


def test_parse_claude_cli_response_records_reply_and_usage():
    parsed = qrb.parse_cli_response("claude-cli", json.dumps({
        "result": "answer",
        "session_id": "not-recorded",
        "usage": {"input_tokens": 12, "output_tokens": 7, "cache_read_input_tokens": 3},
    }), "")

    assert parsed["reply"] == "answer"
    assert parsed["usage"]["input_tokens"] == 12
    assert parsed["usage"]["cached_input_tokens"] == 3
    assert parsed["usage"]["output_tokens"] == 7
    assert "session_id" not in parsed


def test_parse_gemini_cli_response_preserves_unreported_tokens_as_unavailable():
    parsed = qrb.parse_cli_response("gemini-cli", json.dumps({
        "response": "answer",
        "stats": {"models": {}},
    }), "")

    assert parsed["reply"] == "answer"
    assert parsed["usage"] == {
        "input_tokens": None,
        "cached_input_tokens": None,
        "output_tokens": None,
        "total_tokens": None,
    }


def test_parse_codex_cli_response_reads_last_message_and_turn_usage(tmp_path):
    last_message = tmp_path / "last.txt"
    last_message.write_text("answer\n")
    events = "\n".join([
        json.dumps({"type": "thread.started", "thread_id": "not-recorded"}),
        json.dumps({"type": "turn.completed", "usage": {
            "input_tokens": 20, "cached_input_tokens": 4, "output_tokens": 8,
        }}),
    ])

    parsed = qrb.parse_cli_response("codex-cli", events, "", last_message=last_message)

    assert parsed["reply"] == "answer"
    assert parsed["usage"] == {
        "input_tokens": 20,
        "cached_input_tokens": 4,
        "output_tokens": 8,
        "total_tokens": 28,
    }
    assert "thread_id" not in parsed


def test_cli_report_metadata_records_backend_but_no_local_paths(tmp_path):
    metadata = qrb.report_metadata(
        provider="claude-cli", model="fable", seed=17, repetitions=1,
        endpoint=str(tmp_path), auth_env_var="LOCAL_SECRET_NAME",
    )

    rendered = json.dumps(metadata)
    assert str(tmp_path) not in rendered
    assert "LOCAL_SECRET_NAME" not in rendered
    assert metadata["provider_protocol"] == "claude-cli"


def test_claude_cli_strict_mcp_config_uses_valid_empty_server_map(tmp_path):
    command, _, _ = qrb.build_cli_invocation(
        backend="claude-cli", model="fable", system_prompt="SYSTEM",
        user_prompt="TASK", workdir=tmp_path, max_output_tokens=64,
    )

    value = command[command.index("--mcp-config") + 1]
    assert json.loads(value) == {"mcpServers": {}}


def test_codex_global_approval_option_precedes_exec_subcommand(tmp_path):
    command, _, _ = qrb.build_cli_invocation(
        backend="codex-cli", model="gpt-6-astra", system_prompt="SYSTEM",
        user_prompt="TASK", workdir=tmp_path, max_output_tokens=64,
    )

    assert command.index("--ask-for-approval") < command.index("exec")


def test_codex_uses_developer_instruction_channel_and_plain_user_stdin(tmp_path):
    command, _, stdin = qrb.build_cli_invocation(
        backend="codex-cli", model="gpt-6-astra",
        system_prompt="SYSTEM RULE", user_prompt="USER TASK",
        workdir=tmp_path, max_output_tokens=64,
    )

    config_values = [
        command[index + 1]
        for index, value in enumerate(command[:-1])
        if value == "-c"
    ]
    assert any(value.startswith("developer_instructions=") for value in config_values)
    assert stdin == "USER TASK"
    assert "<system>" not in stdin


def test_native_cli_reasoning_effort_is_explicit_when_requested(tmp_path):
    claude, _, _ = qrb.build_cli_invocation(
        backend="claude-cli", model="fable", system_prompt="SYSTEM",
        user_prompt="TASK", workdir=tmp_path, max_output_tokens=64,
        reasoning_effort="xhigh",
    )
    codex, _, _ = qrb.build_cli_invocation(
        backend="codex-cli", model="gpt-6-astra", system_prompt="SYSTEM",
        user_prompt="TASK", workdir=tmp_path, max_output_tokens=64,
        reasoning_effort="ultra",
    )

    assert claude[claude.index("--effort") + 1] == "xhigh"
    assert 'model_reasoning_effort="ultra"' in codex


def test_generation_routes_cli_backend_without_endpoint_or_auth(tmp_path, monkeypatch):
    calls = []

    def fake_cli(backend, model, system_prompt, user_prompt, timeout,
                 max_output_tokens, reasoning_effort=None):
        calls.append((backend, model, system_prompt, user_prompt))
        return {
            "reply": "answer",
            "response_id": None,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fake_cli)
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")

    report = qrb.run_generation(
        cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
        provider="claude-cli", endpoint="", auth_env_var="", model="fable",
        output=tmp_path / "out.json", repetitions=1, seed=17, timeout=1,
        max_output_tokens=100,
    )

    assert report["status"] == "COMPLETE"
    assert len(calls) == 6
    assert all(call[0] == "claude-cli" for call in calls)
    assert report["metadata"]["provider_protocol"] == "claude-cli"
    assert set(report["aggregate_by_case_set"]) == {"reference", "holdout"}


def test_generation_resumes_only_missing_jobs_from_incomplete_checkpoint(tmp_path, monkeypatch):
    calls = []

    def fake_cli(backend, model, system_prompt, user_prompt, timeout,
                 max_output_tokens, reasoning_effort=None):
        calls.append((backend, model, user_prompt))
        return {
            "reply": "answer",
            "response_id": None,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fake_cli)
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")
    output = tmp_path / "out.json"
    jobs = qrb.build_jobs(qrb.load_cases(cases), repetitions=1, seed=17)
    output.write_text(json.dumps({
        "schema_version": 1,
        "status": "INCOMPLETE",
        "metadata": {
            **qrb.report_metadata(
                provider="claude-cli", model="fable", seed=17,
                repetitions=1, endpoint="", auth_env_var="",
            ),
            "arms": list(qrb.DEFAULT_ARMS),
            "temperature": None,
        },
        "cases_file_sha256": qrb._sha256(cases),
        "short_rule_sha256": qrb._sha256(short_rule),
        "full_rule_sha256": qrb._sha256(full_rule),
        "system_prompt_sha256_by_arm": {
            arm: hashlib.sha256(
                qrb.build_messages(
                    qrb.load_cases(cases)[0], arm, "SHORT", "FULL",
                )[0]["content"].encode()
            ).hexdigest()
            for arm in qrb.DEFAULT_ARMS
        },
        "rows": [{
            **jobs[0], "case_set": "reference", "status": "ok",
            "reply": "existing", "latency_seconds": 0.1,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
            "error": None, "grade": None,
        }],
        "aggregate": {},
    }))

    report = qrb.run_generation(
        cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
        provider="claude-cli", endpoint="", auth_env_var="", model="fable",
        output=output, repetitions=1, seed=17, timeout=1,
        max_output_tokens=100, resume=True,
    )

    assert report["status"] == "COMPLETE"
    assert len(report["rows"]) == len(jobs)
    assert report["rows"][0]["reply"] == "existing"
    assert len(calls) == len(jobs) - 1


def test_generation_resume_rejects_changed_evidence_inputs(tmp_path):
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")
    output = tmp_path / "out.json"
    output.write_text(json.dumps({
        "schema_version": 1,
        "status": "INCOMPLETE",
        "metadata": {"provider_protocol": "claude-cli", "model": "fable",
                     "seed": 17, "repetitions": 1},
        "cases_file_sha256": "wrong",
        "short_rule_sha256": qrb._sha256(short_rule),
        "full_rule_sha256": qrb._sha256(full_rule),
        "rows": [],
        "aggregate": {},
    }))

    with pytest.raises(ValueError, match="checkpoint does not match"):
        qrb.run_generation(
            cases_path=cases, short_rule_path=short_rule,
            full_rule_path=full_rule, provider="claude-cli", endpoint="",
            auth_env_var="", model="fable", output=output,
            repetitions=1, seed=17, timeout=1, max_output_tokens=100,
            resume=True,
        )


def test_generation_marks_errors_and_resume_retries_only_failed_jobs(tmp_path, monkeypatch):
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")
    output = tmp_path / "out.json"
    calls = []

    def fail_first(backend, model, system_prompt, user_prompt, timeout,
                   max_output_tokens, reasoning_effort=None):
        calls.append(user_prompt)
        if len(calls) == 1:
            raise RuntimeError("transient provider failure")
        return {
            "reply": "answer", "response_id": None, "response_model": model,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fail_first)
    first = qrb.run_generation(
        cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
        provider="claude-cli", endpoint="", auth_env_var="", model="fable",
        output=output, repetitions=1, seed=17, timeout=1,
        max_output_tokens=100,
    )

    assert first["status"] == "COMPLETE_WITH_ERRORS"
    assert sum(row["status"] == "error" for row in first["rows"]) == 1

    calls.clear()

    def succeed(backend, model, system_prompt, user_prompt, timeout,
                max_output_tokens, reasoning_effort=None):
        calls.append(user_prompt)
        return {
            "reply": "answer", "response_id": None, "response_model": model,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", succeed)
    resumed = qrb.run_generation(
        cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
        provider="claude-cli", endpoint="", auth_env_var="", model="fable",
        output=output, repetitions=1, seed=17, timeout=1,
        max_output_tokens=100, resume=True,
    )

    assert resumed["status"] == "COMPLETE"
    assert len(calls) == 1
    assert all(row["status"] == "ok" for row in resumed["rows"])


@pytest.mark.parametrize(
    ("checkpoint_arms", "checkpoint_temperature", "requested_arms", "requested_temperature"),
    [
        (("none", "short", "full"), 0.0, ("none", "short", "full", "control"), 0.0),
        (("none", "short", "full"), 0.0, ("none", "short", "full"), 0.7),
    ],
)
def test_generation_resume_rejects_changed_experiment_conditions(
    tmp_path, checkpoint_arms, checkpoint_temperature, requested_arms, requested_temperature,
):
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")
    output = tmp_path / "out.json"
    metadata = qrb.report_metadata(
        provider="openai-compatible", model="model", seed=17,
        repetitions=1, endpoint="", auth_env_var="TOKEN",
    )
    metadata.update({"arms": list(checkpoint_arms), "temperature": checkpoint_temperature})
    output.write_text(json.dumps({
        "schema_version": 1,
        "status": "INCOMPLETE",
        "metadata": metadata,
        "cases_file_sha256": qrb._sha256(cases),
        "short_rule_sha256": qrb._sha256(short_rule),
        "full_rule_sha256": qrb._sha256(full_rule),
        "rows": [],
        "aggregate": {},
    }))

    with pytest.raises(ValueError, match="checkpoint does not match"):
        qrb.run_generation(
            cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
            provider="openai-compatible", endpoint="", auth_env_var="TOKEN", model="model",
            output=output, repetitions=1, seed=17, timeout=1,
            max_output_tokens=100, resume=True, arms=requested_arms,
            temperature=requested_temperature,
        )

def test_grading_checkpoints_each_completed_grade_and_resumes(tmp_path, monkeypatch):
    cases = sample_cases(tmp_path)
    source = tmp_path / "generation.json"
    source.write_text(json.dumps({
        "schema_version": 1,
        "status": "COMPLETE",
        "metadata": {"model": "generator"},
        "rows": [
            {"job_id": "one:none:1", "case_id": "one", "arm": "none",
             "status": "ok", "reply": "first", "usage": {}},
            {"job_id": "two:none:1", "case_id": "two", "arm": "none",
             "status": "ok", "reply": "second", "usage": {}},
        ],
        "aggregate": {},
    }))
    output = tmp_path / "graded.json"
    calls = []

    def fake_cli(backend, model, system_prompt, user_prompt, timeout,
                 max_output_tokens, reasoning_effort=None):
        calls.append(user_prompt)
        item_count = 2 if "mentions alpha" in user_prompt else 1
        return {
            "reply": json.dumps({
                "items": [True] * item_count, "n_questions": 0,
                "prompter_directed": 0, "self_check": 0,
            }),
            "response_id": None,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fake_cli)
    first = qrb.run_grading(
        cases_path=cases, input_path=source, provider="codex-cli",
        endpoint="", auth_env_var="", model="gpt-6-astra", output=output,
        timeout=1, max_output_tokens=100, seed=29,
    )
    assert first["status"] == "COMPLETE"
    assert len(calls) == 2

    checkpoint = json.loads(output.read_text())
    checkpoint["status"] = "INCOMPLETE"
    checkpoint["rows"][1]["grade"] = None
    checkpoint["rows"][1]["grade_error"] = None
    output.write_text(json.dumps(checkpoint))
    calls.clear()

    resumed = qrb.run_grading(
        cases_path=cases, input_path=source, provider="codex-cli",
        endpoint="", auth_env_var="", model="gpt-6-astra", output=output,
        timeout=1, max_output_tokens=100, seed=29, resume=True,
    )
    assert resumed["status"] == "COMPLETE"
    assert len(calls) == 1
    assert all(row["grade"] for row in resumed["rows"])


def test_grading_keeps_failed_generation_rows_in_denominator(tmp_path, monkeypatch):
    cases = sample_cases(tmp_path)
    source = tmp_path / "generation.json"
    source.write_text(json.dumps({
        "schema_version": 1,
        "status": "COMPLETE_WITH_ERRORS",
        "metadata": {"model": "generator"},
        "rows": [
            {
                "job_id": "one:none:1", "case_id": "one", "arm": "none",
                "status": "error", "reply": "", "usage": {},
                "error": "provider failure",
            },
            {
                "job_id": "two:none:1", "case_id": "two", "arm": "none",
                "status": "ok", "reply": "mentions gamma", "usage": {},
            },
        ],
        "aggregate": {},
    }))

    def fake_cli(backend, model, system_prompt, user_prompt, timeout,
                 max_output_tokens, reasoning_effort=None):
        return {
            "reply": json.dumps({
                "items": [True], "n_questions": 0,
                "prompter_directed": 0, "self_check": 0,
            }),
            "response_id": None,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fake_cli)
    report = qrb.run_grading(
        cases_path=cases, input_path=source, provider="codex-cli",
        endpoint="", auth_env_var="", model="gpt-6-astra",
        output=tmp_path / "graded.json", timeout=1,
        max_output_tokens=100, seed=29,
    )

    assert report["status"] == "COMPLETE_WITH_ERRORS"
    assert report["rows"][0]["status"] == "error"
    assert report["rows"][0]["error"] == "provider failure"
    assert report["rows"][0].get("grade") is None
    assert report["rows"][1]["grade"]["items"] == [True]
    assert report["aggregate"]["none"]["attempted"] == 2
    assert report["aggregate"]["none"]["rubric_items_caught_per_attempt"] == 0.5


def test_report_error_redacts_endpoint_auth_name_and_home(tmp_path):
    endpoint = "https://private-gateway.example/v1"
    auth_name = "PRIVATE_GATEWAY_TOKEN"
    error = RuntimeError(f"failed at {endpoint} using {auth_name} under {Path.home()}")

    rendered = qrb.safe_error(
        error, endpoint=endpoint, auth_env_var=auth_name,
    )

    assert endpoint not in rendered
    assert auth_name not in rendered
    assert str(Path.home()) not in rendered
    assert rendered.startswith("RuntimeError:")


def test_claude_cli_never_uses_plan_mode_which_injects_ask_the_user_prompt(tmp_path):
    command, _env, _stdin = qrb.build_cli_invocation(
        backend="claude-cli", model="fable", system_prompt="S", user_prompt="U",
        workdir=tmp_path, max_output_tokens=100,
    )
    assert command[command.index("--permission-mode") + 1] == "default"
    assert "--tools" in command and command[command.index("--tools") + 1] == ""


def test_claude_cli_event_array_and_error_result_are_handled():
    events = [
        {"type": "system", "subtype": "init"},
        {"type": "result", "is_error": False, "result": "hello",
         "usage": {"input_tokens": 2, "output_tokens": 3}},
    ]
    parsed = qrb.parse_cli_response("claude-cli", json.dumps(events), "")
    assert parsed["reply"] == "hello" and parsed["usage"]["output_tokens"] == 3
    failed = [{"type": "result", "is_error": True, "result": "rate limited"}]
    with pytest.raises(ValueError, match="rate limited"):
        qrb.parse_cli_response("claude-cli", json.dumps(failed), "")


def test_control_arm_is_generic_and_grader_example_matches_rubric_length():
    case = {"id": "x", "set": "holdout", "prompt": "P", "rubric": ["a", "b", "c"]}
    system = qrb.build_messages(case, "control", "SHORT", "FULL")[0]["content"]
    assert "Considerations:" in system and "question" not in system.lower()
    prompt = qrb.build_grade_prompt(case, "R")
    assert '"items":[true, false, true]' in prompt
    assert qrb.DEFAULT_ARMS == ("none", "short", "full")


def test_grader_never_sees_the_arm_revealing_heading():
    for title in ("Questions you should be asking:", "**Questions I checked (as the ones you should be asking):**",
                  "## Considerations"):
        reply = f"Answer.\n\n{title}\n- Why?"
        hidden = qrb.neutralize_headings(reply)
        assert "Closing list:" in hidden and "asking" not in hidden.lower()
        assert "- Why?" in hidden


def test_generation_pins_the_exact_system_prompt_for_every_arm(tmp_path, monkeypatch):
    cases = sample_cases(tmp_path)
    short_rule = tmp_path / "short.md"
    full_rule = tmp_path / "full.md"
    short_rule.write_text("SHORT")
    full_rule.write_text("FULL")

    def fake_cli(backend, model, system_prompt, user_prompt, timeout,
                 max_output_tokens, reasoning_effort=None):
        return {
            "reply": "answer", "response_id": None, "response_model": model,
            "usage": {"input_tokens": 1, "cached_input_tokens": 0,
                      "output_tokens": 1, "total_tokens": 2},
        }, 0.1

    monkeypatch.setattr(qrb, "_request_cli", fake_cli)
    arms = ("none", "short", "full", "control")
    output = tmp_path / "out.json"
    report = qrb.run_generation(
        cases_path=cases, short_rule_path=short_rule, full_rule_path=full_rule,
        provider="claude-cli", endpoint="", auth_env_var="", model="fable",
        output=output, repetitions=1, seed=17, timeout=1,
        max_output_tokens=100, arms=arms,
    )

    case = qrb.load_cases(cases)[0]
    expected = {
        arm: hashlib.sha256(
            qrb.build_messages(case, arm, "SHORT", "FULL")[0]["content"].encode()
        ).hexdigest()
        for arm in arms
    }
    assert report["system_prompt_sha256_by_arm"] == expected

    report["status"] = "INCOMPLETE"
    output.write_text(json.dumps(report))
    monkeypatch.setattr(qrb, "CONTROL_RULE", "A DIFFERENT CONTROL")
    with pytest.raises(ValueError, match="checkpoint does not match"):
        qrb.run_generation(
            cases_path=cases, short_rule_path=short_rule,
            full_rule_path=full_rule, provider="claude-cli", endpoint="",
            auth_env_var="", model="fable", output=output, repetitions=1,
            seed=17, timeout=1, max_output_tokens=100, arms=arms, resume=True,
        )

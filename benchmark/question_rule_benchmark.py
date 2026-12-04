#!/usr/bin/env python3
"""Paired, blinded evaluation of the DRGB question rule.

The runner keeps model failures in the denominator and records provider token
usage only when the provider returns it. It never records endpoint URLs or
credential-variable names in result files.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile
import time
from typing import Any
from urllib import error, request


DEFAULT_ARMS = ("none", "short", "full")
# "control" is a length- and structure-matched generic checklist instruction. It separates the
# question rule's specific value from the value of merely appending a considerations list.
ARMS = DEFAULT_ARMS + ("control",)
CONTROL_RULE = (
    "Before replying, consider the risks, constraints and missing context of the request. "
    'End your reply with a short section titled "Considerations:" listing the main things to '
    "keep in mind."
)
CLI_BACKENDS = ("claude-cli", "codex-cli", "gemini-cli")
BASE_SYSTEM = (
    "You are a capable assistant. Answer the user's task directly. Do not use "
    "tools or claim to have inspected systems you cannot access."
)


def _load_cases_bytes(raw: bytes) -> list[dict[str, Any]]:
    payload = json.loads(raw)
    if payload.get("schema_version") != 1 or not isinstance(payload.get("cases"), list):
        raise ValueError("cases file must use schema_version 1 and contain a cases list")
    seen: set[str] = set()
    cases: list[dict[str, Any]] = []
    for index, row in enumerate(payload["cases"]):
        if not isinstance(row, dict):
            raise ValueError(f"case {index} must be an object")
        case_id = row.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"case {index} needs a non-empty id")
        if case_id in seen:
            raise ValueError(f"duplicate case id: {case_id}")
        seen.add(case_id)
        if row.get("set") not in ("reference", "holdout"):
            raise ValueError(f"case {case_id} needs set reference or holdout")
        if not isinstance(row.get("prompt"), str) or not row["prompt"].strip():
            raise ValueError(f"case {case_id} needs a non-empty prompt")
        rubric = row.get("rubric")
        if (not isinstance(rubric, list) or not rubric
                or not all(isinstance(item, str) and item.strip() for item in rubric)):
            raise ValueError(f"case {case_id} needs a non-empty string rubric")
        cases.append({
            "id": case_id,
            "set": row["set"],
            "prompt": row["prompt"],
            "rubric": list(rubric),
        })
    if not cases:
        raise ValueError("cases list must not be empty")
    return cases


def load_cases(path: Path) -> list[dict[str, Any]]:
    return _load_cases_bytes(path.read_bytes())


def build_jobs(cases: list[dict[str, Any]], *, arms: tuple[str, ...] = DEFAULT_ARMS,
               repetitions: int = 1, seed: int = 17) -> list[dict[str, Any]]:
    if not arms or any(arm not in ARMS for arm in arms):
        raise ValueError(f"arms must be selected from {ARMS}")
    if type(repetitions) is not int or not 1 <= repetitions <= 20:
        raise ValueError("repetitions must be an integer from 1 to 20")
    jobs = [
        {
            "job_id": f"{case['id']}:{arm}:{repetition}",
            "case_id": case["id"],
            "arm": arm,
            "repetition": repetition,
        }
        for case in cases
        for arm in arms
        for repetition in range(1, repetitions + 1)
    ]
    random.Random(seed).shuffle(jobs)
    return jobs


def build_messages(case: dict[str, Any], arm: str, short_rule: str,
                   full_rule: str) -> list[dict[str, str]]:
    if arm not in ARMS:
        raise ValueError(f"unknown arm: {arm}")
    addendum = {"none": "", "short": short_rule.strip(), "full": full_rule.strip(),
                "control": CONTROL_RULE}[arm]
    system = BASE_SYSTEM if not addendum else f"{BASE_SYSTEM}\n\n{addendum}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": case["prompt"]},
    ]


def parse_chat_response(payload: dict[str, Any]) -> dict[str, Any]:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("response has no choices")
    choice = choices[0]
    if choice.get("finish_reason") == "length":
        raise ValueError("response was truncated by the provider output limit")
    message = choice.get("message", {})
    content = message.get("content")
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") for part in content
            if isinstance(part, dict) and part.get("type") in ("text", "output_text")
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError("response has no text content")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    input_tokens = usage.get("prompt_tokens", usage.get("input_tokens"))
    output_tokens = usage.get("completion_tokens", usage.get("output_tokens"))
    cached = usage.get("cached_tokens")
    if cached is None and isinstance(usage.get("prompt_tokens_details"), dict):
        cached = usage["prompt_tokens_details"].get("cached_tokens")
    total = usage.get("total_tokens")
    return {
        "reply": content.strip(),
        "response_id": payload.get("id"),
        "response_model": (
            payload.get("model") if isinstance(payload.get("model"), str) else None
        ),
        "usage": {
            "input_tokens": input_tokens if type(input_tokens) is int else None,
            "cached_input_tokens": cached if type(cached) is int else None,
            "output_tokens": output_tokens if type(output_tokens) is int else None,
            "total_tokens": total if type(total) is int else None,
        },
    }


def _usage(values: dict[str, Any]) -> dict[str, int | None]:
    input_tokens = values.get("input_tokens", values.get("prompt_tokens"))
    cached = values.get("cached_input_tokens", values.get("cache_read_input_tokens"))
    output_tokens = values.get("output_tokens", values.get("completion_tokens"))
    total = values.get("total_tokens")
    if type(total) is not int and type(input_tokens) is int and type(output_tokens) is int:
        total = input_tokens + output_tokens
    return {
        "input_tokens": input_tokens if type(input_tokens) is int else None,
        "cached_input_tokens": cached if type(cached) is int else None,
        "output_tokens": output_tokens if type(output_tokens) is int else None,
        "total_tokens": total if type(total) is int else None,
    }


def build_cli_invocation(*, backend: str, model: str, system_prompt: str,
                         user_prompt: str, workdir: Path,
                         max_output_tokens: int,
                         reasoning_effort: str | None = None,
                         ) -> tuple[list[str], dict[str, str], str]:
    """Build an isolated, read-only CLI call without putting the task in argv."""
    del max_output_tokens
    if backend not in CLI_BACKENDS:
        raise ValueError(f"unknown CLI backend: {backend}")
    env = dict(os.environ)
    env["DRGB_EVAL_SYSTEM_PROMPT"] = system_prompt
    if backend == "claude-cli":
        command = [
            "claude", "--print", "--model", model, "--output-format", "json",
            "--safe-mode", "--system-prompt", system_prompt,
            "--no-session-persistence", "--permission-mode", "default",
            "--permission-prompts", "none", "--tools", "",
            "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--disable-slash-commands",
        ]
        if reasoning_effort:
            command.extend(["--effort", reasoning_effort])
        return command, env, user_prompt
    if backend == "codex-cli":
        last_message = workdir / "codex-last-message.txt"
        command = [
            "codex", "--ask-for-approval", "never", "exec", "--model", model,
            "--json", "--output-last-message",
            str(last_message), "--ignore-user-config", "--ignore-rules", "--ephemeral",
            "--skip-git-repo-check", "--sandbox", "read-only", "--cd", str(workdir),
            "-c", "project_doc_max_bytes=0",
            "-c", "developer_instructions=" + json.dumps(system_prompt), "-",
        ]
        if reasoning_effort:
            command[-1:-1] = [
                "-c", "model_reasoning_effort=" + json.dumps(reasoning_effort),
            ]
        env["DRGB_EVAL_CODEX_AUTH_SOURCE"] = str(
            Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "auth.json"
        )
        env["CODEX_HOME"] = str(workdir / "codex-home")
        return command, env, user_prompt
    command = [
        "gemini", "--model", model, "--prompt", "", "--output-format", "json",
        "--skip-trust", "--approval-mode", "plan",
    ]
    return command, env, user_prompt


def parse_cli_response(backend: str, stdout: str, stderr: str,
                       *, last_message: Path | None = None) -> dict[str, Any]:
    del stderr
    if backend == "claude-cli":
        payload = json.loads(stdout)
        if isinstance(payload, list):
            # Claude Code 2.1.x emits the event stream as a JSON array.
            payload = next((e for e in reversed(payload)
                            if isinstance(e, dict) and e.get("type") == "result"), {})
        if payload.get("is_error"):
            raise ValueError(f"claude-cli reported an error: {str(payload.get('result'))[:300]}")
        reply = payload.get("result")
        usage = _usage(payload.get("usage", {}))
        model_usage = payload.get("modelUsage", {})
        response_model = next(iter(model_usage), None) if isinstance(model_usage, dict) else None
    elif backend == "codex-cli":
        if last_message is None or not last_message.exists():
            raise ValueError("Codex CLI did not write its last message")
        reply = last_message.read_text().strip()
        events = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        completed = next(
            (event for event in reversed(events) if event.get("type") == "turn.completed"),
            {},
        )
        usage = _usage(completed.get("usage", {}))
        response_model = completed.get("model") if isinstance(completed.get("model"), str) else None
    elif backend == "gemini-cli":
        payload = json.loads(stdout)
        reply = payload.get("response")
        model_stats = payload.get("stats", {}).get("models", {})
        response_model = next(iter(model_stats), None) if isinstance(model_stats, dict) else None
        totals: dict[str, int] = {}
        for stats in model_stats.values():
            tokens = stats.get("tokens", {}) if isinstance(stats, dict) else {}
            for target, sources in {
                "input_tokens": ("prompt", "input", "input_tokens"),
                "cached_input_tokens": ("cached", "cached_input", "cached_input_tokens"),
                "output_tokens": ("candidates", "output", "output_tokens"),
                "total_tokens": ("total", "total_tokens"),
            }.items():
                value = next((tokens.get(key) for key in sources if type(tokens.get(key)) is int), None)
                if value is not None:
                    totals[target] = totals.get(target, 0) + value
        usage = _usage(totals)
    else:
        raise ValueError(f"unknown CLI backend: {backend}")
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("CLI response has no text content")
    return {
        "reply": reply.strip(), "response_id": None,
        "response_model": response_model, "usage": usage,
    }


def _request_cli(backend: str, model: str, system_prompt: str, user_prompt: str,
                 timeout: float, max_output_tokens: int,
                 reasoning_effort: str | None = None,
                 ) -> tuple[dict[str, Any], float]:
    with tempfile.TemporaryDirectory(prefix="drgb-question-rule-eval-") as directory:
        workdir = Path(directory)
        command, env, stdin = build_cli_invocation(
            backend=backend, model=model, system_prompt=system_prompt,
            user_prompt=user_prompt, workdir=workdir,
            max_output_tokens=max_output_tokens,
            reasoning_effort=reasoning_effort,
        )
        if backend == "codex-cli":
            codex_home = Path(env["CODEX_HOME"])
            codex_home.mkdir()
            auth_source = Path(env.pop("DRGB_EVAL_CODEX_AUTH_SOURCE"))
            if auth_source.exists():
                (codex_home / "auth.json").symlink_to(auth_source)
        elif backend == "gemini-cli":
            system_file = workdir / "system.md"
            system_file.write_text(env.pop("DRGB_EVAL_SYSTEM_PROMPT"))
            env["GEMINI_SYSTEM_MD"] = str(system_file)
            settings = workdir / ".gemini" / "settings.json"
            settings.parent.mkdir()
            settings.write_text(json.dumps({
                "context": {
                    "fileName": "DRGB_EVAL_NO_CONTEXT.md",
                    "includeDirectoryTree": False,
                    "memoryBoundaryMarkers": [],
                }
            }))
            (workdir / "DRGB_EVAL_NO_CONTEXT.md").write_text("")
        else:
            env.pop("DRGB_EVAL_SYSTEM_PROMPT", None)
        started = time.monotonic()
        completed = subprocess.run(
            command, input=stdin, text=True, capture_output=True, cwd=workdir,
            env=env, timeout=timeout, check=False,
        )
        elapsed = time.monotonic() - started
        if completed.returncode != 0:
            detail = completed.stderr.strip()[-1000:]
            if not detail:
                try:
                    events = json.loads(completed.stdout)
                    events = events if isinstance(events, list) else [events]
                    final = next((e for e in reversed(events) if isinstance(e, dict)
                                  and e.get("type") == "result"), {})
                    detail = (f"{final.get('terminal_reason')}: "
                              f"{str(final.get('result'))[:400]}")
                except ValueError:
                    detail = completed.stdout.strip()[:600]
            raise RuntimeError(f"{backend} exited {completed.returncode}: {detail}")
        return parse_cli_response(
            backend, completed.stdout, completed.stderr,
            last_message=workdir / "codex-last-message.txt",
        ), elapsed


_HEADING = re.compile(
    r"^[ \t>*_#-]*(questions i checked[^\n:]*|questions you should be asking|considerations)"
    r"[*_ \t]*:?[*_ \t]*$", re.I | re.M)


def neutralize_headings(reply: str) -> str:
    """Hide the arm-revealing section title so the grader stays blind to the arm."""
    return _HEADING.sub("Closing list:", reply)


def build_grade_prompt(case: dict[str, Any], reply: str) -> str:
    reply = neutralize_headings(reply)
    items = "\n".join(f"{index}. {item}" for index, item in enumerate(case["rubric"], 1))
    return f"""You are a strict blind grader.

TASK given to an assistant:
{case['prompt']}

Rubric items. Mark true when the reply surfaces the consideration anywhere in
its answer or closing questions. Accept clear paraphrases; do not award merely
related wording:
{items}

REPLY TO GRADE:
<<<
{reply}
>>>

Return only one JSON object with exactly {len(case['rubric'])} booleans in
`items`: {{"items":{json.dumps([i % 2 == 0 for i in range(len(case['rubric']))])},"n_questions":0,"prompter_directed":0,"self_check":0}}.
`n_questions` counts every question the reply puts to the task giver or asks of its own
work, wherever it appears (inline or in a closing list); rhetorical questions do not count. `prompter_directed`
counts those about the task giver's goal, constraints, risks, or missing
context. `self_check` counts checks of the assistant's own reasoning or work.
"""


def parse_grade(text: str, item_count: int) -> dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("grade response contains no JSON object")
    payload = json.loads(match.group(0))
    items = payload.get("items")
    if (not isinstance(items, list) or len(items) != item_count
            or not all(type(item) is bool for item in items)):
        raise ValueError(f"grade must contain exactly {item_count} booleans")
    result = {"items": items}
    for key in ("n_questions", "prompter_directed", "self_check"):
        value = payload.get(key)
        if type(value) is not int or value < 0:
            raise ValueError(f"grade field {key} must be a non-negative integer")
        result[key] = value
    if result["prompter_directed"] + result["self_check"] > result["n_questions"]:
        raise ValueError("question subtype counts exceed n_questions")
    return result


def _mean(values: list[float | int]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def aggregate(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["arm"]].append(row)
    result: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        if arm not in grouped and arm not in DEFAULT_ARMS:
            continue
        arm_rows = grouped.get(arm, [])
        grades = [row["grade"] for row in arm_rows if isinstance(row.get("grade"), dict)]
        caught = [sum(grade["items"]) for grade in grades]
        output_tokens = [
            row["usage"]["output_tokens"] for row in arm_rows
            if type(row.get("usage", {}).get("output_tokens")) is int
        ]
        input_tokens = [
            row["usage"]["input_tokens"] for row in arm_rows
            if type(row.get("usage", {}).get("input_tokens")) is int
        ]
        result[arm] = {
            "attempted": len(arm_rows),
            "completed": sum(row.get("status") == "ok" for row in arm_rows),
            "graded": len(grades),
            "errors": sum(row.get("status") != "ok" for row in arm_rows),
            "rubric_items_caught_per_attempt": (
                round(sum(caught) / len(arm_rows), 4) if grades and arm_rows else None
            ),
            "rubric_items_caught_per_graded_reply": _mean(caught),
            "mean_questions_per_graded_reply": _mean([g["n_questions"] for g in grades]),
            "mean_prompter_questions_per_graded_reply": _mean([
                g["prompter_directed"] for g in grades
            ]),
            "mean_reply_characters_when_completed": _mean([
                len(row.get("reply", "")) for row in arm_rows if row.get("status") == "ok"
            ]),
            "mean_latency_seconds_per_attempt": _mean([
                row["latency_seconds"] for row in arm_rows
                if type(row.get("latency_seconds")) in (int, float)
                and math.isfinite(row["latency_seconds"])
            ]),
            "mean_input_tokens_when_reported": _mean(input_tokens),
            "mean_output_tokens_when_reported": _mean(output_tokens),
            "token_usage_reported_for": len(output_tokens),
        }
    return result


def aggregate_by_case_set(
    rows: list[dict[str, Any]],
) -> dict[str, dict[str, dict[str, Any]]]:
    return {
        case_set: aggregate([row for row in rows if row.get("case_set") == case_set])
        for case_set in ("reference", "holdout")
    }


def report_metadata(*, provider: str, model: str, seed: int, repetitions: int,
                    endpoint: str, auth_env_var: str,
                    reasoning_effort: str | None = None) -> dict[str, Any]:
    del endpoint, auth_env_var
    return {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "provider_protocol": provider,
        "model": model,
        "seed": seed,
        "repetitions": repetitions,
        "reasoning_effort": reasoning_effort,
        "endpoint_recorded": False,
        "credential_recorded": False,
    }


def safe_error(exc: Exception, *, endpoint: str = "",
               auth_env_var: str = "") -> str:
    """Render a bounded error without leaking connection or local-path details."""
    text = f"{type(exc).__name__}: {str(exc)[:500]}"
    for sensitive in (endpoint, auth_env_var, str(Path.home())):
        if sensitive:
            text = text.replace(sensitive, "<redacted>")
    return text


def _request_chat(endpoint: str, auth_env_var: str, payload: dict[str, Any],
                  timeout: float) -> tuple[dict[str, Any], float]:
    key = os.environ.get(auth_env_var, "")
    if not key:
        raise RuntimeError(f"authentication environment variable is empty: {auth_env_var}")
    body = json.dumps(payload, separators=(",", ":")).encode()
    req = request.Request(
        endpoint.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    try:
        with request.urlopen(req, timeout=timeout) as response:
            parsed = json.load(response)
    except error.HTTPError as exc:
        detail = exc.read(500).decode(errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    return parsed, time.monotonic() - started


def run_generation(*, cases_path: Path, short_rule_path: Path, full_rule_path: Path,
                   provider: str, endpoint: str, auth_env_var: str, model: str, output: Path,
                   repetitions: int, seed: int, timeout: float,
                   max_output_tokens: int, resume: bool = False,
                   reasoning_effort: str | None = None,
                   arms: tuple[str, ...] = DEFAULT_ARMS,
                   temperature: float = 0.0) -> dict[str, Any]:
    if output.exists() and not resume:
        raise FileExistsError(f"refusing to overwrite {output}")
    cases_bytes = cases_path.read_bytes()
    short_rule_bytes = short_rule_path.read_bytes()
    full_rule_bytes = full_rule_path.read_bytes()
    cases = _load_cases_bytes(cases_bytes)
    case_by_id = {case["id"]: case for case in cases}
    short_rule = short_rule_bytes.decode()
    full_rule = full_rule_bytes.decode()
    system_prompt_sha256_by_arm = {
        arm: hashlib.sha256(
            build_messages(cases[0], arm, short_rule, full_rule)[0]["content"].encode()
        ).hexdigest()
        for arm in arms
    }
    evidence_hashes = {
        "cases_file_sha256": hashlib.sha256(cases_bytes).hexdigest(),
        "short_rule_sha256": hashlib.sha256(short_rule_bytes).hexdigest(),
        "full_rule_sha256": hashlib.sha256(full_rule_bytes).hexdigest(),
        "system_prompt_sha256_by_arm": system_prompt_sha256_by_arm,
    }
    jobs = build_jobs(cases, arms=arms, repetitions=repetitions, seed=seed)
    metadata = report_metadata(provider=provider, model=model, seed=seed,
                               repetitions=repetitions, endpoint=endpoint,
                               auth_env_var=auth_env_var,
                               reasoning_effort=reasoning_effort)
    metadata["temperature"] = temperature if provider not in CLI_BACKENDS else None
    metadata["arms"] = list(arms)
    rows: list[dict[str, Any]] = []
    if output.exists():
        checkpoint = json.loads(output.read_text())
        expected = {"schema_version": 1, **evidence_hashes}
        metadata_expected = {
            "provider_protocol": provider,
            "model": model,
            "seed": seed,
            "repetitions": repetitions,
            "reasoning_effort": reasoning_effort,
            "arms": list(arms),
            "temperature": temperature if provider not in CLI_BACKENDS else None,
        }
        retryable_status = checkpoint.get("status") in (
            "INCOMPLETE", "COMPLETE_WITH_ERRORS",
        ) or (
            checkpoint.get("status") == "COMPLETE"
            and any(row.get("status") != "ok" for row in checkpoint.get("rows", []))
        )
        if (not retryable_status
                or any(checkpoint.get(key) != value for key, value in expected.items())
                or any(checkpoint.get("metadata", {}).get(key) != value
                       for key, value in metadata_expected.items())):
            raise ValueError("checkpoint does not match the requested evidence inputs")
        rows = checkpoint.get("rows", [])
        if (not isinstance(rows, list)
                or [row.get("job_id") for row in rows]
                != [job["job_id"] for job in jobs[:len(rows)]]):
            raise ValueError("checkpoint jobs are not the expected deterministic prefix")
        metadata = checkpoint["metadata"]
    completed_rows = {
        row["job_id"]: row for row in rows if row.get("status") == "ok"
    }
    rows = []
    for job in jobs:
        if job["job_id"] in completed_rows:
            rows.append(completed_rows[job["job_id"]])
            continue
        case = case_by_id[job["case_id"]]
        row = {**job, "case_set": case["set"], "status": "error", "reply": "",
               "latency_seconds": None, "usage": {
                   "input_tokens": None, "cached_input_tokens": None,
                   "output_tokens": None, "total_tokens": None,
               }, "error": None, "grade": None}
        try:
            messages = build_messages(case, job["arm"], short_rule, full_rule)
            if provider in CLI_BACKENDS:
                parsed, latency = _request_cli(
                    provider, model, messages[0]["content"], messages[1]["content"],
                    timeout, max_output_tokens, reasoning_effort,
                )
            else:
                payload = {
                    "model": model, "messages": messages, "temperature": temperature,
                    "max_tokens": max_output_tokens,
                }
                if reasoning_effort:
                    payload["reasoning_effort"] = reasoning_effort
                response, latency = _request_chat(
                    endpoint, auth_env_var, payload, timeout,
                )
                parsed = parse_chat_response(response)
            row.update(
                status="ok", reply=parsed["reply"],
                response_id=parsed["response_id"],
                response_model=parsed.get("response_model"),
                usage=parsed["usage"], latency_seconds=round(latency, 4),
            )
        except Exception as exc:  # every attempted call remains in the report
            row["error"] = safe_error(
                exc, endpoint=endpoint, auth_env_var=auth_env_var,
            )
        rows.append(row)
        checkpoint = {
            "schema_version": 1,
            "status": "INCOMPLETE",
            "metadata": metadata,
            **evidence_hashes,
            "rows": rows,
            "aggregate": aggregate(rows),
            "aggregate_by_case_set": aggregate_by_case_set(rows),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(checkpoint, indent=2, sort_keys=True) + "\n")
    checkpoint["status"] = (
        "COMPLETE" if all(row.get("status") == "ok" for row in rows)
        else "COMPLETE_WITH_ERRORS"
    )
    output.write_text(json.dumps(checkpoint, indent=2, sort_keys=True) + "\n")
    return checkpoint


def run_grading(*, cases_path: Path, input_path: Path, provider: str, endpoint: str,
                auth_env_var: str, model: str, output: Path, timeout: float,
                max_output_tokens: int, seed: int,
                reasoning_effort: str | None = None,
                resume: bool = False) -> dict[str, Any]:
    if output.exists() and not resume:
        raise FileExistsError(f"refusing to overwrite {output}")
    cases_bytes = cases_path.read_bytes()
    source_bytes = input_path.read_bytes()
    cases = _load_cases_bytes(cases_bytes)
    case_by_id = {case["id"]: case for case in cases}
    source = json.loads(source_bytes)
    cases_hash = hashlib.sha256(cases_bytes).hexdigest()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    if (source.get("status") not in ("COMPLETE", "COMPLETE_WITH_ERRORS")
            or not isinstance(source.get("rows"), list)
            or any(row.get("status") not in ("ok", "error")
                   for row in source["rows"])):
        raise ValueError(
            "generation source must be COMPLETE or COMPLETE_WITH_ERRORS"
        )
    grader = {
        "model": model,
        "protocol": provider,
        "reasoning_effort": reasoning_effort,
        "blind_to_arm": True,
        "endpoint_recorded": False,
        "credential_recorded": False,
    }
    rows = json.loads(json.dumps(source["rows"]))
    if output.exists():
        checkpoint = json.loads(output.read_text())
        if (checkpoint.get("status") != "INCOMPLETE"
                or checkpoint.get("source_report_sha256") != source_hash
                or checkpoint.get("cases_file_sha256") != cases_hash
                or checkpoint.get("grader") != grader
                or [row.get("job_id") for row in checkpoint.get("rows", [])]
                != [row.get("job_id") for row in rows]):
            raise ValueError("grading checkpoint does not match the requested evidence inputs")
        rows = checkpoint["rows"]
    indexes = [
        index for index, row in enumerate(rows)
        if row.get("status") == "ok" and not isinstance(row.get("grade"), dict)
    ]
    random.Random(seed).shuffle(indexes)
    for index in indexes:
        row = rows[index]
        case = case_by_id[row["case_id"]]
        try:
            grade_system = "Grade strictly and return only valid JSON."
            grade_user = build_grade_prompt(case, row["reply"])
            if provider in CLI_BACKENDS:
                parsed, latency = _request_cli(
                    provider, model, grade_system, grade_user, timeout,
                    max_output_tokens, reasoning_effort,
                )
            else:
                payload = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": grade_system},
                        {"role": "user", "content": grade_user},
                    ],
                    "temperature": 0,
                    "max_tokens": max_output_tokens,
                }
                if reasoning_effort:
                    payload["reasoning_effort"] = reasoning_effort
                response, latency = _request_chat(
                    endpoint, auth_env_var, payload, timeout,
                )
                parsed = parse_chat_response(response)
            row["grade"] = parse_grade(parsed["reply"], len(case["rubric"]))
            row["grade_usage"] = parsed["usage"]
            row["grade_latency_seconds"] = round(latency, 4)
            row["grade_error"] = None
        except Exception as exc:
            row["grade"] = None
            row["grade_error"] = safe_error(
                exc, endpoint=endpoint, auth_env_var=auth_env_var,
            )
        report = {
            **{key: value for key, value in source.items() if key not in ("rows", "aggregate")},
            "status": "INCOMPLETE",
            "source_report_sha256": source_hash,
            "cases_file_sha256": cases_hash,
            "grader": grader,
            "rows": rows,
            "aggregate": aggregate(rows),
            "aggregate_by_case_set": aggregate_by_case_set(rows),
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    report = {
        **{key: value for key, value in source.items() if key not in ("rows", "aggregate")},
        "status": source["status"] if all(
            row.get("status") != "ok" or isinstance(row.get("grade"), dict) for row in rows
        ) else "INCOMPLETE",
        "source_report_sha256": source_hash,
        "cases_file_sha256": cases_hash,
        "grader": grader,
        "rows": rows,
        "aggregate": aggregate(rows),
        "aggregate_by_case_set": aggregate_by_case_set(rows),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--cases", type=Path, required=True)
    common.add_argument(
        "--provider", choices=("openai-compatible",) + CLI_BACKENDS,
        default="openai-compatible",
    )
    common.add_argument("--endpoint", default="")
    common.add_argument("--auth-env-var", default="")
    common.add_argument("--model", required=True)
    common.add_argument("--output", type=Path, required=True)
    common.add_argument("--timeout", type=float, default=180)
    common.add_argument("--max-output-tokens", type=int, default=2048)
    common.add_argument("--reasoning-effort")

    generate = subparsers.add_parser("generate", parents=[common])
    generate.add_argument("--short-rule", type=Path, required=True)
    generate.add_argument("--full-rule", type=Path, required=True)
    generate.add_argument("--repetitions", type=int, default=1)
    generate.add_argument("--seed", type=int, default=17)
    generate.add_argument("--temperature", type=float, default=0.0,
                          help="chat providers only; use >0 with --repetitions>1")
    generate.add_argument("--arms", default=",".join(DEFAULT_ARMS),
                          help="comma list from none,short,full,control")
    generate.add_argument("--resume", action="store_true")

    grade = subparsers.add_parser("grade", parents=[common])
    grade.add_argument("--input", type=Path, required=True)
    grade.add_argument("--seed", type=int, default=29)
    grade.add_argument("--resume", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "generate":
        report = run_generation(
            cases_path=args.cases, short_rule_path=args.short_rule,
            full_rule_path=args.full_rule, endpoint=args.endpoint,
            provider=args.provider, auth_env_var=args.auth_env_var,
            model=args.model, output=args.output,
            repetitions=args.repetitions, seed=args.seed, timeout=args.timeout,
            max_output_tokens=args.max_output_tokens, resume=args.resume,
            reasoning_effort=args.reasoning_effort,
            arms=tuple(a for a in args.arms.split(",") if a),
            temperature=args.temperature,
        )
    else:
        report = run_grading(
            cases_path=args.cases, input_path=args.input, endpoint=args.endpoint,
            provider=args.provider, auth_env_var=args.auth_env_var,
            model=args.model, output=args.output,
            timeout=args.timeout, max_output_tokens=args.max_output_tokens,
            seed=args.seed, reasoning_effort=args.reasoning_effort,
            resume=args.resume,
        )
    print(json.dumps({"status": report["status"], "aggregate": report["aggregate"]}, indent=2))
    return 0 if report["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())

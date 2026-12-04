#!/usr/bin/env python3
"""Measure the Stop hook's 'own decision question' filter on questions written by large models.

1. Extract the closing-list questions from completed benchmark replies (arms short/full only).
2. Label each as `decision` (the assistant asking permission or choosing for itself, e.g. "Should I ...?")
   or `operator-question` (a question the person prompting should be asking about their goal, constraints,
   risks or context) using an OpenAI-compatible labeller model.
3. Write a file in the format tools/qrule_replay.py reads. The labels are one model's judgement: spot-check them.

Usage: label_closing_questions.py LABELLED_OUT.json ENDPOINT AUTH_ENV_VAR MODEL REPORT.json [REPORT.json ...]
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
from urllib import request

TITLE = re.compile(r"^[ \t>*_#-]*(questions i checked[^\n]*|questions you should be asking[^\n]*)$", re.I | re.M)
PROMPT = """Label each numbered question from the end of an AI assistant's reply.
decision = the assistant asks the person for permission, a choice, or a go-ahead on its OWN next step
  (e.g. "Should I proceed?", "Do you want me to...?", "A or B?").
operator-question = a question the person prompting should be asking about their own goal, constraints, risks,
  dependencies or context, which the assistant raises on their behalf.
Return only a JSON list of strings, one label per question, in order.

{items}"""


def closing_questions(reply: str) -> list[str]:
    matches = list(TITLE.finditer(reply))
    if not matches:
        return []
    tail = reply[matches[-1].end():]
    items = [re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip(" *_") for line in tail.splitlines()]
    return [item for item in items if item.endswith("?")]


def ask(endpoint: str, key: str, model: str, questions: list[str]) -> list[str]:
    body = json.dumps({"model": model, "temperature": 0, "max_tokens": 1500, "messages": [{
        "role": "user", "content": PROMPT.format(
            items="\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1)))}]}).encode()
    req = request.Request(endpoint.rstrip("/") + "/chat/completions", body, {
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with request.urlopen(req, timeout=240) as response:
        text = json.load(response)["choices"][0]["message"]["content"]
    labels = json.loads(re.search(r"\[.*\]", text, re.S).group(0))
    if len(labels) != len(questions) or any(label not in ("decision", "operator-question") for label in labels):
        raise ValueError("labeller returned a malformed label list")
    return labels


def main(argv: list[str]) -> int:
    if len(argv) < 6:
        sys.exit(__doc__)
    out, endpoint, env_var, model, reports = Path(argv[1]), argv[2], argv[3], argv[4], argv[5:]
    key = os.environ[env_var]
    rows = []
    for report in reports:
        data = json.loads(Path(report).read_text())
        for row in data["rows"]:
            if row.get("status") == "ok" and row["arm"] in ("short", "full"):
                rows += [{"source_model": data["metadata"]["model"], "arm": row["arm"], "question": q}
                         for q in closing_questions(row["reply"])]
    seen, unique = set(), []
    for row in rows:
        if row["question"] not in seen:
            seen.add(row["question"])
            unique.append(row)
    for start in range(0, len(unique), 25):
        batch = unique[start:start + 25]
        for row, label in zip(batch, ask(endpoint, key, model, [r["question"] for r in batch])):
            row["gold_label"] = label
            row["labeller"] = model
    out.write_text(json.dumps(unique, indent=1, sort_keys=True) + "\n")
    print(f"{len(unique)} unique questions from {len(rows)} extracted; wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

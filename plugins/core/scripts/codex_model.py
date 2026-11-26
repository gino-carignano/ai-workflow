#!/usr/bin/env python3
"""Codex model for a review or a fix, from the diff it works on.

Usage: <diff> | codex_model.py <repo>

Prints {"model": ..., "reasons": [...]}. The deep model goes to diffs that touch a path of the
repository's gate.sensitive rules whose reason is listed in codex.deepWhen, or whose changed lines
match codex.deepPatterns; everything else gets the standard model. Without codex.models in
ai-workflow.json the model is null and Codex uses its own default.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aiw_config  # noqa: E402
import merge_gate  # noqa: E402

FILE_HEADER = re.compile(r"^diff --git a/(.*) b/(.*)$")


def changed_files(diff_text):
    files = []
    for line in diff_text.splitlines():
        match = FILE_HEADER.match(line)
        if match:
            files.append(match.group(2))
    return files


def changed_lines(diff_text):
    return [
        line[1:] for line in diff_text.splitlines()
        if line[:1] in "+-" and not line.startswith(("+++", "---"))
    ]


def pick(diff_text, codex, sensitive_rules):
    models = codex.get("models")
    if not models:
        return None, []
    files = [{"path": p, "additions": 0, "deletions": 0} for p in changed_files(diff_text)]
    deep_when = set(codex.get("deepWhen", []))
    reasons = [hit["reason"] for hit in merge_gate.sensitive_hits(files, sensitive_rules) if hit["reason"] in deep_when]
    lines = "\n".join(changed_lines(diff_text))
    reasons += [pattern for pattern in codex.get("deepPatterns", []) if re.search(pattern, lines)]
    return (models["deep"], reasons) if reasons else (models["standard"], [])


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    config = aiw_config.load()
    gate = merge_gate.gate_config(config, argv[0])
    model, reasons = pick(sys.stdin.read(), config.get("codex", {}), gate.get("sensitive", []))
    print(json.dumps({"model": model, "reasons": reasons}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])

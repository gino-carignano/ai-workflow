#!/usr/bin/env python3
"""Complexity of a change, and the Claude and Codex models that fit it.

Usage:
  <diff> | complexity.py <repo>          a review or a fix, from the diff it works on
  complexity.py <repo> --paths <path>...  a task brief, from the files it plans to change

Prints {"level": "standard" | "deep", "reasons": [...], "models": {"claude": ..., "codex": ...}}.
A change is deep when it touches a path of the repository's gate.sensitive rules whose reason is
listed in complexity.deepWhen, or its changed lines match complexity.deepPatterns. Each tool's
model comes from models.<tool>.standard or .deep; a tool without models gets null and keeps its
own default. The older codex.deepWhen, codex.deepPatterns and codex.models are still read.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aiw_config  # noqa: E402
import merge_gate  # noqa: E402

FILE_HEADER = re.compile(r"^diff --git a/(.*) b/(.*)$")
TOOLS = ("claude", "codex")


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


def _criteria(config):
    legacy = config.get("codex", {})
    criteria = config.get("complexity", {})
    return (
        set(criteria.get("deepWhen", legacy.get("deepWhen", []))),
        criteria.get("deepPatterns", legacy.get("deepPatterns", [])),
    )


def _tiers(config, tool):
    tiers = config.get("models", {}).get(tool)
    if tiers is None and tool == "codex":
        tiers = config.get("codex", {}).get("models")
    return tiers


def _result(paths, lines, config, sensitive_rules):
    deep_when, deep_patterns = _criteria(config)
    files = [{"path": p, "additions": 0, "deletions": 0} for p in paths]
    reasons = [hit["reason"] for hit in merge_gate.sensitive_hits(files, sensitive_rules) if hit["reason"] in deep_when]
    text = "\n".join(lines)
    reasons += [pattern for pattern in deep_patterns if re.search(pattern, text)]
    level = "deep" if reasons else "standard"
    models = {}
    for tool in TOOLS:
        tiers = _tiers(config, tool)
        models[tool] = tiers[level] if tiers else None
    return {"level": level, "reasons": reasons, "models": models}


def classify_diff(diff_text, config, sensitive_rules):
    return _result(changed_files(diff_text), changed_lines(diff_text), config, sensitive_rules)


def classify_paths(paths, config, sensitive_rules):
    return _result(paths, [], config, sensitive_rules)


def main(argv):
    if not argv or (len(argv) > 1 and argv[1] != "--paths"):
        raise SystemExit(__doc__)
    config = aiw_config.load()
    sensitive = merge_gate.gate_config(config, argv[0]).get("sensitive", [])
    if len(argv) > 1:
        result = classify_paths(argv[2:], config, sensitive)
    else:
        result = classify_diff(sys.stdin.read(), config, sensitive)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])

#!/usr/bin/env python3
"""Merge gate helper for pr-review: sensitive paths, verdict labels and the commit status.

Usage (from any folder of the project):
  merge_gate.py check <repo> <pr>                      sensitive paths, dependencies and size of the PR, as JSON
  merge_gate.py show <repo> <pr>                       current verdict (label and status on the head commit)
  merge_gate.py publish <repo> <pr> <sha> <verdict> <description>
  merge_gate.py clear <repo> <pr>                      remove the verdict label
<verdict> is ready, human or changes.
"""
import fnmatch
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aiw_config  # noqa: E402

STATES = {"ready": "success", "human": "pending", "changes": "failure"}
COLORS = {"ready": "1a7f37", "human": "d4a72c", "changes": "cf222e"}
DEPENDENCY_FILES = (
    "package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json",
    "requirements.txt", "poetry.lock", "uv.lock", "go.mod", "go.sum", "Cargo.toml", "Cargo.lock",
)
# The size limit measures production code: lockfiles, snapshots, tests, docs and specs grow with a change
# without making a single review miss more of it.
NOT_COUNTED = (
    "*.lock", "*-lock.yaml", "*-lock.json", "*.snap", "*.min.js", "*.svg",
    "*.md", "*.spec.*", "*.test.*", "test/*", "tests/*", "__tests__/*", "docs/*", "openspec/*",
)


def gh(*args, input_text=None):
    out = subprocess.run(["gh", *args], capture_output=True, text=True, input=input_text)
    if out.returncode != 0:
        raise SystemExit(f"gh {' '.join(args)} failed: {out.stderr.strip()}")
    return out.stdout


def gate_config(config, repo):
    gate = dict(config.get("gate", {}))
    gate.update(config["repos"].get(repo, {}).get("gate", {}))
    return gate


def pr_info(owner, repo, pr):
    raw = gh("pr", "view", str(pr), "-R", f"{owner}/{repo}", "--json",
             "headRefOid,author,files,labels,baseRefName,mergeable")
    return json.loads(raw)


def matches(path, patterns):
    # fnmatch's "*" also crosses "/", so "src/db/migrations/*" covers nested folders.
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(Path(path).name, p) for p in patterns)


def sensitive_hits(files, rules):
    hits = []
    for rule in rules:
        hit = [f["path"] for f in files if matches(f["path"], rule["paths"])]
        if hit:
            hits.append({"reason": rule["reason"], "files": hit})
    return hits


def production_lines(files, extra_not_counted):
    excluded = NOT_COUNTED + tuple(extra_not_counted)
    return sum(f["additions"] + f["deletions"] for f in files if not matches(f["path"], excluded))


def evidence_files(files, patterns):
    return [f["path"] for f in files if matches(f["path"], patterns)]


def base_allowed(base, bases, open_pr_heads):
    # A stacked pull request targets the branch of the open pull request it builds on.
    return not bases or base in bases or base in open_pr_heads


def open_pr_heads(owner, repo):
    raw = gh("pr", "list", "-R", f"{owner}/{repo}", "--state", "open", "--limit", "200", "--json", "headRefName")
    return [p["headRefName"] for p in json.loads(raw)]


def check(config, owner, repo, pr):
    gate = gate_config(config, repo)
    info = pr_info(owner, repo, pr)
    files = info["files"]
    sensitive = sensitive_hits(files, gate.get("sensitive", []))
    dependencies = [f["path"] for f in files if Path(f["path"]).name in DEPENDENCY_FILES]
    lines = production_lines(files, gate.get("notCounted", []))
    evidence = gate.get("evidence", {})
    triggering = evidence_files(files, evidence.get("when", []))
    bases = gate.get("baseBranches", [])
    result = {
        "headRefOid": info["headRefOid"],
        "author": info["author"]["login"],
        "baseRefName": info["baseRefName"],
        "baseAllowed": base_allowed(info["baseRefName"], bases, [] if info["baseRefName"] in bases else open_pr_heads(owner, repo)),
        "stacked": bool(bases) and info["baseRefName"] not in bases,
        "mergeable": info["mergeable"],
        "sensitive": sensitive,
        "dependencies": dependencies,
        "changedLines": lines,
        "maxLines": gate.get("maxLines", 800),
        "tooLarge": lines > gate.get("maxLines", 800),
        "evidenceNeeded": bool(evidence.get("skill")) and bool(triggering),
        "evidenceFiles": triggering,
        "verify": gate.get("verify", []),
        "evidence": evidence,
        "approve": gate.get("approve", "label"),
    }
    print(json.dumps(result, ensure_ascii=False, indent=1))


def labels_of(gate):
    labels = gate.get("labels", {})
    return {
        "ready": labels.get("ready", "ia: listo para merge"),
        "human": labels.get("human", "ia: revisión humana"),
        "changes": labels.get("changes", "ia: cambios pedidos"),
    }


def remove_labels(owner, repo, pr, current, names):
    for name in names:
        if name in current:
            gh("pr", "edit", str(pr), "-R", f"{owner}/{repo}", "--remove-label", name)


def publish(config, owner, repo, pr, sha, verdict, description):
    if verdict not in STATES:
        raise SystemExit(f"verdict must be one of {', '.join(STATES)}")
    gate = gate_config(config, repo)
    info = pr_info(owner, repo, pr)
    if info["headRefOid"] != sha:
        raise SystemExit(f"head moved to {info['headRefOid']}: review that commit before publishing a verdict")
    labels = labels_of(gate)
    current = [label["name"] for label in info["labels"]]
    remove_labels(owner, repo, pr, current, [n for k, n in labels.items() if k != verdict])
    gh("label", "create", labels[verdict], "-R", f"{owner}/{repo}", "--color", COLORS[verdict],
       "--description", "Veredicto del merge gate de la revisión con IA", "--force")
    gh("pr", "edit", str(pr), "-R", f"{owner}/{repo}", "--add-label", labels[verdict])
    payload = {
        "state": STATES[verdict],
        "context": gate.get("statusContext", "ai/merge-gate"),
        # GitHub truncates status descriptions at 140 characters.
        "description": description[:140],
    }
    gh("api", f"repos/{owner}/{repo}/statuses/{sha}", "--method", "POST", "--input", "-",
       input_text=json.dumps(payload))
    print(json.dumps({"label": labels[verdict], **payload}, ensure_ascii=False))


def show(config, owner, repo, pr):
    gate = gate_config(config, repo)
    info = pr_info(owner, repo, pr)
    context = gate.get("statusContext", "ai/merge-gate")
    statuses = json.loads(gh("api", f"repos/{owner}/{repo}/commits/{info['headRefOid']}/statuses"))
    latest = next((s for s in statuses if s["context"] == context), None)
    labels = set(labels_of(gate).values())
    print(json.dumps({
        "headRefOid": info["headRefOid"],
        "labels": [l["name"] for l in info["labels"] if l["name"] in labels],
        "status": latest and {"state": latest["state"], "description": latest["description"],
                              "created_at": latest["created_at"]},
    }, ensure_ascii=False, indent=1))


def clear(config, owner, repo, pr):
    gate = gate_config(config, repo)
    info = pr_info(owner, repo, pr)
    remove_labels(owner, repo, pr, [l["name"] for l in info["labels"]], labels_of(gate).values())


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    command, repo, pr = argv[0], argv[1], argv[2]
    config = aiw_config.load()
    owner = config["github"]["owner"]
    if command == "check":
        check(config, owner, repo, pr)
    elif command == "show":
        show(config, owner, repo, pr)
    elif command == "clear":
        clear(config, owner, repo, pr)
    elif command == "publish" and len(argv) == 6:
        publish(config, owner, repo, pr, argv[3], argv[4], argv[5])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])

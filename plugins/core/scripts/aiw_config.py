#!/usr/bin/env python3
import json
import re
import subprocess
import sys
from pathlib import Path

# The first name is the current one. Older names stay readable so a rename never breaks a project mid-migration.
FILE_NAMES = ("ai-workflow.json",)


def find(start=None):
    folder = Path(start or Path.cwd()).resolve()
    for candidate in (folder, *folder.parents):
        for name in FILE_NAMES:
            path = candidate / name
            if path.is_file():
                return path
    return None


def _git_root(start):
    out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return Path(out.stdout.strip()) if out.returncode == 0 else None


def _github_repo(root):
    out = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True, text=True)
    match = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", out.stdout.strip())
    return match.groups() if match else (None, None)


def _derived(start):
    root = _git_root(start) or Path(start).resolve()
    owner, name = _github_repo(root)
    name = name or root.name
    return root, {
        "github": {"owner": owner, "repos": [name]},
        "repos": {name: {"path": "."}},
    }


def _with_defaults(config):
    github = config.setdefault("github", {})
    repos = config.setdefault("repos", {})
    for name in github.get("repos", []):
        repos.setdefault(name, {"path": name})
    github.setdefault("repos", list(repos))
    config.setdefault("branchIssue", [{"pattern": r"^(\d+)-"}])
    config.setdefault("briefs", ".tasks")
    return config


def load(start=None):
    start = start or Path.cwd()
    path = find(start)
    if path:
        config = json.loads(path.read_text(encoding="utf-8"))
        root, source = path.parent, str(path)
    else:
        root, config = _derived(start)
        source = "derived from the git remote (no ai-workflow.json found)"
    config = _with_defaults(config)
    config["root"] = str(root)
    config["source"] = source
    return config


def issue_of_branch(config, repo, branch):
    for rule in config["branchIssue"]:
        match = re.match(rule["pattern"], branch)
        if match:
            return rule.get("repo", repo), int(match.group(1))
    return None


def main(argv):
    if argv[:1] == ["path"]:
        path = find()
        if path:
            print(path)
        return
    print(json.dumps(load(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])

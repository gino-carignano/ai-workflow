#!/usr/bin/env python3
"""Plan and apply what a project is missing from the ai-workflow standard, one approved action at a time.

Usage:
  bootstrap.py plan [root]              prints {"kind", "actions": [...], "skipped": [...]}
  bootstrap.py apply <root> <id>...     applies only those actions, prints their results

Idempotent: every action comes from what the project lacks today, so applying a plan twice
changes nothing the second time. Existing files are never overwritten: AGENTS.md changes only
inside its managed block, JSON and TOML only gain what is missing. Each action says whether it
stays on this machine ("local") or changes a versioned file of a repository ("repo", which
means a pull request), so the user can pick, for example, only the local ones.

Action kinds: "write" (files, with a diff preview), "command" (a tool such as codegraph init) and
"agent" (tooling that depends on the project, such as ESLint or Husky: the skill does it).
"""
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
TEMPLATES = SCRIPTS.parent / "templates"
DOC_TARGETS = {
    "architecture": "docs/architecture.md",
    "conventions": "docs/conventions.md",
    "testing": "docs/testing.md",
    "decisions": "docs/decisions/README.md",
    "glossary": "docs/glossary.md",
    "functional": "docs/functional/README.md",
}
DOC_LABELS = {
    "architecture": "Architecture",
    "conventions": "Conventions",
    "testing": "Testing strategy",
    "decisions": "Decisions",
    "glossary": "Glossary",
    "functional": "Functional docs",
    "codeReview": "Code review criteria",
}
VERIFY_SCRIPTS = ("lint", "typecheck", "format:check", "test", "build")
BLOCK_NOTE = ("<!-- Managed by the ai-workflow bootstrap skill from what this project has; run it again after "
              "adding docs. Edits inside the block are overwritten: write project rules outside it. -->")
# Applied in this order, so the AGENTS.md block is built last and lists the docs this run created.
PHASES = ("command", "write", "agents")


def scope_of(rel):
    return os.path.normpath(rel)


def git_toplevel(path):
    for folder in (path, *path.parents):
        if (folder / ".git").exists():
            return folder
    return None


def group_of(path):
    """local: the change stays on this machine; repo: it changes a versioned file of a repository."""
    path = path.resolve()
    top = git_toplevel(path)
    if top is None:
        return "local"
    rel = path.relative_to(top).as_posix()
    if rel == ".git" or rel.startswith(".git/"):
        return "local"
    ignored = subprocess.run(["git", "-C", str(top), "check-ignore", "-q", rel], capture_output=True).returncode == 0
    return "local" if ignored else "repo"


def diff(path, old, new, root):
    name = path.relative_to(root).as_posix()
    lines = difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                 "/dev/null" if old == "" and not path.exists() else f"a/{name}", f"b/{name}")
    return "".join(lines)


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_action(root, action_id, title, path, new, repo=None):
    old = read(path)
    if old == new:
        return None
    return {"id": action_id, "kind": "write", "group": group_of(path), "repo": repo, "title": title,
            "files": [path.relative_to(root).as_posix()], "preview": diff(path, old, new, root),
            "_writes": [(str(path), new)]}


def command_action(root, action_id, title, argv, cwd, group, repo=None, then=None):
    return {"id": action_id, "kind": "command", "group": group, "repo": repo, "title": title,
            "command": argv, "cwd": Path(cwd).relative_to(root).as_posix() or ".", "_cwd": str(cwd), "_then": then or []}


def agent_action(action_id, title, path, repo):
    return {"id": action_id, "kind": "agent", "group": group_of(path / "package.json"), "repo": repo, "title": title}


# --- AGENTS.md block -------------------------------------------------------------------------------

def repo_lines(facts):
    lines = []
    if facts.get("stack"):
        lines.append("- Stack: " + ", ".join(f"{k} {v}".strip() for k, v in facts["stack"].items()) + ".")
    specs = facts.get("specs", {})
    if specs.get("openspec"):
        lines.append("- Specs: OpenSpec, in `openspec/`.")
    elif specs.get("speckit"):
        lines.append("- Specs: Spec Kit, in `.specify/` and `specs/`.")
    docs = [(DOC_LABELS[role], entry["path"]) for role, entry in facts.get("docs", {}).items() if entry.get("path")]
    if docs:
        lines.append("- Docs:")
        lines += [f"  - {label}: `{path}`" for label, path in docs]
    if "next" in facts.get("stack", {}):
        lines.append("- Next.js: read the version-matched guide in `node_modules/next/dist/docs/` before writing Next.js code.")
    return lines


def block_for(facts, scope):
    if scope == "." and facts["kind"] == "workspace":
        lines = ["## Project map", "",
                 "- Settings for the ai-workflow skills: `ai-workflow.json`, at this root.",
                 "- Repositories (run their commands from inside each one):"]
        for name, repo in sorted(facts["repos"].items(), key=lambda item: item[1]["path"]):
            stack = ", ".join(repo.get("stack", {})) or "no stack detected"
            rules = f" Rules: `{repo['path']}/AGENTS.md`." if (Path(facts["root"]) / repo["path"] / "AGENTS.md").exists() else ""
            lines.append(f"  - `{repo['path']}/`: {name}, {stack}.{rules}")
        lines += [f"- Functional docs: `{wiki['path']}/`, the GitHub wiki of {wiki['of']}." for wiki in facts["wikis"]]
    else:
        repo = next(r for r in facts["repos"].values() if scope_of(r["path"]) == scope)
        lines = ["## Project map", ""] + (repo_lines(repo) or ["- Nothing to map yet."])
    return "\n".join([audit.BLOCK_START, BLOCK_NOTE, *lines, audit.BLOCK_END]) + "\n"


def with_block(text, block):
    if audit.BLOCK_START in text and audit.BLOCK_END in text:
        before = text[:text.index(audit.BLOCK_START)]
        after = text[text.index(audit.BLOCK_END) + len(audit.BLOCK_END):]
        return before + block.rstrip("\n") + after
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block


def agents_text(facts, scope, name):
    path = Path(facts["root"]) / scope / "AGENTS.md"
    current = read(path) or Template((TEMPLATES / "AGENTS.md").read_text()).substitute(name=name)
    return path, with_block(current, block_for(facts, scope))


def agents_action(root, facts, scope, name):
    path, new = agents_text(facts, scope, name)
    action = write_action(root, f"agents-block:{scope}", "AGENTS.md: project map in the ai-workflow block", path, new,
                          None if scope == "." else name)
    if action:
        action["kind"] = "agents"
    return action


# --- ai-workflow.json ------------------------------------------------------------------------------

def verify_commands(repo):
    manager = repo.get("packageManager")
    if not manager:
        return []
    install = "npm ci" if manager == "npm" else f"{manager} install --frozen-lockfile"
    run = "npm run " if manager == "npm" else f"{manager} "
    return [install] + [run + s for s in VERIFY_SCRIPTS if s in repo.get("scripts", [])]


def build_config(facts):
    repos = {name: r for name, r in facts["repos"].items() if r.get("github")}
    owners = sorted({r["github"]["owner"] for r in repos.values()})
    if len(owners) != 1 or len(repos) != len(facts["repos"]):
        return None
    config = {"github": {"owner": owners[0], "repos": []}, "briefs": ".tasks", "repos": {}}
    for repo in sorted(repos.values(), key=lambda r: r["github"]["repo"]):
        name = repo["github"]["repo"]
        entry = {"path": repo["path"]}
        if repo["docs"]["codeReview"]["path"]:
            entry["reviewCriteria"] = [repo["docs"]["codeReview"]["path"]]
        verify = verify_commands(repo)
        if verify:
            entry["gate"] = {"verify": verify}
        config["github"]["repos"].append(name)
        config["repos"][name] = entry
    return config


# --- Codegraph MCP servers -------------------------------------------------------------------------

def server_name(facts, repo):
    return "codegraph" if facts["kind"] != "workspace" else f"codegraph-{os.path.basename(scope_of(repo['path']))}"


def server_args(facts, repo):
    return ["serve", "--mcp"] + ([] if facts["kind"] != "workspace" else ["-p", f"./{scope_of(repo['path'])}"])


def mcp_actions(root, facts, indexed):
    servers = facts["codegraphServers"]
    missing_json = [r for r in indexed if ".mcp.json" not in servers.get(scope_of(r["path"]), [])]
    missing_toml = [r for r in indexed if ".codex/config.toml" not in servers.get(scope_of(r["path"]), [])]
    actions = []
    if missing_json:
        path = root / ".mcp.json"
        current = json.loads(read(path) or "{}")
        current.setdefault("mcpServers", {})
        for repo in missing_json:
            current["mcpServers"].setdefault(server_name(facts, repo),
                                             {"type": "stdio", "command": "codegraph", "args": server_args(facts, repo)})
        actions.append(write_action(root, "mcp", "Codegraph MCP server for Claude Code (.mcp.json)", path,
                                    json.dumps(current, indent=2, ensure_ascii=False) + "\n"))
    if missing_toml:
        path = root / ".codex" / "config.toml"
        text = read(path)
        for repo in missing_toml:
            name = server_name(facts, repo)
            if f"[mcp_servers.{name}]" in text:
                continue
            args = ", ".join(json.dumps(a) for a in server_args(facts, repo))
            text = (text.rstrip("\n") + "\n\n" if text.strip() else "") + \
                f'[mcp_servers.{name}]\ncommand = "codegraph"\nargs = [{args}]\n'
        actions.append(write_action(root, "codex-mcp", "Codegraph MCP server for Codex (.codex/config.toml)", path, text))
    return [a for a in actions if a]


def exclude_write(path):
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "--git-path", "info/exclude"],
                            check=True, capture_output=True, text=True)
    exclude = path / result.stdout.strip()
    text = read(exclude)
    if re.search(r"^/?\.codegraph/?$", text, re.M):
        return None
    return str(exclude), (text.rstrip("\n") + "\n" if text.strip() else "") + ".codegraph/\n"


# --- Plan ------------------------------------------------------------------------------------------

def repo_actions(root, facts, name, repo, skipped):
    path = (root / repo["path"]).resolve()
    scope = scope_of(repo["path"])
    label = None if facts["kind"] != "workspace" else name
    actions = []

    codegraph = repo["codegraph"]
    if not codegraph["index"]:
        if repo["hasCode"]:
            then = [exclude_write(path)] if repo["git"] else []
            actions.append(command_action(root, f"codegraph:{scope}", "Codegraph index (codegraph init), kept out of git",
                                          ["codegraph", "init", "-y", str(path)], root, "local", label,
                                          [w for w in then if w]))
        else:
            skipped.append({"id": f"codegraph:{scope}", "reason": "no code to index yet"})
    elif repo["git"] and not codegraph.get("excludedFromGit"):
        file, text = exclude_write(path)
        actions.append({"id": f"exclude-codegraph:{scope}", "kind": "write", "group": "local", "repo": label,
                        "title": "Keep .codegraph/ out of git (.git/info/exclude)", "files": [file],
                        "preview": diff(Path(file), read(Path(file)), text, root) if Path(file).is_relative_to(root) else "",
                        "_writes": [(file, text)]})

    specs = repo["specs"]
    if specs["speckit"] and not specs["openspec"]:
        skipped.append({"id": f"openspec:{scope}", "reason": "Spec Kit is already set up; a second spec framework would compete with it"})
    elif not specs["openspec"]:
        actions.append(command_action(root, f"openspec:{scope}", "OpenSpec (openspec init, for Claude Code and Codex)",
                                      ["openspec", "init", "--tools", "claude,codex", "--no-animation", str(path)],
                                      root, group_of(path / "openspec"), label))

    for role, target in DOC_TARGETS.items():
        if not repo["docs"][role]["path"]:
            template = (TEMPLATES / target).read_text()
            action = write_action(root, f"docs:{scope}:{role}", f"Doc template: {DOC_LABELS[role].lower()}",
                                  path / target, template, label)
            if action:
                actions.append(action)

    if repo.get("nextAgentRules") == "needs the agents-md codemod" and not repo["agents"].get("nextRules"):
        actions.append(command_action(root, f"next-agents-md:{scope}",
                                      "Next.js version-matched docs and agent rules (npx @next/codemod agents-md)",
                                      ["npx", "--yes", "@next/codemod@canary", "agents-md"], path, group_of(path / "AGENTS.md"), label))
    if "nest" in repo["stack"]:
        skipped.append({"id": f"stack-skill:{scope}", "reason": "NestJS detected: there is no vetted NestJS skill to install"})

    if repo["packageJson"]:
        tools = repo["tooling"]
        wanted = [
            ("eslint", not tools["eslint"], "ESLint"),
            ("sonarjs", not tools["sonarjs"], "eslint-plugin-sonarjs (Sonar's rules in ESLint)"),
            ("prettier", not tools["prettier"], "Prettier"),
            ("husky", tools["husky"] is None, "Husky with lint-staged and commitlint"),
            ("tests", not repo["tests"]["runners"] or not repo["tests"]["script"], "A test runner and a test script"),
            ("ci", not tools["ci"]["files"], "CI: lint, typecheck, tests, build and dependency audit"),
            ("secret-scan", not repo["security"]["secretScan"], "Secret scanning (gitleaks)"),
            ("dependency-audit", tools["ci"]["files"] and not repo["security"]["dependencyAuditInCi"], "Dependency audit in CI"),
        ]
        actions += [agent_action(f"{key}:{scope}", title, path, label) for key, missing, title in wanted if missing]

    if repo["git"]:
        security = repo["security"]
        if not security["dependabot"] and not security["renovate"]:
            ecosystems = (["npm"] if repo["packageJson"] else []) + (["github-actions"] if repo["tooling"]["ci"]["files"] else [])
            if ecosystems:
                updates = "".join(f'  - package-ecosystem: "{e}"\n    directory: "/"\n    schedule:\n      interval: "weekly"\n'
                                  for e in ecosystems)
                action = write_action(root, f"dependabot:{scope}", "Dependabot for dependency updates",
                                      path / ".github" / "dependabot.yml", f"version: 2\nupdates:\n{updates}", label)
                actions.append(action)
        if security["envIgnored"] is False:
            gitignore = path / ".gitignore"
            text = read(gitignore)
            new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + ".env\n.env.*\n!.env.example\n"
            actions.append(write_action(root, f"gitignore-env:{scope}", "Keep .env files out of git", gitignore, new, label))
    return [a for a in actions if a]


def project_files(root, facts, scope, name, agents_facts):
    actions = []
    if not agents_facts["claudeMd"]:
        actions.append(write_action(root, f"claude-md:{scope}", "CLAUDE.md that loads AGENTS.md",
                                    root / scope / "CLAUDE.md", "@AGENTS.md\n", None if scope == "." else name))
    actions.append(agents_action(root, facts, scope, name))
    return [a for a in actions if a]


def plan(root):
    root = Path(root).resolve()
    facts = audit.collect(root)
    actions, skipped = [], []

    security = facts["externalSkills"]["security"]
    if security["option"] != "off" and not security["installed"]:
        actions.append(command_action(root, "security-skill", "Cloudflare's security-audit skill (external-skills.sh)",
                                      [str(SCRIPTS / "external-skills.sh"), "ensure", "security"], root, "local"))

    if not facts["config"]:
        config = build_config(facts)
        if config:
            actions.append(write_action(root, "config", "ai-workflow.json from the git remotes and package scripts",
                                        root / "ai-workflow.json", json.dumps(config, indent=2, ensure_ascii=False) + "\n"))
        else:
            missing = [r["path"] for r in facts["repos"].values() if not r.get("github")]
            owners = {r["github"]["owner"] for r in facts["repos"].values() if r.get("github")}
            affected = [r["path"] for r in facts["repos"].values() if r.get("github")] if len(owners) > 1 else []
            reasons = (["no GitHub remote: " + ", ".join(missing)] if missing else []) + \
                (["different GitHub owners: " + ", ".join(affected)] if affected else [])
            skipped.append({"id": "config", "reason": "; ".join(reasons)})

    repos = [(name, r) for name, r in facts["repos"].items() if not r.get("missing")]
    for name, repo in repos:
        actions += repo_actions(root, facts, name, repo, skipped)

    indexed = [r for _, r in repos if r["codegraph"]["index"] or r["hasCode"]]
    actions += mcp_actions(root, facts, indexed)

    if facts["kind"] == "workspace":
        actions += project_files(root, facts, ".", root.name, facts["rootAgents"])
        for name, repo in repos:
            actions += project_files(root, facts, scope_of(repo["path"]), name, repo["agents"])
    else:
        name, repo = repos[0]
        actions += project_files(root, facts, ".", name, repo["agents"])

    actions.sort(key=lambda a: a["group"] != "local")
    return {"root": str(root), "kind": facts["kind"], "actions": actions, "skipped": skipped}


# --- Apply -----------------------------------------------------------------------------------------

def write_files(writes):
    for file, text in writes:
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        Path(file).write_text(text, encoding="utf-8")


def run_command(action):
    try:
        out = subprocess.run(action["command"], cwd=action["_cwd"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if out.returncode != 0:
            return {"id": action["id"], "status": "failed", "detail": (out.stderr or out.stdout).strip()[-500:]}
        write_files(action["_then"])
    except OSError as error:
        return {"id": action["id"], "status": "failed", "detail": str(error)}
    return {"id": action["id"], "status": "done"}


def apply(root, chosen):
    root = Path(root).resolve()
    current = plan(root)
    by_id = {a["id"]: a for a in current["actions"]}
    unknown = [i for i in chosen if i not in by_id]
    if unknown:
        raise ValueError(f"not in the current plan: {', '.join(unknown)}")
    results = []
    for action in (by_id[i] for i in chosen if by_id[i]["kind"] == "agent"):
        results.append({"id": action["id"], "status": "agent"})
    for phase in PHASES:
        for action in (by_id[i] for i in chosen if by_id[i]["kind"] == phase):
            if phase == "command":
                results.append(run_command(action))
            elif phase == "write":
                write_files(action["_writes"])
                results.append({"id": action["id"], "status": "done"})
            else:
                scope = action["id"].split(":", 1)[1]
                facts = audit.collect(root)
                name = action["repo"] or (root.name if facts["kind"] == "workspace" else next(iter(facts["repos"])))
                write_files([tuple(map(str, agents_text(facts, scope, name)))])
                results.append({"id": action["id"], "status": "done"})
    return results


def public(action):
    return {k: v for k, v in action.items() if not k.startswith("_")}


def main(argv):
    if not argv or argv[0] not in ("plan", "apply") or (argv[0] == "apply" and len(argv) < 3):
        print(__doc__.strip().splitlines()[2:4], file=sys.stderr)
        return 2
    if argv[0] == "plan":
        result = plan(argv[1] if len(argv) > 1 else Path.cwd())
        result["actions"] = [public(a) for a in result["actions"]]
    else:
        try:
            result = apply(argv[1], [i for arg in argv[2:] for i in re.split(r"[,\s]+", arg) if i])
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

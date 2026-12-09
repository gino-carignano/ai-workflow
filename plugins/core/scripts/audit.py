#!/usr/bin/env python3
"""Facts for the audit and bootstrap skills: what a repository or a workspace of repositories
already has (stack, tooling, docs by role, spec framework, Codegraph, security). Reads only.

Usage: audit.py [root]      prints JSON

A workspace is a folder whose ai-workflow.json lists repositories in subfolders, or a folder
that is not a git repository and holds some. Judgment (is AGENTS.md short, does each rule have
one source) is the skill's: this script only gathers what can be checked mechanically.
"""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aiw_config  # noqa: E402

BLOCK_START = "<!-- ai-workflow:start -->"
BLOCK_END = "<!-- ai-workflow:end -->"
NEXT_BLOCK = "<!-- BEGIN:nextjs-agent-rules -->"
# From 16.3 on, `next dev` writes its own agent rules into AGENTS.md; older versions need a codemod.
NEXT_AGENT_RULES_SINCE = (16, 3)
# Commits a day newer than the index: the MCP server syncs small changes on its own.
STALE_AFTER = 86400
SKIP_DIRS = {".git", "node_modules", "dist", "build", ".next", "coverage", ".venv", "venv", ".codegraph", ".worktrees"}

LOCKFILES = (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("package-lock.json", "npm"), ("bun.lockb", "bun"))

# Exact file names: a looser glob takes an endpoint's doc (docs/modulo-testing/testing-x.md) for a strategy.
DOC_ROLES = {
    "architecture": ["ARCHITECTURE.md", "docs/**/architecture.md", "docs/**/arquitectura.md"],
    "conventions": ["CONVENTIONS.md", "docs/**/conventions.md", "docs/**/convenciones.md"],
    "testing": ["TESTING.md", "docs/**/testing.md", "docs/**/test-strategy.md", "docs/**/testing-strategy.md",
                "docs/**/estrategia-de-testing.md"],
    "decisions": ["docs/decisions", "docs/adr", "docs/adrs", "docs/**/decisions", "docs/**/adr"],
    "glossary": ["GLOSSARY.md", "docs/**/glossary.md", "docs/**/glosario.md"],
    "functional": ["docs/functional", "docs/funcional", "docs/features", "docs/domain", "docs/modul*"],
}
REVIEW_DOCS = ["docs/**/code-review.md", "CODE_REVIEW.md"]

# Lines of an AGENTS.md that restate an always-on rule of the plugin: every teammate has the plugin,
# so a second copy in the project can only drift from it.
CORE_RULES = {
    "test-driven development": re.compile(r"red\W+green\W+refactor|test-driven|\bTDD\b|failing test (first|before)", re.I),
    "comments explain why": re.compile(r"comments? (explain|say|describe)s? (the )?why", re.I),
    "codegraph before grep": re.compile(r"codegraph.{0,80}(before|instead of) (grep|find|reading)", re.I),
    "ask before commit or push": re.compile(r"ask (first|before)[^.\n]{0,40}(commit|push)|(commit|push)[^.\n]{0,60}ask (first|before)", re.I),
    "package manager from the lockfile": re.compile(r"lockfile[^.\n]{0,60}(package manager|pnpm|yarn|npm)", re.I),
}

CI_STEPS = {
    "lint": r"\blint\b",
    "typecheck": r"typecheck|\btsc\b",
    "format": r"format:check|prettier --check",
    "test": r"\btest\b|\bjest\b|\bvitest\b|\bpytest\b",
    "e2e": r"\be2e\b|playwright",
    "build": r"\bbuild\b",
    "dependency audit": r"\baudit\b",
    "secret scan": r"gitleaks|trufflehog",
}
CODE_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".java", ".kt", ".rb", ".php", ".cs", ".rs")
TEST_FILE = re.compile(r"(\.(spec|test)\.[cm]?[jt]sx?$)|((^|/)test_[^/]+\.py$)|(_test\.(py|go)$)")
ENV_FILE = re.compile(r"(^|/)\.env(\.[^/]+)?$")
ENV_SAMPLE = re.compile(r"\.(example|sample|template|dist)$")


def run(args, cwd):
    out = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    return out.returncode, out.stdout.strip()


def is_git_root(path):
    return (path / ".git").exists()


def git_files(path):
    if is_git_root(path):
        code, out = run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], path)
        if code == 0:
            return [line for line in out.splitlines() if line]
    files = []
    for folder, dirs, names in os.walk(path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        files += [str(Path(folder, n).relative_to(path)) for n in names]
    return files


def ignored(path, rel):
    return is_git_root(path) and run(["git", "check-ignore", "-q", rel], path)[0] == 0


def read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def first_match(path, patterns):
    for pattern in patterns:
        for hit in sorted(path.glob(pattern)):
            if not any(part in SKIP_DIRS for part in hit.relative_to(path).parts):
                return hit
    return None


def package_json(path):
    try:
        return json.loads((path / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def version_tuple(text):
    numbers = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in numbers[:3]) if numbers else None


def stack(path, pkg):
    deps = {**(pkg or {}).get("dependencies", {}), **(pkg or {}).get("devDependencies", {})}
    found = {}
    if "next" in deps:
        installed = path / "node_modules" / "next" / "package.json"
        try:
            version = json.loads(installed.read_text())["version"]
        except (OSError, ValueError, KeyError):
            version = deps["next"]
        found["next"] = version
    for name, dep in (("nest", "@nestjs/core"), ("react", "react"), ("prisma", "prisma"), ("express", "express")):
        if dep in deps:
            found[name] = deps[dep]
    if (path / "pyproject.toml").exists() or (path / "requirements.txt").exists():
        found["python"] = ""
    if (path / "go.mod").exists():
        found["go"] = ""
    return found, deps


def package_manager(path):
    for lockfile, manager in LOCKFILES:
        if (path / lockfile).exists():
            return manager
    return None


def tooling(path, pkg, deps):
    eslint_config = first_match(path, ["eslint.config.*", ".eslintrc*"])
    eslint_text = read(eslint_config) if eslint_config else json.dumps((pkg or {}).get("eslintConfig", ""))
    husky = {}
    if (path / ".husky").is_dir():
        for hook in sorted((path / ".husky").iterdir()):
            if hook.is_file():
                lines = [l.strip() for l in read(hook).splitlines() if l.strip() and not l.startswith("#")]
                husky[hook.name] = lines
    ci_files = sorted(str(p.relative_to(path)) for p in path.glob(".github/workflows/*.y*ml"))
    ci_files += [name for name in (".gitlab-ci.yml", "bitbucket-pipelines.yml", "azure-pipelines.yml") if (path / name).exists()]
    ci_text = "\n".join(read(path / f) for f in ci_files)
    return {
        "eslint": bool(eslint_config) or "eslint" in deps,
        "eslintConfig": str(eslint_config.relative_to(path)) if eslint_config else None,
        "sonarjs": "eslint-plugin-sonarjs" in deps and "sonarjs" in eslint_text,
        "prettier": bool(first_match(path, [".prettierrc*", "prettier.config.*"])) or "prettier" in (pkg or {}) or "prettier" in deps,
        "husky": husky if (path / ".husky").is_dir() else None,
        "lintStaged": "lint-staged" in deps,
        "commitlint": "@commitlint/cli" in deps,
        "ci": {"files": ci_files, "steps": sorted(k for k, rx in CI_STEPS.items() if re.search(rx, ci_text))},
    }, ci_text


def tests(files, pkg, deps):
    runners = [name for name in ("jest", "vitest", "@playwright/test", "mocha", "pytest") if name in deps]
    return {"runners": runners, "files": sum(1 for f in files if TEST_FILE.search(f)),
            "script": "test" in (pkg or {}).get("scripts", {})}


def docs(path):
    found = {}
    for role, patterns in DOC_ROLES.items():
        hit = first_match(path, patterns)
        entry = {"path": str(hit.relative_to(path)) if hit else None}
        if role == "decisions" and hit and hit.is_dir():
            entry["records"] = sum(1 for f in hit.glob("*.md") if f.name.lower() != "readme.md")
        found[role] = entry
    review = first_match(path, REVIEW_DOCS)
    found["codeReview"] = {"path": str(review.relative_to(path)) if review else None}
    return found


def agents(path):
    file = path / "AGENTS.md"
    claude = path / "CLAUDE.md"
    claude_text = read(claude)
    facts = {"claudeMd": claude.exists(), "claudeImportsAgents": "@AGENTS.md" in claude_text}
    if not file.exists():
        return {"path": None, **facts}
    text = read(file)
    overlap = []
    in_block = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip() == BLOCK_START:
            in_block = True
        if not in_block:
            overlap += [{"line": number, "rule": rule} for rule, rx in CORE_RULES.items() if rx.search(line)]
        if line.strip() == BLOCK_END:
            in_block = False
    return {
        "path": "AGENTS.md",
        "bytes": len(text.encode("utf-8")),
        "lines": text.count("\n") + 1,
        "links": len(re.findall(r"\]\([^)]+\)|`[\w./-]+\.md`", text)),
        "block": BLOCK_START in text and BLOCK_END in text,
        "nextRules": NEXT_BLOCK in text,
        "coreRuleOverlap": overlap,
        **facts,
    }


def specs(path):
    openspec = path / "openspec"
    result = {"openspec": None, "speckit": None}
    if openspec.is_dir():
        config = read(openspec / "config.yaml")
        schema = re.search(r"^schema:\s*(\S+)", config, re.M)
        changes = openspec / "changes"
        result["openspec"] = {
            "specs": sum(1 for d in (openspec / "specs").glob("*") if d.is_dir()),
            "changes": sum(1 for d in changes.glob("*") if d.is_dir() and d.name != "archive"),
            "schema": schema.group(1) if schema else None,
        }
    if (path / ".specify").is_dir():
        result["speckit"] = {"specs": sum(1 for d in (path / "specs").glob("*") if d.is_dir())}
    return result


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds")


def codegraph_index(path):
    folder = path / ".codegraph"
    if not folder.is_dir():
        return {"index": False}
    db = folder / "codegraph.db"
    indexed = (db if db.exists() else folder).stat().st_mtime
    facts = {"index": True, "indexedAt": iso(indexed), "excludedFromGit": ignored(path, ".codegraph/")}
    if is_git_root(path):
        code, out = run(["git", "log", "-1", "--format=%ct"], path)
        if code == 0 and out:
            facts["lastCommitAt"] = iso(int(out))
            facts["stale"] = int(out) - indexed > STALE_AFTER
    return facts


def codegraph_servers(root):
    """Map of the folder each Codegraph MCP server indexes (relative to root, "." without -p) to the
    config files that declare it."""
    targets = {}

    def add(args, source):
        args = list(args)
        target = args[args.index("-p") + 1] if "-p" in args and args.index("-p") + 1 < len(args) else "."
        target = os.path.normpath(target)
        targets.setdefault(target, []).append(source)

    try:
        servers = json.loads((root / ".mcp.json").read_text()).get("mcpServers", {})
    except (OSError, ValueError):
        servers = {}
    for server in servers.values():
        if "codegraph" in str(server.get("command", "")):
            add(server.get("args", []), ".mcp.json")
    toml = read(root / ".codex" / "config.toml")
    for table in re.split(r"^\[", toml, flags=re.M)[1:]:
        if table.startswith("mcp_servers.") and "codegraph" in table:
            args = re.search(r"^args\s*=\s*\[(.*?)\]", table, re.M | re.S)
            add(re.findall(r'"([^"]*)"', args.group(1)) if args else [], ".codex/config.toml")
    return targets


def security(path, files, ci_text, husky):
    hooks_text = "\n".join("\n".join(v) for v in (husky or {}).values())
    tracked = run(["git", "ls-files", "--cached"], path)[1].splitlines() if is_git_root(path) else []
    return {
        "envIgnored": ignored(path, ".env") if is_git_root(path) else None,
        "trackedEnvFiles": [f for f in tracked if ENV_FILE.search(f) and not ENV_SAMPLE.search(f)],
        "dependabot": any((path / ".github" / n).exists() for n in ("dependabot.yml", "dependabot.yaml")),
        "renovate": bool(first_match(path, ["renovate.json*", ".renovaterc*", ".github/renovate.json*"])),
        "secretScan": bool(re.search(r"gitleaks|trufflehog", ci_text + hooks_text)),
        "dependencyAuditInCi": bool(re.search(CI_STEPS["dependency audit"], ci_text)),
    }


def vendored_skills(path):
    names = set()
    for folder in (".agents/skills", ".claude/skills"):
        if (path / folder).is_dir():
            names |= {p.name for p in (path / folder).iterdir() if (p / "SKILL.md").exists()}
    return sorted(names)


def github_remote(path):
    if not is_git_root(path):
        return None
    code, out = run(["git", "remote", "get-url", "origin"], path)
    match = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", out) if code == 0 else None
    return {"owner": match.group(1), "repo": match.group(2)} if match else None


def repo_facts(path):
    pkg = package_json(path)
    found_stack, deps = stack(path, pkg)
    files = git_files(path)
    tools, ci_text = tooling(path, pkg, deps)
    next_version = version_tuple(found_stack.get("next"))
    return {
        "git": is_git_root(path),
        "github": github_remote(path),
        "packageManager": package_manager(path),
        "packageJson": pkg is not None,
        "scripts": sorted((pkg or {}).get("scripts", {})),
        "stack": found_stack,
        "nextAgentRules": None if next_version is None else
        ("generated by next dev" if next_version >= NEXT_AGENT_RULES_SINCE else "needs the agents-md codemod"),
        "tooling": tools,
        "tests": tests(files, pkg, deps),
        "agents": agents(path),
        "docs": docs(path),
        "specs": specs(path),
        "codegraph": codegraph_index(path),
        "security": security(path, files, ci_text, tools["husky"]),
        "vendoredSkills": vendored_skills(path),
        "hasCode": any(f.endswith(CODE_EXTENSIONS) for f in files),
    }


def is_wiki(path):
    return path.name.endswith(".wiki") or ((github_remote(path) or {}).get("repo") or "").endswith(".wiki")


def wikis(root):
    """GitHub wiki clones next to the repositories: the project's functional docs, not code to index or lint."""
    found = [d for d in sorted(root.iterdir()) if d.is_dir() and is_git_root(d) and is_wiki(d)] if root.is_dir() else []
    return [{"path": d.name, "of": d.name[:-len(".wiki")] if d.name.endswith(".wiki") else d.name} for d in found]


def layout(root):
    """(kind, config path, {repo name: path relative to root})."""
    config_path = root / aiw_config.FILE_NAMES[0]
    if config_path.is_file():
        config = aiw_config.load(root)
        repos = {name: entry.get("path", name) for name, entry in config.get("repos", {}).items()}
        if repos and all(os.path.normpath(p) == "." for p in repos.values()):
            return "repo", str(config_path.name), repos
        if repos:
            return "workspace", str(config_path.name), repos
    config_name = config_path.name if config_path.is_file() else None
    if is_git_root(root):
        remote = github_remote(root)
        return "repo", config_name, {(remote or {}).get("repo") or root.name: "."}
    children = {d.name: d.name for d in sorted(root.iterdir()) if is_git_root(d) and not is_wiki(d)} if root.is_dir() else {}
    if children:
        return "workspace", config_name, children
    return "empty", config_name, {root.name: "."}


def external_skill(name, folder, link):
    data = Path(os.environ.get("AIW_DATA_DIR") or Path.home() / ".local/share/ai-workflow")
    claude = Path.home() / ".claude" / "skills" / link
    return {"installed": (data / folder / ".git").exists(), "linked": claude.exists()}


def collect(root):
    root = Path(root).resolve()
    kind, config, repos = layout(root)
    servers = codegraph_servers(root)
    facts = {
        "root": str(root),
        "kind": kind,
        "config": config,
        "rootAgents": agents(root),
        "codegraphServers": servers,
        "wikis": wikis(root),
        "repos": {},
        "externalSkills": {
            "security": {**external_skill("security", "security-audit-skill", "security-audit"),
                         "option": os.environ.get("CLAUDE_PLUGIN_OPTION_SECURITY") or "auto"},
        },
    }
    for name, rel in repos.items():
        path = (root / rel).resolve()
        if not path.is_dir():
            facts["repos"][name] = {"path": rel, "missing": True}
            continue
        repo = repo_facts(path)
        repo["path"] = rel
        rel_norm = os.path.normpath(rel)
        repo["codegraph"]["mcp"] = servers.get(rel_norm, []) + (
            [f"{rel_norm}/{s}" for s in codegraph_servers(path).get(".", [])] if rel_norm != "." else [])
        facts["repos"][name] = repo
    return facts


def main(argv):
    print(json.dumps(collect(argv[0] if argv else Path.cwd()), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])

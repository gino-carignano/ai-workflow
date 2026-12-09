import json
import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import bootstrap

FAKE_TOOLS = {
    "codegraph": 'mkdir -p "$3/.codegraph" && touch "$3/.codegraph/codegraph.db"',
    "openspec": 'mkdir -p "$5/openspec/specs"',
    "npx": 'printf "<!-- BEGIN:nextjs-agent-rules -->\\n<!-- END:nextjs-agent-rules -->\\n" >> AGENTS.md',
}


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_repo(path, remote=None, package=None, files=None):
    path.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", "main", cwd=path)
    if remote:
        git("remote", "add", "origin", remote, cwd=path)
    if package is not None:
        (path / "package.json").write_text(json.dumps(package))
        (path / "pnpm-lock.yaml").write_text("lockfileVersion: 9\n")
    for name, text in (files or {}).items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    (path / "src").mkdir(exist_ok=True)
    (path / "src" / "main.ts").write_text("export const a = 1\n")
    git("add", ".", cwd=path)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init", cwd=path)
    return path


def ids(plan, kind=None):
    return {a["id"] for a in plan["actions"] if kind is None or a["kind"] == kind}


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        self.root.mkdir()
        bin_dir = Path(self.tmp.name) / "bin"
        bin_dir.mkdir()
        for name, body in FAKE_TOOLS.items():
            (bin_dir / name).write_text(f"#!/bin/sh\n{body}\n")
            (bin_dir / name).chmod(0o755)
        data = Path(self.tmp.name) / "data"
        (data / "security-audit-skill" / ".git").mkdir(parents=True)
        self.saved = dict(os.environ)
        os.environ.update(PATH=f"{bin_dir}:{os.environ['PATH']}", AIW_DATA_DIR=str(data), HOME=self.tmp.name)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.saved)
        self.tmp.cleanup()

    def apply_all(self, kinds=("write", "command", "agents")):
        plan = bootstrap.plan(self.root)
        return bootstrap.apply(self.root, sorted(ids(plan) - {a["id"] for a in plan["actions"] if a["kind"] not in kinds}))


class EmptyDirectoryTest(Sandbox):
    def test_plans_the_project_files_and_openspec_all_local(self):
        plan = bootstrap.plan(self.root)
        self.assertTrue({"agents-block:.", "claude-md:.", "openspec:.", "docs:.:architecture", "docs:.:decisions"} <= ids(plan))
        self.assertEqual({a["group"] for a in plan["actions"]}, {"local"})

    def test_skips_codegraph_and_config_with_the_reason(self):
        plan = bootstrap.plan(self.root)
        self.assertNotIn("codegraph:.", ids(plan))
        self.assertNotIn("config", ids(plan))
        skipped = {s["id"] for s in plan["skipped"]}
        self.assertTrue({"codegraph:.", "config"} <= skipped)

    def test_applying_everything_twice_changes_nothing_the_second_time(self):
        self.apply_all()
        agents = (self.root / "AGENTS.md").read_text()
        self.assertIn(bootstrap.audit.BLOCK_START, agents)
        self.assertIn("docs/architecture.md", agents)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "@AGENTS.md\n")
        self.assertTrue((self.root / "openspec").is_dir())
        self.assertEqual(ids(bootstrap.plan(self.root), "write") | ids(bootstrap.plan(self.root), "command"), set())
        self.apply_all()
        self.assertEqual((self.root / "AGENTS.md").read_text(), agents)


class AgentsBlockTest(Sandbox):
    def test_replaces_only_the_managed_block(self):
        (self.root / "AGENTS.md").write_text(
            "# Team rules\n\nKeep this.\n\n<!-- ai-workflow:start -->\nold\n<!-- ai-workflow:end -->\n\nAnd this.\n")
        bootstrap.apply(self.root, ["agents-block:."])
        text = (self.root / "AGENTS.md").read_text()
        self.assertTrue(text.startswith("# Team rules\n\nKeep this.\n"))
        self.assertTrue(text.endswith("\nAnd this.\n"))
        self.assertNotIn("\nold\n", text)
        self.assertEqual(text.count(bootstrap.audit.BLOCK_START), 1)

    def test_appends_the_block_when_the_file_has_none(self):
        (self.root / "AGENTS.md").write_text("# Team rules\n")
        bootstrap.apply(self.root, ["agents-block:."])
        text = (self.root / "AGENTS.md").read_text()
        self.assertTrue(text.startswith("# Team rules\n"))
        self.assertIn(bootstrap.audit.BLOCK_END, text)

    def test_never_restates_the_core_rules(self):
        bootstrap.apply(self.root, ["agents-block:."])
        text = (self.root / "AGENTS.md").read_text()
        for rule, pattern in bootstrap.audit.CORE_RULES.items():
            self.assertIsNone(pattern.search(text), rule)

    def test_leaves_an_existing_claude_md_alone(self):
        (self.root / "CLAUDE.md").write_text("custom\n")
        self.assertNotIn("claude-md:.", ids(bootstrap.plan(self.root)))


class WorkspaceTest(Sandbox):
    def setUp(self):
        super().setUp()
        scripts = {"lint": "eslint .", "typecheck": "tsc", "test": "vitest", "build": "next build", "dev": "next dev"}
        make_repo(self.root / "front", "git@github.com:acme/front.git",
                  {"scripts": scripts, "dependencies": {"next": "15.2.0"}})
        make_repo(self.root / "back", "git@github.com:acme/back.git",
                  {"scripts": {"test": "jest"}, "dependencies": {"@nestjs/core": "11"},
                   "devDependencies": {"eslint": "9", "jest": "29"}},
                  {"eslint.config.js": "export default []\n", "docs/engineering/code-review.md": "# Review\n"})

    def by_id(self, plan):
        return {a["id"]: a for a in plan["actions"]}

    def test_separates_local_changes_from_those_that_need_a_pull_request(self):
        actions = self.by_id(bootstrap.plan(self.root))
        for local in ("config", "mcp", "codex-mcp", "codegraph:front", "codegraph:back", "agents-block:.", "claude-md:."):
            self.assertEqual(actions[local]["group"], "local", local)
        for repo in ("agents-block:front", "docs:back:architecture", "openspec:back", "next-agents-md:front",
                     "eslint:front", "sonarjs:back", "husky:back", "ci:back"):
            self.assertEqual(actions[repo]["group"], "repo", repo)

    def test_writes_the_config_from_the_remotes_and_scripts(self):
        bootstrap.apply(self.root, ["config"])
        config = json.loads((self.root / "ai-workflow.json").read_text())
        self.assertEqual(config["github"], {"owner": "acme", "repos": ["back", "front"]})
        self.assertEqual(config["repos"]["back"]["reviewCriteria"], ["docs/engineering/code-review.md"])
        self.assertEqual(config["repos"]["front"]["gate"]["verify"],
                         ["pnpm install --frozen-lockfile", "pnpm lint", "pnpm typecheck", "pnpm test", "pnpm build"])
        self.assertNotIn("config", ids(bootstrap.plan(self.root)))

    def test_codegraph_index_stays_out_of_git_without_touching_gitignore(self):
        bootstrap.apply(self.root, ["codegraph:back"])
        self.assertTrue((self.root / "back/.codegraph/codegraph.db").exists())
        self.assertIn(".codegraph/", (self.root / "back/.git/info/exclude").read_text())
        self.assertFalse((self.root / "back/.gitignore").exists())

    def test_command_failures_do_not_stop_later_actions(self):
        tool = Path(self.tmp.name) / "bin" / "codegraph"
        original = bootstrap.command_action
        for body in (None, 'echo failed >&2; exit 7'):
            with self.subTest(body=body):
                if body is None:
                    tool.unlink()
                else:
                    tool.write_text(f"#!/bin/sh\n{body}\n")
                    tool.chmod(0o755)
                def command_action(root, action_id, title, argv, *args, **kwargs):
                    if action_id == "codegraph:back":
                        argv = [str(tool), *argv[1:]]
                    return original(root, action_id, title, argv, *args, **kwargs)
                with patch.object(bootstrap, "command_action", side_effect=command_action):
                    results = bootstrap.apply(self.root, ["codegraph:back", "claude-md:."])
                self.assertEqual([r["status"] for r in results], ["failed", "done"])
                self.assertTrue(results[0]["detail"])
                (self.root / "CLAUDE.md").unlink()

    def test_follow_up_write_failure_does_not_stop_later_actions(self):
        with patch.object(bootstrap, "write_files", side_effect=[OSError("write failed"), None]):
            results = bootstrap.apply(self.root, ["codegraph:back", "claude-md:."])
        self.assertEqual([r["status"] for r in results], ["failed", "done"])
        self.assertIn("write failed", results[0]["detail"])

    def test_codegraph_exclusion_uses_worktree_git_path(self):
        repo = self.root / "back"
        worktree = self.root / "worktree"
        git("worktree", "add", "-qb", "worktree", str(worktree), cwd=repo)
        results = bootstrap.apply(self.root, ["codegraph:worktree"])
        self.assertEqual(results[0]["status"], "done")
        exclude = subprocess.check_output(["git", "-C", str(worktree), "rev-parse", "--git-path", "info/exclude"], text=True).strip()
        self.assertIn(".codegraph/", (worktree / exclude).read_text())
        self.assertEqual(subprocess.run(["git", "-C", str(worktree), "check-ignore", "-q", ".codegraph/" ]).returncode, 0)

    def test_config_skips_repositories_with_different_owners(self):
        git("remote", "set-url", "origin", "git@github.com:other/front.git", cwd=self.root / "front")
        plan = bootstrap.plan(self.root)
        self.assertNotIn("config", ids(plan))
        reason = next(s["reason"] for s in plan["skipped"] if s["id"] == "config")
        self.assertIn("front", reason)
        self.assertIn("back", reason)

    def test_config_skips_repositories_without_github_remotes(self):
        git("remote", "remove", "origin", cwd=self.root / "front")
        plan = bootstrap.plan(self.root)
        self.assertNotIn("config", ids(plan))
        reason = next(s["reason"] for s in plan["skipped"] if s["id"] == "config")
        self.assertIn("front", reason)

    def test_adds_codegraph_servers_without_dropping_existing_ones(self):
        (self.root / ".mcp.json").write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}}))
        (self.root / ".codex").mkdir()
        (self.root / ".codex/config.toml").write_text('model = "x"\n')
        bootstrap.apply(self.root, ["mcp", "codex-mcp"])
        servers = json.loads((self.root / ".mcp.json").read_text())["mcpServers"]
        self.assertEqual(servers["other"], {"command": "x"})
        self.assertEqual(servers["codegraph-back"]["args"], ["serve", "--mcp", "-p", "./back"])
        toml = (self.root / ".codex/config.toml").read_text()
        self.assertTrue(toml.startswith('model = "x"\n'))
        self.assertIn('[mcp_servers.codegraph-front]\ncommand = "codegraph"\nargs = ["serve", "--mcp", "-p", "./front"]', toml)
        plan = ids(bootstrap.plan(self.root))
        self.assertNotIn("mcp", plan)
        self.assertNotIn("codex-mcp", plan)

    def test_workspace_block_points_to_each_repository(self):
        bootstrap.apply(self.root, ["agents-block:."])
        text = (self.root / "AGENTS.md").read_text()
        self.assertIn("`back/`", text)
        self.assertIn("`front/`", text)
        self.assertIn("ai-workflow.json", text)

    def test_only_the_chosen_actions_are_applied(self):
        bootstrap.apply(self.root, ["mcp"])
        self.assertTrue((self.root / ".mcp.json").exists())
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse((self.root / "back/.codegraph").exists())

    def test_a_wiki_is_mapped_as_functional_docs_and_left_out_of_code_actions(self):
        make_repo(self.root / "front.wiki", "git@github.com:acme/front.wiki.git", files={"tools/index.py": "x = 1\n"})
        plan = bootstrap.plan(self.root)
        self.assertEqual([i for i in ids(plan) if "wiki" in i], [])
        bootstrap.apply(self.root, ["config", "agents-block:."])
        self.assertEqual(json.loads((self.root / "ai-workflow.json").read_text())["github"]["repos"], ["back", "front"])
        self.assertIn("`front.wiki/`", (self.root / "AGENTS.md").read_text())

    def test_a_test_runner_without_a_test_script_is_a_gap(self):
        make_repo(self.root / "web", "git@github.com:acme/web.git",
                  {"scripts": {"build": "vite build"}, "devDependencies": {"vitest": "3"}})
        self.assertEqual(self.by_id(bootstrap.plan(self.root))["tests:web"]["kind"], "agent")

    def test_tooling_is_left_to_the_agent(self):
        results = bootstrap.apply(self.root, ["husky:back"])
        self.assertEqual(results, [{"id": "husky:back", "status": "agent"}])

    def test_an_unknown_id_applies_nothing(self):
        with self.assertRaises(ValueError):
            bootstrap.apply(self.root, ["mcp", "nope"])
        self.assertFalse((self.root / ".mcp.json").exists())


class CommandLineTest(Sandbox):
    def test_apply_takes_ids_separated_by_spaces_or_commas(self):
        script = str(Path(bootstrap.__file__))
        out = subprocess.run(["python3", "-I", script, "apply", str(self.root), "claude-md:., docs:.:glossary"],
                             capture_output=True, text=True, env=os.environ)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual([r["id"] for r in json.loads(out.stdout)], ["claude-md:.", "docs:.:glossary"])


class SpecFrameworkTest(Sandbox):
    def test_does_not_add_openspec_next_to_spec_kit(self):
        make_repo(self.root, files={".specify/memory/constitution.md": "x\n"})
        plan = bootstrap.plan(self.root)
        self.assertNotIn("openspec:.", ids(plan))
        self.assertIn("openspec:.", {s["id"] for s in plan["skipped"]})


class SecuritySkillTest(Sandbox):
    def test_installs_the_security_skill_only_when_missing_and_not_off(self):
        self.assertNotIn("security-skill", ids(bootstrap.plan(self.root)))
        os.environ["AIW_DATA_DIR"] = str(Path(self.tmp.name) / "empty-data")
        self.assertIn("security-skill", ids(bootstrap.plan(self.root)))
        os.environ["CLAUDE_PLUGIN_OPTION_SECURITY"] = "off"
        self.assertNotIn("security-skill", ids(bootstrap.plan(self.root)))


if __name__ == "__main__":
    unittest.main()

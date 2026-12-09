import json
import os
import tempfile
import time
import unittest
from pathlib import Path

import audit
from test_bootstrap import make_repo


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text)


class LayoutTest(AuditTest):
    def test_an_empty_folder_is_one_project_at_its_root(self):
        facts = audit.collect(self.root)
        self.assertEqual(facts["kind"], "empty")
        self.assertEqual([r["path"] for r in facts["repos"].values()], ["."])

    def test_a_git_repository_is_one_repo_named_after_its_remote(self):
        make_repo(self.root, "git@github.com:acme/api.git")
        facts = audit.collect(self.root)
        self.assertEqual((facts["kind"], list(facts["repos"])), ("repo", ["api"]))

    def test_a_folder_of_repositories_is_a_workspace(self):
        make_repo(self.root / "a")
        make_repo(self.root / "b")
        facts = audit.collect(self.root)
        self.assertEqual((facts["kind"], sorted(facts["repos"])), ("workspace", ["a", "b"]))

    def test_the_config_names_the_repositories(self):
        make_repo(self.root / "backend")
        self.write("ai-workflow.json", json.dumps({"github": {"owner": "o", "repos": ["api"]}, "repos": {"api": {"path": "backend"}}}))
        facts = audit.collect(self.root)
        self.assertEqual((facts["kind"], facts["config"], facts["repos"]["api"]["path"]), ("workspace", "ai-workflow.json", "backend"))


class WikiTest(AuditTest):
    def test_a_wiki_clone_is_the_functional_docs_not_a_repository(self):
        make_repo(self.root / "front", "git@github.com:acme/front.git")
        make_repo(self.root / "front.wiki", "git@github.com:acme/front.wiki.git", files={"tools/index.py": "x = 1\n"})
        facts = audit.collect(self.root)
        self.assertEqual(list(facts["repos"]), ["front"])
        self.assertEqual(facts["wikis"], [{"path": "front.wiki", "of": "front"}])

    def test_a_wiki_next_to_a_config_is_still_found(self):
        make_repo(self.root / "backend")
        make_repo(self.root / "backend.wiki")
        self.write("ai-workflow.json", json.dumps({"github": {"owner": "o", "repos": ["api"]}, "repos": {"api": {"path": "backend"}}}))
        self.assertEqual(audit.collect(self.root)["wikis"], [{"path": "backend.wiki", "of": "backend"}])


class DocsTest(AuditTest):
    def test_finds_docs_by_role_with_exact_names_only(self):
        self.write("docs/guides/architecture.md", "x")
        self.write("docs/modulo-testing/testing-eliminar.md", "x")
        self.write("docs/adr/README.md", "x")
        self.write("docs/adr/0001-x.md", "x")
        docs = audit.docs(self.root)
        self.assertEqual(docs["architecture"]["path"], "docs/guides/architecture.md")
        self.assertIsNone(docs["testing"]["path"])
        self.assertEqual(docs["decisions"], {"path": "docs/adr", "records": 1})


class AgentsTest(AuditTest):
    def test_reports_core_rules_restated_outside_the_managed_block(self):
        self.write("AGENTS.md", "# X\n\nFollow strict TDD.\n\n<!-- ai-workflow:start -->\nTDD inside is ours\n<!-- ai-workflow:end -->\n")
        facts = audit.agents(self.root)
        self.assertTrue(facts["block"])
        self.assertEqual(facts["coreRuleOverlap"], [{"line": 3, "rule": "test-driven development"}])

    def test_reports_whether_claude_md_loads_agents_md(self):
        self.write("CLAUDE.md", "@AGENTS.md\n")
        facts = audit.agents(self.root)
        self.assertEqual((facts["path"], facts["claudeImportsAgents"]), (None, True))


class ToolingTest(AuditTest):
    def test_sonarjs_counts_only_when_the_eslint_config_loads_it(self):
        pkg = {"devDependencies": {"eslint": "9", "eslint-plugin-sonarjs": "3"}}
        self.write("eslint.config.js", "export default []\n")
        self.assertFalse(audit.tooling(self.root, pkg, pkg["devDependencies"])[0]["sonarjs"])
        self.write("eslint.config.js", "import sonarjs from 'eslint-plugin-sonarjs'\n")
        self.assertTrue(audit.tooling(self.root, pkg, pkg["devDependencies"])[0]["sonarjs"])

    def test_reads_ci_steps_and_husky_hooks(self):
        self.write(".github/workflows/ci.yml", "steps:\n  - run: pnpm lint\n  - run: pnpm test\n  - run: pnpm audit --prod\n")
        self.write(".husky/pre-push", "#!/bin/sh\npnpm test\n")
        tools, _ = audit.tooling(self.root, {}, {})
        self.assertEqual(tools["ci"]["steps"], ["dependency audit", "lint", "test"])
        self.assertEqual(tools["husky"], {"pre-push": ["pnpm test"]})


class StackTest(AuditTest):
    def test_next_before_16_3_needs_the_agents_md_codemod(self):
        make_repo(self.root, package={"dependencies": {"next": "^15.2.0"}})
        self.assertEqual(audit.collect(self.root)["repos"]["project"]["nextAgentRules"], "needs the agents-md codemod")

    def test_next_from_16_3_generates_its_own_rules(self):
        make_repo(self.root, package={"dependencies": {"next": "16.4.6"}})
        self.assertEqual(audit.collect(self.root)["repos"]["project"]["nextAgentRules"], "generated by next dev")


class CodegraphTest(AuditTest):
    def test_maps_each_mcp_server_to_the_folder_it_indexes(self):
        self.write(".mcp.json", json.dumps({"mcpServers": {
            "cg-a": {"command": "codegraph", "args": ["serve", "--mcp", "-p", "./a"]},
            "other": {"command": "x", "args": ["-p", "./b"]}}}))
        self.write(".codex/config.toml", 'model = "m"\n\n[mcp_servers.cg]\ncommand = "codegraph"\nargs = ["serve", "--mcp"]\n')
        self.assertEqual(audit.codegraph_servers(self.root), {"a": [".mcp.json"], ".": [".codex/config.toml"]})

    def test_an_index_is_stale_only_a_day_after_the_last_commit(self):
        make_repo(self.root)
        (self.root / ".codegraph").mkdir()
        db = self.root / ".codegraph" / "codegraph.db"
        db.write_text("")
        an_hour_before = time.time() - 3600
        os.utime(db, (an_hour_before, an_hour_before))
        self.assertFalse(audit.codegraph_index(self.root)["stale"])
        old = time.time() - 3 * 86400
        os.utime(db, (old, old))
        self.assertTrue(audit.codegraph_index(self.root)["stale"])


class SecurityTest(AuditTest):
    def test_reports_tracked_env_files_but_not_samples(self):
        make_repo(self.root, files={".env": "SECRET=1\n", ".env.example": "SECRET=\n"})
        security = audit.collect(self.root)["repos"]["project"]["security"]
        self.assertEqual((security["envIgnored"], security["trackedEnvFiles"]), (False, [".env"]))

    def test_secret_scan_requires_ci_or_hook(self):
        for filename in (".gitleaksignore", ".gitleaks.toml"):
            with self.subTest(filename=filename):
                self.write(filename, "config")
                self.assertFalse(audit.collect(self.root)["repos"]["project"]["security"]["secretScan"])
        self.write(".github/workflows/ci.yml", "steps:\n  - run: gitleaks detect\n")
        self.assertTrue(audit.collect(self.root)["repos"]["project"]["security"]["secretScan"])
        (self.root / ".github/workflows/ci.yml").unlink()
        self.write(".husky/pre-commit", "trufflehog git file://.\n")
        self.assertTrue(audit.collect(self.root)["repos"]["project"]["security"]["secretScan"])

    def test_untracked_and_ignored_env_files_are_not_reported_as_tracked(self):
        make_repo(self.root)
        self.write(".env", "SECRET=1\n")
        security = audit.collect(self.root)["repos"]["project"]["security"]
        self.assertEqual((security["trackedEnvFiles"], security["envIgnored"]), ([], False))
        self.write(".gitignore", ".env\n")
        security = audit.collect(self.root)["repos"]["project"]["security"]
        self.assertEqual((security["trackedEnvFiles"], security["envIgnored"]), ([], True))


if __name__ == "__main__":
    unittest.main()

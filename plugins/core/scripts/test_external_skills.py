import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
RULES = "Lazy senior dev.\n\n## The smallest complete change\n\n- One line.\n\n(Yes, this file also applies to the ponytail repo.)\n"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def make_repo(root, name, files):
    repo = Path(root) / "upstream" / name
    repo.mkdir(parents=True)
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    git("init", "-q", "-b", "main", cwd=repo)
    git("-c", "user.name=t", "-c", "user.email=t@t", "add", ".", cwd=repo)
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init", cwd=repo)
    git("tag", "v1", cwd=repo)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    return f"file://{repo}", sha


class Sandbox:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        (self.home / ".claude").mkdir(parents=True)
        (self.home / ".codex").mkdir(parents=True)
        self.data = self.root / "data"
        self.conf = self.root / "external-skills.conf"

    def env(self, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_PLUGIN_OPTION_")}
        env.update(HOME=str(self.home), AIW_DATA_DIR=str(self.data), AIW_EXTERNAL_SKILLS=str(self.conf),
                   CODEX_HOME=str(self.home / ".codex"))
        env.update(extra)
        return env

    def run(self, script, *args, **extra):
        return subprocess.run([str(SCRIPTS / script), *args], env=self.env(**extra), capture_output=True, text=True)


class EnsureTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.addCleanup(self.box.tmp.cleanup)
        self.url, self.sha = make_repo(self.box.root, "ponytail", {
            "AGENTS.md": RULES,
            "skills/ponytail-review/SKILL.md": "review",
            "skills/ponytail-audit/SKILL.md": "audit",
        })

    def conf(self, sha):
        self.box.conf.write_text(f"ponytail|{self.url}|v1|{sha}|skills/ponytail-review skills/ponytail-audit\n")

    def test_a_pinned_skill_is_cloned_at_its_ref_and_linked_for_both_agents(self):
        self.conf(self.sha)
        result = self.box.run("external-skills.sh", "ensure", "ponytail")
        self.assertEqual(result.returncode, 0, result.stderr)
        for agent in (".claude", ".codex"):
            for skill in ("ponytail-review", "ponytail-audit"):
                link = self.box.home / agent / "skills" / skill
                self.assertTrue(link.is_symlink(), link)
                self.assertEqual(link.resolve(), (self.box.data / "ponytail" / "skills" / skill).resolve())

    def test_a_clone_whose_commit_is_not_the_pinned_one_is_removed_and_never_linked(self):
        self.conf("0" * 40)
        result = self.box.run("external-skills.sh", "ensure", "ponytail")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.box.data / "ponytail").exists())
        self.assertFalse((self.box.home / ".claude" / "skills" / "ponytail-review").exists())

    def test_a_skill_the_user_installed_another_way_is_never_replaced(self):
        self.conf(self.sha)
        own = self.box.home / ".claude" / "skills" / "ponytail-review"
        own.mkdir(parents=True)
        self.box.run("external-skills.sh", "ensure", "ponytail")
        self.assertFalse(own.is_symlink())

    def test_status_names_the_commit(self):
        self.conf(self.sha)
        self.box.run("external-skills.sh", "ensure", "ponytail")
        self.assertIn(self.sha[:7], self.box.run("external-skills.sh", "status", "ponytail").stdout)


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.addCleanup(self.box.tmp.cleanup)

    def install_ponytail_rules(self):
        clone = self.box.data / "ponytail"
        clone.mkdir(parents=True)
        (clone / "AGENTS.md").write_text("# Ponytail, lazy senior dev mode\n\n" + RULES)

    def test_installed_ponytail_rules_follow_the_core_rules_with_the_overrides(self):
        self.install_ponytail_rules()
        out = self.box.run("rules.sh").stdout
        self.assertIn("## Ponytail", out)
        self.assertIn("### The smallest complete change", out)
        self.assertIn("Lazy senior dev.", out)
        self.assertNotIn("(Yes, this file", out)
        self.assertLess(out.index("## Code"), out.index("## Ponytail"))
        self.assertIn("`shortcut:`", out[out.index("## Ponytail"):])

    def test_ponytail_off_leaves_its_rules_out(self):
        self.install_ponytail_rules()
        self.assertNotIn("Ponytail", self.box.run("rules.sh", CLAUDE_PLUGIN_OPTION_PONYTAIL="off").stdout)

    def test_without_the_clone_there_are_no_ponytail_rules(self):
        self.assertNotIn("Ponytail", self.box.run("rules.sh").stdout)


if __name__ == "__main__":
    unittest.main()

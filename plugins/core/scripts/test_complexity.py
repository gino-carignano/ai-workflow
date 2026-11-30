import unittest

import complexity

SENSITIVE = [
    {"reason": "migración o modelo de datos", "paths": ["src/db/migrations/*", "src/db/schema.prisma"]},
    {"reason": "reglas de un flujo de dinero", "paths": ["src/apps/api/caja/application/*"]},
]
CONFIG = {
    "complexity": {
        "deepWhen": ["migración o modelo de datos"],
        "deepPatterns": [r"\$transaction", r"FOR UPDATE"],
    },
    "models": {
        "claude": {"standard": "sonnet", "deep": "opus"},
        "codex": {"standard": "gpt-6.1-terra", "deep": "gpt-6.1-sol"},
    },
}


def diff(*files, body=""):
    parts = [f"diff --git a/{f} b/{f}\n--- a/{f}\n+++ b/{f}\n@@ -1 +1 @@\n+{body}\n" for f in files]
    return "".join(parts)


def from_diff(text, config=CONFIG):
    return complexity.classify_diff(text, config, SENSITIVE)


class ClassifyDiffTest(unittest.TestCase):
    def test_an_ordinary_change_is_standard_for_both_tools(self):
        self.assertEqual(
            from_diff(diff("src/app/page.tsx", body="return <Page />")),
            {"level": "standard", "reasons": [], "models": {"claude": "sonnet", "codex": "gpt-6.1-terra"}},
        )

    def test_a_sensitive_path_listed_in_deep_when_is_deep_for_both_tools(self):
        self.assertEqual(
            from_diff(diff("src/db/migrations/2026_x/migration.sql")),
            {"level": "deep", "reasons": ["migración o modelo de datos"], "models": {"claude": "opus", "codex": "gpt-6.1-sol"}},
        )

    def test_a_sensitive_path_not_listed_in_deep_when_stays_standard(self):
        result = from_diff(diff("src/apps/api/caja/application/abrir.use-case.ts", body="const x = 1"))
        self.assertEqual(result["level"], "standard")

    def test_a_deep_pattern_in_the_added_lines_is_deep(self):
        result = from_diff(diff("src/apps/api/caja/application/abrir.use-case.ts", body="await this.db.$transaction(async tx => {"))
        self.assertEqual((result["level"], result["reasons"]), ("deep", [r"\$transaction"]))

    def test_a_pattern_only_in_unchanged_context_does_not_count(self):
        text = "diff --git a/a.ts b/a.ts\n--- a/a.ts\n+++ b/a.ts\n@@ -1,2 +1,2 @@\n await db.$transaction(fn)\n-const a = 1\n+const a = 2\n"
        self.assertEqual(from_diff(text)["level"], "standard")

    def test_a_removed_line_with_a_deep_pattern_counts_too(self):
        text = "diff --git a/a.ts b/a.ts\n--- a/a.ts\n+++ b/a.ts\n@@ -1 +1 @@\n-SELECT * FROM t FOR UPDATE\n+SELECT * FROM t\n"
        self.assertEqual(from_diff(text)["level"], "deep")


class ClassifyPathsTest(unittest.TestCase):
    def test_planned_paths_are_classified_before_there_is_a_diff(self):
        result = complexity.classify_paths(["src/db/schema.prisma", "src/app/page.tsx"], CONFIG, SENSITIVE)
        self.assertEqual(
            result,
            {"level": "deep", "reasons": ["migración o modelo de datos"], "models": {"claude": "opus", "codex": "gpt-6.1-sol"}},
        )

    def test_ordinary_planned_paths_are_standard(self):
        self.assertEqual(complexity.classify_paths(["src/app/page.tsx"], CONFIG, SENSITIVE)["level"], "standard")


class ConfigTest(unittest.TestCase):
    def test_a_tool_without_configured_models_gets_no_model(self):
        config = {"complexity": CONFIG["complexity"], "models": {"claude": CONFIG["models"]["claude"]}}
        self.assertEqual(from_diff(diff("src/db/schema.prisma"), config)["models"], {"claude": "opus", "codex": None})

    def test_without_any_config_everything_is_standard_and_unset(self):
        self.assertEqual(
            from_diff(diff("src/db/schema.prisma"), {}),
            {"level": "standard", "reasons": [], "models": {"claude": None, "codex": None}},
        )

    def test_the_legacy_codex_section_still_drives_codex(self):
        legacy = {"codex": {
            "models": {"standard": "gpt-6.1-terra", "deep": "gpt-6.1-sol"},
            "deepWhen": ["migración o modelo de datos"],
            "deepPatterns": [r"FOR UPDATE"],
        }}
        self.assertEqual(
            from_diff(diff("src/db/schema.prisma"), legacy),
            {"level": "deep", "reasons": ["migración o modelo de datos"], "models": {"claude": None, "codex": "gpt-6.1-sol"}},
        )


class ChangedFilesTest(unittest.TestCase):
    def test_reads_the_paths_from_the_diff_headers(self):
        self.assertEqual(complexity.changed_files(diff("a.ts", "src/b c.ts")), ["a.ts", "src/b c.ts"])


if __name__ == "__main__":
    unittest.main()

import unittest

import codex_model

MODELS = {"standard": "gpt-6.1-terra", "deep": "gpt-6.1-sol"}
SENSITIVE = [
    {"reason": "migración o modelo de datos", "paths": ["src/db/migrations/*", "src/db/schema.prisma"]},
    {"reason": "reglas de un flujo de dinero", "paths": ["src/apps/api/caja/application/*"]},
]
CONFIG = {
    "models": MODELS,
    "deepWhen": ["migración o modelo de datos"],
    "deepPatterns": [r"\$transaction", r"FOR UPDATE"],
}


def diff(*files, body=""):
    parts = [f"diff --git a/{f} b/{f}\n--- a/{f}\n+++ b/{f}\n@@ -1 +1 @@\n+{body}\n" for f in files]
    return "".join(parts)


class PickTest(unittest.TestCase):
    def test_an_ordinary_change_gets_the_standard_model(self):
        model, reasons = codex_model.pick(diff("src/app/page.tsx", body="return <Page />"), CONFIG, SENSITIVE)
        self.assertEqual((model, reasons), ("gpt-6.1-terra", []))

    def test_a_sensitive_path_listed_in_deep_when_gets_the_deep_model(self):
        model, reasons = codex_model.pick(diff("src/db/migrations/2026_x/migration.sql"), CONFIG, SENSITIVE)
        self.assertEqual((model, reasons), ("gpt-6.1-sol", ["migración o modelo de datos"]))

    def test_a_sensitive_path_not_listed_in_deep_when_stays_standard(self):
        model, _ = codex_model.pick(diff("src/apps/api/caja/application/abrir.use-case.ts", body="const x = 1"), CONFIG, SENSITIVE)
        self.assertEqual(model, "gpt-6.1-terra")

    def test_a_deep_pattern_in_the_added_lines_gets_the_deep_model(self):
        model, reasons = codex_model.pick(diff("src/apps/api/caja/application/abrir.use-case.ts", body="await this.db.$transaction(async tx => {"), CONFIG, SENSITIVE)
        self.assertEqual((model, reasons), ("gpt-6.1-sol", [r"\$transaction"]))

    def test_a_pattern_only_in_unchanged_context_does_not_count(self):
        text = "diff --git a/a.ts b/a.ts\n--- a/a.ts\n+++ b/a.ts\n@@ -1,2 +1,2 @@\n await db.$transaction(fn)\n-const a = 1\n+const a = 2\n"
        model, _ = codex_model.pick(text, CONFIG, SENSITIVE)
        self.assertEqual(model, "gpt-6.1-terra")

    def test_a_removed_line_with_a_deep_pattern_counts_too(self):
        text = "diff --git a/a.ts b/a.ts\n--- a/a.ts\n+++ b/a.ts\n@@ -1 +1 @@\n-SELECT * FROM t FOR UPDATE\n+SELECT * FROM t\n"
        model, _ = codex_model.pick(text, CONFIG, SENSITIVE)
        self.assertEqual(model, "gpt-6.1-sol")

    def test_without_configured_models_there_is_no_choice(self):
        self.assertEqual(codex_model.pick(diff("src/db/schema.prisma"), {}, SENSITIVE), (None, []))


class ChangedFilesTest(unittest.TestCase):
    def test_reads_the_paths_from_the_diff_headers(self):
        self.assertEqual(codex_model.changed_files(diff("a.ts", "src/b c.ts")), ["a.ts", "src/b c.ts"])


if __name__ == "__main__":
    unittest.main()

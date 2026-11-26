import unittest

import merge_gate


def changed(path, additions=10, deletions=0):
    return {"path": path, "additions": additions, "deletions": deletions}


class SensitiveHitsTest(unittest.TestCase):
    RULES = [
        {"reason": "migración", "paths": ["src/db/migrations/*", "src/db/schema.prisma"]},
        {"reason": "permisos", "paths": ["*.guard.ts"]},
    ]

    def test_groups_files_by_the_rule_they_hit(self):
        files = [
            changed("src/db/migrations/2026_x/migration.sql"),
            changed("src/db/schema.prisma"),
            changed("src/apps/api/role/infrastructure/permiso.guard.ts"),
            changed("src/apps/api/ficha/application/create.use-case.ts"),
        ]
        self.assertEqual(merge_gate.sensitive_hits(files, self.RULES), [
            {"reason": "migración", "files": ["src/db/migrations/2026_x/migration.sql", "src/db/schema.prisma"]},
            {"reason": "permisos", "files": ["src/apps/api/role/infrastructure/permiso.guard.ts"]},
        ])

    def test_no_hits_when_nothing_sensitive_changed(self):
        self.assertEqual(merge_gate.sensitive_hits([changed("src/app/page.tsx")], self.RULES), [])

    def test_a_prefix_pattern_does_not_match_the_same_folder_name_deeper(self):
        files = [changed("src/other/src/db/migrations/x.sql")]
        self.assertEqual(merge_gate.sensitive_hits(files, self.RULES), [])


class ProductionLinesTest(unittest.TestCase):
    def test_counts_only_production_code(self):
        files = [
            changed("src/a.ts", 100, 20),
            changed("src/a.spec.ts", 500),
            changed("tests/unit/b.test.ts", 300),
            changed("openspec/changes/x/tasks.md", 80),
            changed("docs/modulo-x/README.md", 50),
            changed("pnpm-lock.yaml", 900),
        ]
        self.assertEqual(merge_gate.production_lines(files, []), 120)

    def test_extra_patterns_from_the_config_are_not_counted(self):
        files = [changed("src/a.ts", 10), changed("internal-docs/front-x.ts", 40)]
        self.assertEqual(merge_gate.production_lines(files, ["internal-docs/*"]), 10)


class EvidenceFilesTest(unittest.TestCase):
    def test_lists_files_that_trigger_the_evidence(self):
        files = [changed("src/app/(shell)/treasury/page.tsx"), changed("src/lib/format.ts")]
        self.assertEqual(merge_gate.evidence_files(files, ["src/app/*"]), ["src/app/(shell)/treasury/page.tsx"])

    def test_nothing_triggers_without_patterns(self):
        self.assertEqual(merge_gate.evidence_files([changed("src/app/page.tsx")], []), [])


class BaseAllowedTest(unittest.TestCase):
    def test_a_configured_base_branch_is_allowed(self):
        self.assertTrue(merge_gate.base_allowed("develop", ["develop"], []))

    def test_a_stacked_pull_request_may_target_another_open_pull_request(self):
        self.assertTrue(merge_gate.base_allowed("965-count-registro", ["develop"], ["965-count-registro"]))

    def test_any_other_branch_is_not_allowed(self):
        self.assertFalse(merge_gate.base_allowed("main", ["develop"], ["965-count-registro"]))

    def test_without_configured_bases_everything_is_allowed(self):
        self.assertTrue(merge_gate.base_allowed("main", [], []))


if __name__ == "__main__":
    unittest.main()

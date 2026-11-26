import unittest

import tasks_left

TASKS = """# Tasks

- Grupos 1 a 2: casino-back#965. Grupo 3: casino-back#966.

## 1. Modelo (#965)

- [x] 1.1 Tablas
  - [x] RED: falla
  - [ ] GREEN: pasa
- [ ] 1.2 Permisos

## 2. Dominio (#965)

- [ ] 2.1 Armado

## 3. Bloqueo (#966, rama apilada)

- [ ] 3.1 Operaciones
  - [ ] RED: bloquea
- [x] 3.2 Cierre
"""


class TasksLeftTest(unittest.TestCase):
    def test_counts_unticked_tasks_in_the_sections_of_the_issue(self):
        self.assertEqual(tasks_left.count(TASKS, 965), 3)

    def test_another_issue_counts_only_its_own_sections(self):
        self.assertEqual(tasks_left.count(TASKS, 966), 2)

    def test_an_issue_number_inside_a_longer_one_does_not_match(self):
        self.assertEqual(tasks_left.count(TASKS.replace("#966", "#9660"), 966), 0)

    def test_without_sections_per_issue_the_whole_file_counts(self):
        plain = "## 1. Uno\n\n- [ ] 1.1 a\n- [x] 1.2 b\n\n## 2. Dos\n\n- [ ] 2.1 c\n"
        self.assertEqual(tasks_left.count(plain, 965), 2)

    def test_nothing_left_is_zero(self):
        self.assertEqual(tasks_left.count("## 1. Uno (#965)\n\n- [x] 1.1 a\n", 965), 0)


if __name__ == "__main__":
    unittest.main()

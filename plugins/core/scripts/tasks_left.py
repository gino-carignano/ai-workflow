#!/usr/bin/env python3
"""Unticked checkboxes left in an OpenSpec tasks.md for one issue.

Usage: tasks_left.py <tasks.md> <issue number>

Counts the "- [ ]" lines of the "## " sections whose heading names #<issue>. When no heading names
any issue, the whole file belongs to it. Prints the number.
"""
import re
import sys

UNTICKED = re.compile(r"^\s*- \[ \]")
HEADING = re.compile(r"^## ")
ANY_ISSUE = re.compile(r"#\d+")


def count(text, issue):
    names_issue = re.compile(rf"#{issue}(?!\d)")
    sections = []
    current = None
    for line in text.splitlines():
        if HEADING.match(line):
            current = {"heading": line, "unticked": 0}
            sections.append(current)
        elif current is not None and UNTICKED.match(line):
            current["unticked"] += 1
    if not any(ANY_ISSUE.search(s["heading"]) for s in sections):
        return sum(s["unticked"] for s in sections)
    return sum(s["unticked"] for s in sections if names_issue.search(s["heading"]))


def main(argv):
    if len(argv) != 2:
        raise SystemExit(__doc__)
    with open(argv[0], encoding="utf-8") as tasks:
        print(count(tasks.read(), int(argv[1])))


if __name__ == "__main__":
    main(sys.argv[1:])

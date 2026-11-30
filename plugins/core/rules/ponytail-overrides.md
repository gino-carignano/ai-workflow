
### Where ai-workflow overrides Ponytail

Ponytail decides how small the solution is. These rules still win over it:

- Tests: strict TDD as above, a failing test first for every behavior change, trivial or not. Ponytail's "one small test" is a floor, not the bar.
- No `shortcut:` (or `ponytail:`) comments. A known limit goes in the pull request or the task brief, and a review does not accept such a comment.
- The quality criteria file and the repository's review criteria still apply; reusing what exists is both rules agreeing.
- The project's AGENTS.md can override any of this, including turning Ponytail off.

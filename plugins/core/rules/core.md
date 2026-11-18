# ai-workflow core rules (v0.1)

These rules come from the ai-workflow plugin. They apply in every project unless the project's AGENTS.md says otherwise.

- Code comments explain why, never what: a non-obvious decision, a constraint, a workaround. Clear names carry the what. No comments tied to a task, ticket or spec.
- Git and GitHub actions that publish or change shared state (commit, push, pull request, review, merge, issue edits) happen only after the user approves each one.

#!/bin/sh
# Plain stdout from a SessionStart hook is added to the session context.
cat "$(dirname "$0")/../rules/core.md"

#!/bin/sh
# The one entry of every plugin hook (hooks.json): gate.sh <hook script>.
# Claude Code runs an enabled plugin's hooks in every session of every repository, but the hooks act
# only in a harness builder session (_common.is_builder: agent_type "builder" or "harness-builder",
# with or without a plugin prefix). Any other session ends here with exit 0 and no output, before
# anything needs uv or its managed Python, so a host where they do not resolve sees nothing.
# A builder session runs the hook under the pinned interpreter, its stdin passed through unchanged.
input=$(cat)
printf '%s' "$input" | grep -Eq '"agent_type"[[:space:]]*:[[:space:]]*"([^"]*:)?(harness-)?builder"' || exit 0
printf '%s' "$input" | exec uv run --script --no-config --managed-python "$1"

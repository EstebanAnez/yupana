#!/usr/bin/env bash
# Runs on every Claude Stop (see .claude/settings.json). Exit non-zero = Claude keeps working.
set -u

uv run --group dev ruff check . || exit 1
uv run --group dev ruff format --check . || exit 1  # CI checks the format too

uv run --group dev pytest -q -x
code=$?
# Exit code 5 means "no tests collected" (early in the build). Treat it as passing.
if [ "$code" -ne 0 ] && [ "$code" -ne 5 ]; then
  exit "$code"
fi
exit 0

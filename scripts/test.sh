#!/usr/bin/env bash
# One command for every suite (`make test`): API (pytest), web (lint, types, unit),
# and the two-browser E2E test — all in the throwaway compose project l10-test,
# which publishes no ports and always tears itself down.
#
# No `set -e`: every suite runs even if an earlier one failed, and the exit code
# reflects them all.
set -uo pipefail

cd "$(dirname "$0")/.."

# Containers run as this user, so Playwright's report and traces stay owned by you.
export HOST_UID="$(id -u)" HOST_GID="$(id -g)"
COMPOSE=(docker compose -p l10-test -f compose.test.yaml)

# Always tear down, even on failure or Ctrl-C. KEEP_STACK=1 keeps it up for debugging.
cleanup() {
  if [[ "${KEEP_STACK:-0}" != "1" ]]; then
    "${COMPOSE[@]}" down -v --remove-orphans >/dev/null 2>&1
  fi
}
trap cleanup EXIT

# A previous interrupted run may have left the project behind; start clean.
"${COMPOSE[@]}" down -v --remove-orphans >/dev/null 2>&1

# Playwright's report and traces land in these bind mounts; create them as you,
# so the container (running as you) can write into them.
rm -rf e2e/test-results e2e/playwright-report
mkdir -p e2e/test-results e2e/playwright-report

# Build every image first: a build failure ends the run before any suite starts.
echo "=== Building images ==="
if ! "${COMPOSE[@]}" --profile tests build; then
  echo "FAIL  build (see output above)"
  exit 1
fi

# Suite 1: the API tests, against their own database on the tmpfs Postgres.
api_rc=0
echo "=== api-tests: pytest ==="
"${COMPOSE[@]}" run --rm api-tests || api_rc=$?

# Suite 2: the web checks — lint, types, unit tests — in one container.
web_rc=0
echo "=== web-tests: lint, types, unit ==="
"${COMPOSE[@]}" run --rm web-tests || web_rc=$?

# Suite 3: the app stack, then Playwright with two browsers against it.
e2e_rc=0
echo "=== e2e: the app stack, then Playwright ==="
if "${COMPOSE[@]}" up -d --wait db api web edge; then
  "${COMPOSE[@]}" run --rm e2e || e2e_rc=$?
else
  echo "The app stack never came up; api, web and edge logs:"
  "${COMPOSE[@]}" logs --tail 80 api web edge
  e2e_rc=1
fi

# One line per suite, and where the failure artifacts are.
echo
echo "=== Results ==="
if [[ $api_rc -eq 0 ]]; then echo "PASS  api-tests (pytest)"; else echo "FAIL  api-tests (pytest)"; fi
if [[ $web_rc -eq 0 ]]; then echo "PASS  web-tests (lint, types, unit)"; else echo "FAIL  web-tests (lint, types, unit)"; fi
if [[ $e2e_rc -eq 0 ]]; then echo "PASS  e2e (Playwright, two browsers)"; else echo "FAIL  e2e (Playwright, two browsers)"; fi
echo "Playwright report: e2e/playwright-report/index.html (traces in e2e/test-results/)"

if [[ $api_rc -ne 0 || $web_rc -ne 0 || $e2e_rc -ne 0 ]]; then
  exit 1
fi

#!/usr/bin/env bash
# AthenOp - run the website, the API and the app with ONE command.
#   ./start.sh            start everything (installs on first run)
#   ./start.sh --reset    also reset the fictional demo data
#   ./start.sh --check    run the test suite instead of serving
#   ./start.sh --no-open  do not open a browser
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3.12+ is required. Install it from https://www.python.org/downloads/" >&2
  exit 1
fi
exec python3 run.py "$@"

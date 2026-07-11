#!/usr/bin/env bash
set -euo pipefail

TASK_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$TASK_ROOT"

HARBOR_BIN="${HARBOR_BIN:-$(command -v harbor 2>/dev/null || true)}"
if [[ -z "$HARBOR_BIN" && -x "$HOME/.local/bin/harbor" ]]; then
  HARBOR_BIN="$HOME/.local/bin/harbor"
fi
if [[ -z "$HARBOR_BIN" ]]; then
  echo "Harbor CLI was not found" >&2
  exit 1
fi

python authoring/generate_v2.py
python -m compileall -q environment/asteria solution/oracle tests
python authoring/mutation_audit.py
docker build -t asteria-grid-blackstart:dev environment
"$HARBOR_BIN" run -p . -a oracle --force-build -n 1
"$HARBOR_BIN" run -p . -a nop --force-build -n 1

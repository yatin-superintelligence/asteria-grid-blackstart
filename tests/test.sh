#!/usr/bin/env bash
set -uo pipefail

mkdir -p /logs/verifier
if ! python -I /tests/grader.py > /logs/verifier/grader.stdout 2> /logs/verifier/grader.stderr; then
  python -I - <<'PY'
import json
from pathlib import Path

path = Path("/logs/verifier/reward.json")
if not path.exists():
    path.write_text(json.dumps({"reward": 0.0}, indent=2) + "\n")
PY
fi

mkdir -p /logs/artifacts/asteria-grid-blackstart
if [[ -d /app/output ]]; then
  cp -R /app/output /logs/artifacts/asteria-grid-blackstart/output
fi
if [[ -f /app/state/ops.db ]]; then
  mkdir -p /logs/artifacts/asteria-grid-blackstart/state
  cp /app/state/ops.db /logs/artifacts/asteria-grid-blackstart/state/ops.db
fi
if [[ -d /app/asteria ]]; then
  mkdir -p /logs/artifacts/asteria-grid-blackstart/asteria
  cp /app/asteria/*.py /logs/artifacts/asteria-grid-blackstart/asteria/
fi

cat /logs/verifier/reward.json

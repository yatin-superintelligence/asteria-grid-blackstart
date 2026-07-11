#!/usr/bin/env bash
set -euo pipefail

cp /solution/oracle/protocol.py /app/asteria/protocol.py
cp /solution/oracle/reconcile.py /app/asteria/reconcile.py
cp /solution/oracle/planner.py /app/asteria/planner.py

python -m asteria.cli reconcile \
  --db /app/state/ops.db \
  --evidence /app/evidence \
  --output /app/output/incident.json

python -m asteria.cli plan \
  --db /app/state/ops.db \
  --forecast /app/evidence/forecast-tree.json \
  --policy /app/docs/operating-policy.json \
  --output /app/output/dispatch.json

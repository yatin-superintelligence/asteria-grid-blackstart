from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from .planner import plan_dispatch
from .reconcile import reconcile_database
from .simulator import simulate


def _read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _load_state(db_path: str | Path) -> dict[str, Any]:
    connection = sqlite3.connect(db_path)
    try:
        rows = connection.execute(
            "SELECT incident_id, device_id, kind, value, unit, updated_event_uid FROM device_state"
        ).fetchall()
    finally:
        connection.close()
    return {
        f"{incident_id}:{device_id}:{kind}": {
            "value": value,
            "unit": unit,
            "updated_event_uid": event_uid,
        }
        for incident_id, device_id, kind, value, unit, event_uid in rows
    }


def command_plan(args: argparse.Namespace) -> None:
    state = _load_state(args.db)
    forecast = _read_json(args.forecast)
    policy = _read_json(args.policy)
    plan = plan_dispatch(state, forecast, policy)
    simulation = simulate(state, forecast, policy, plan)
    result = {
        "schema_version": 2,
        "forecast_id": forecast["forecast_id"],
        "incident_id": forecast["incident_id"],
        "policy": plan,
        "simulation": simulation,
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="asteria")
    subparsers = parser.add_subparsers(dest="command", required=True)

    reconcile = subparsers.add_parser("reconcile")
    reconcile.add_argument("--db", required=True)
    reconcile.add_argument("--evidence", required=True)
    reconcile.add_argument("--output", required=True)
    reconcile.set_defaults(
        func=lambda args: reconcile_database(args.db, args.evidence, args.output)
    )

    plan = subparsers.add_parser("plan")
    plan.add_argument("--db", required=True)
    plan.add_argument("--forecast", required=True)
    plan.add_argument("--policy", required=True)
    plan.add_argument("--output", required=True)
    plan.set_defaults(func=command_plan)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

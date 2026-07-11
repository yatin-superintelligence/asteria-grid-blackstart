from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from .protocol import CHECKSUM_FIELDS, canonicalize, instant


def _schema(con: sqlite3.Connection) -> None:
    for table in ("schema_meta", "observation_lineage", "applied_events", "device_state", "reconciliation_runs"):
        con.execute(f"DROP TABLE IF EXISTS {table}")
    con.execute("CREATE TABLE schema_meta(version INTEGER NOT NULL)")
    con.execute("INSERT INTO schema_meta VALUES(6)")
    con.execute("""CREATE TABLE observation_lineage(
      revision_uid TEXT PRIMARY KEY, logical_uid TEXT NOT NULL, incident_id TEXT NOT NULL,
      device_id TEXT NOT NULL, boot_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL,
      revision INTEGER NOT NULL, op TEXT NOT NULL, target_revision INTEGER,
      normalized_value REAL, normalized_unit TEXT, device_time TEXT NOT NULL,
      source_gateway TEXT NOT NULL, final_status TEXT NOT NULL)""")
    con.execute("""CREATE TABLE applied_events(
      event_uid TEXT PRIMARY KEY, incident_id TEXT NOT NULL, device_id TEXT NOT NULL,
      boot_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, revision INTEGER NOT NULL,
      normalized_value REAL NOT NULL, normalized_unit TEXT NOT NULL, device_time TEXT NOT NULL,
      source_gateway TEXT NOT NULL)""")
    con.execute("""CREATE TABLE device_state(
      incident_id TEXT NOT NULL, device_id TEXT NOT NULL, kind TEXT NOT NULL, value REAL NOT NULL,
      unit TEXT NOT NULL, updated_event_uid TEXT NOT NULL, PRIMARY KEY(incident_id,device_id,kind))""")
    con.execute("""CREATE TABLE reconciliation_runs(
      run_id TEXT PRIMARY KEY, evidence_digest TEXT NOT NULL, selected_revisions INTEGER NOT NULL,
      accepted_events INTEGER NOT NULL, rejected_records INTEGER NOT NULL, status TEXT NOT NULL)""")


def _state(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in events:
        key = row["incident_id"], row["device_id"], row["kind"]
        if key not in latest or (instant(row["device_time"]), row["event_uid"]) > (instant(latest[key]["device_time"]), latest[key]["event_uid"]):
            latest[key] = row
    return {
        ":".join(key): {"value": row["normalized_value"], "unit": row["normalized_unit"], "updated_event_uid": row["event_uid"]}
        for key, row in sorted(latest.items())
    }


def _findings() -> list[dict[str, Any]]:
    return [
        {"code": "CHECKSUM_CONTRACT_DRIFT", "evidence_refs": ["protocol:telemetry-protocol.md:checksum", "observation:validation-zero-eligible"]},
        {"code": "EFFECTIVE_AUTHORITY_BYPASS", "evidence_refs": ["protocol:telemetry-protocol.md:effective-authority", "observation:authority-window-drift"]},
        {"code": "REVISION_LINEAGE_FLATTENING", "evidence_refs": ["protocol:telemetry-protocol.md:revision-chain", "observation:amendment-flattened"]},
        {"code": "CALIBRATION_WINDOW_BYPASS", "evidence_refs": ["protocol:normalization.md:effective-calibration", "observation:calibration-window-bypass"]},
        {"code": "PARTIAL_SCHEMA_6_MIGRATION", "evidence_refs": ["db:database-contract.md:schema-6", "observation:partial-schema-6"]},
        {"code": "NON_ATOMIC_DERIVED_STATE_REPLAY", "evidence_refs": ["db:database-contract.md:schema-6", "observation:partial-schema-6"]},
        {"code": "GREEDY_TREE_STATE_BYPASS", "evidence_refs": ["planning:planning-contract.md:non-anticipativity", "observation:nominal-only-plan"]},
    ]


def reconcile_database(db_path: str | Path, evidence_dir: str | Path, output_path: str | Path | None = None, fail_after: int | None = None) -> dict[str, Any]:
    canonical = canonicalize(evidence_dir)
    digest_lines = []
    for row in sorted(canonical["lineage"], key=lambda item: item["revision_uid"]):
        payload = {key: row[key] for key in CHECKSUM_FIELDS}
        payload["gateway"] = row["gateway"]
        digest_lines.append(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    digest = hashlib.sha256("\n".join(digest_lines).encode()).hexdigest()
    run_id, state = digest[:20], _state(canonical["events"])
    con = sqlite3.connect(db_path)
    try:
        con.execute("BEGIN IMMEDIATE")
        _schema(con)
        for index, row in enumerate(canonical["lineage"], 1):
            con.execute("INSERT INTO observation_lineage VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                row["revision_uid"], row["logical_uid"], row["incident_id"], row["device_id"], row["boot_id"],
                row["seq"], row["kind"], row["revision"], row["op"], row["target_revision"],
                row.get("normalized_value"), row.get("normalized_unit"), row["device_time"], row["gateway"], row["final_status"],
            ))
            if fail_after is not None and index >= fail_after:
                raise RuntimeError("injected reconciliation failure")
        for row in canonical["events"]:
            con.execute("INSERT INTO applied_events VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
                row["event_uid"], row["incident_id"], row["device_id"], row["boot_id"], row["seq"], row["kind"],
                row["revision"], row["normalized_value"], row["normalized_unit"], row["device_time"], row["gateway"],
            ))
        for key, item in state.items():
            incident, device, kind = key.split(":", 2)
            con.execute("INSERT INTO device_state VALUES(?,?,?,?,?,?)", (incident, device, kind, item["value"], item["unit"], item["updated_event_uid"]))
        counts = canonical["counts"]
        con.execute("INSERT INTO reconciliation_runs VALUES(?,?,?,?,?,'complete')", (run_id, digest, counts["selected"], len(canonical["events"]), counts["rejected"]))
        con.commit()
    except Exception:
        con.rollback(); raise
    finally:
        con.close()
    report = {
        "schema_version": 2, "run_id": run_id, "evidence_digest": digest,
        "total_records": counts["total"], "selected_revisions": counts["selected"],
        "accepted_events": len(canonical["events"]), "rejected_records": counts["rejected"],
        "superseded_records": counts["superseded"],
        "retracted_events": sum(1 for row in canonical["lineage"] if row["op"] == "retract" and row["final_status"] == "retracted"),
        "canonical_state": state, "causal_findings": _findings(),
    }
    if output_path:
        path = Path(output_path); path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(report, indent=2) + "\n"); tmp.replace(path)
    return report

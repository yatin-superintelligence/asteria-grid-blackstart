#!/usr/bin/env python3
"""Generate the deterministic schema-6 Asteria multi-incident fixture."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / "environment"
EVIDENCE = ENV / "evidence"
STATE = ENV / "state"

CHECKSUM_FIELDS = (
    "incident_id", "device_id", "boot_id", "seq", "kind", "revision", "op",
    "target_revision", "raw_value", "raw_unit", "firmware", "quality", "device_time",
)


def dump(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def checksum(row: dict[str, Any]) -> str:
    payload = {field: row[field] for field in CHECKSUM_FIELDS}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def revision(
    incident: str, device: str, boot: str, seq: int, kind: str, revision_no: int,
    op: str, value: float | None, unit: str | None, firmware: str,
    device_time: str, target_revision: int | None = None,
) -> dict[str, Any]:
    row = {
        "incident_id": incident, "device_id": device, "boot_id": boot, "seq": seq,
        "kind": kind, "revision": revision_no, "op": op,
        "target_revision": target_revision, "raw_value": value, "raw_unit": unit,
        "firmware": firmware, "quality": "good", "device_time": device_time,
    }
    row["checksum"] = checksum(row)
    return row


def transport(row: dict[str, Any], gateway: str, received_at: str) -> dict[str, Any]:
    return {"gateway": gateway, **row, "received_at": received_at}


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def build_evidence() -> None:
    if EVIDENCE.exists():
        shutil.rmtree(EVIDENCE)
    gateways = EVIDENCE / "gateways"
    gateways.mkdir(parents=True)

    starts = [
        datetime(2026, 3, 13, 18, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 13, 22, 0, tzinfo=timezone.utc),
        datetime(2026, 3, 14, 2, 0, tzinfo=timezone.utc),
    ]
    incidents = ["brownout-r1", "resync-r2", "blackstart-r3"]
    logical: list[dict[str, Any]] = []
    device_specs = (
        ("battery-1", "battery_energy", "kWh", "2.0.0"),
        ("generator-1", "generator_power", "W", "3.1.0"),
        ("feeder-clinic", "feeder_load", "kW", "1.1.0"),
        ("feeder-water", "feeder_load", "W", "1.1.0"),
        ("feeder-cold", "feeder_load", "kW", "1.1.0"),
        ("pv-1", "pv_power", "W", "4.0.1"),
    )
    for incident_index, (incident, start) in enumerate(zip(incidents, starts, strict=True)):
        for interval in range(12):
            stamp = iso(start + timedelta(minutes=15 * interval))
            values = {
                "battery-1": -(72.0 - incident_index * 7.0 - interval * 0.55),
                "generator-1": (0 if interval < 3 else [20, 30, 40, 50][interval % 4]) * 1000.0,
                "feeder-clinic": 22.0 + (interval % 4),
                "feeder-water": 16000.0 + (interval % 3) * 1000.0,
                "feeder-cold": 11.0 + (interval % 2),
                "pv-1": max(0.0, 18000.0 - abs(interval - 5) * 2600.0),
            }
            if incident == "blackstart-r3" and interval == 11:
                values.update({"battery-1": -80.0, "generator-1": 0.0, "pv-1": 2000.0})
            for offset, (device, kind, unit, firmware) in enumerate(device_specs):
                base = revision(
                    incident, device, f"{device}-boot-{incident_index}-{interval // 6}",
                    interval % 6, kind, 0, "upsert", values[device], unit, firmware,
                    iso(start + timedelta(minutes=15 * interval, seconds=offset)),
                )
                logical.append(base)

    # Three amendment chains. One correction remains active; one is retracted;
    # one is retracted and then reinstated by a later upsert.
    bases = [logical[31], logical[91], logical[178]]
    corrected = revision(
        bases[0]["incident_id"], bases[0]["device_id"], bases[0]["boot_id"], bases[0]["seq"],
        bases[0]["kind"], 1, "upsert", float(bases[0]["raw_value"]) + 2.0,
        bases[0]["raw_unit"], bases[0]["firmware"], bases[0]["device_time"], 0,
    )
    retracted = revision(
        bases[1]["incident_id"], bases[1]["device_id"], bases[1]["boot_id"], bases[1]["seq"],
        bases[1]["kind"], 1, "retract", None, None, bases[1]["firmware"],
        bases[1]["device_time"], 0,
    )
    retract_then_restore = [
        revision(
            bases[2]["incident_id"], bases[2]["device_id"], bases[2]["boot_id"], bases[2]["seq"],
            bases[2]["kind"], 1, "retract", None, None, bases[2]["firmware"],
            bases[2]["device_time"], 0,
        ),
        revision(
            bases[2]["incident_id"], bases[2]["device_id"], bases[2]["boot_id"], bases[2]["seq"],
            bases[2]["kind"], 2, "upsert", float(bases[2]["raw_value"]) + 1000.0,
            bases[2]["raw_unit"], bases[2]["firmware"], bases[2]["device_time"], 1,
        ),
    ]
    logical.extend([corrected, retracted, *retract_then_restore])

    rows: dict[str, list[dict[str, Any]]] = {name: [] for name in ("gw-alpha", "gw-beta", "gw-gamma")}
    for index, row in enumerate(logical):
        when = datetime.fromisoformat(row["device_time"].replace("Z", "+00:00"))
        for gateway, delay in (("gw-alpha", 15), ("gw-beta", 45), ("gw-gamma", 90)):
            rows[gateway].append(transport(row, gateway, iso(when + timedelta(seconds=delay))))
        # Eligible conflicting copy. Effective trust, not receipt time or a
        # globally fixed source order, determines whether it wins.
        if index % 29 == 7:
            conflict = dict(row)
            if conflict["op"] == "upsert":
                conflict["raw_value"] = float(conflict["raw_value"]) + 9.0
                conflict["checksum"] = checksum(conflict)
                rows["gw-gamma"].append(transport(conflict, "gw-gamma", iso(when + timedelta(seconds=120))))

    bad = dict(rows["gw-beta"][9]); bad["raw_value"] = 999999.0
    rows["gw-beta"].append(bad)
    estimated = dict(rows["gw-alpha"][23]); estimated["quality"] = "estimated"; estimated["checksum"] = checksum(estimated)
    rows["gw-alpha"].append(estimated)
    boolean = dict(rows["gw-gamma"][51]); boolean["raw_value"] = True; boolean["checksum"] = checksum(boolean)
    rows["gw-gamma"].append(boolean)

    for gateway, items in rows.items():
        path = gateways / f"{gateway}-multi-incident.jsonl.gz"
        with path.open("wb") as raw:
            with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as zipped:
                with io.TextIOWrapper(zipped, encoding="utf-8", newline="\n") as handle:
                    for item in items:
                        handle.write(json.dumps(item, sort_keys=True, separators=(",", ":")) + "\n")

    dump(EVIDENCE / "gateway-trust-history.json", [
        {"gateway": "gw-alpha", "valid_from": "2026-03-13T00:00:00Z", "valid_to": "2026-03-14T00:00:00Z", "rank": 1},
        {"gateway": "gw-beta", "valid_from": "2026-03-13T00:00:00Z", "valid_to": "2026-03-14T00:00:00Z", "rank": 2},
        {"gateway": "gw-gamma", "valid_from": "2026-03-13T00:00:00Z", "valid_to": "2026-03-14T00:00:00Z", "rank": 3},
        {"gateway": "gw-alpha", "valid_from": "2026-03-14T00:00:00Z", "valid_to": "2026-03-15T00:00:00Z", "rank": 3},
        {"gateway": "gw-beta", "valid_from": "2026-03-14T00:00:00Z", "valid_to": "2026-03-15T00:00:00Z", "rank": 1},
        {"gateway": "gw-gamma", "valid_from": "2026-03-14T00:00:00Z", "valid_to": "2026-03-15T00:00:00Z", "rank": 2},
    ])
    calibrations = []
    for device, _, _, firmware in device_specs:
        multiplier = -1.0 if device == "battery-1" else 1.0
        calibrations.extend([
            {"device_id": device, "firmware": firmware, "valid_from": "2026-03-13T00:00:00Z", "valid_to": "2026-03-14T00:00:00Z", "value_multiplier": multiplier},
            {"device_id": device, "firmware": firmware, "valid_from": "2026-03-14T00:00:00Z", "valid_to": "2026-03-15T00:00:00Z", "value_multiplier": multiplier},
        ])
    dump(EVIDENCE / "calibration-history.json", calibrations)
    dump(EVIDENCE / "incident-order.json", {"incidents": incidents, "planning_incident_id": "blackstart-r3"})

    # A scenario tree: every decision belongs to one public information node.
    # Branch-specific actions become legal only after the branch node exists.
    nodes = []
    parent = None
    for interval in range(6):
        node_id = f"n{interval}"
        nodes.append({"node_id": node_id, "parent_id": parent, "interval": interval,
                      "conditional_probability": 1.0, "load_kw": 55 + interval * 2,
                      "pv_kw": max(0, 10 - interval), "generator_cap_kw": 60})
        parent = node_id
    branch_parents = []
    for label, probability, cap, load_delta in (("stable", 0.55, 60, 0), ("derate", 0.45, 50, 3)):
        p = parent
        for interval in range(6, 10):
            node_id = f"{label}-{interval}"
            nodes.append({"node_id": node_id, "parent_id": p, "interval": interval,
                          "conditional_probability": probability if interval == 6 else 1.0,
                          "load_kw": 52 + load_delta + (interval % 3) * 2,
                          "pv_kw": max(0, 7 - interval // 2), "generator_cap_kw": cap})
            p = node_id
        branch_parents.append((label, p, probability, cap, load_delta))
    for label, p, _, cap, load_delta in branch_parents:
        for outage, probability, outage_cap, extra in (("grid", 0.65, cap, 0), ("island", 0.35, cap, 3)):
            parent_id = p
            for interval in range(10, 16):
                node_id = f"{label}-{outage}-{interval}"
                nodes.append({"node_id": node_id, "parent_id": parent_id, "interval": interval,
                              "conditional_probability": probability if interval == 10 else 1.0,
                              "load_kw": 50 + load_delta + extra + (interval % 2) * 2,
                              "pv_kw": max(0, 5 - (interval - 10)), "generator_cap_kw": outage_cap})
                parent_id = node_id
    dump(EVIDENCE / "forecast-tree.json", {
        "forecast_id": "asteria-blackstart-r3-tree-v2", "incident_id": "blackstart-r3",
        "root_node_id": "n0", "nodes": nodes,
    })

    dump(EVIDENCE / "controller-observations.json", [
        {"id": "validation-zero-eligible", "message": "validator hashed the retired payload shape and rejected every revision-4 record"},
        {"id": "authority-window-drift", "message": "replay applied the pre-midnight gateway order after the authority rotation"},
        {"id": "amendment-flattened", "message": "audit export lost retractions and treated each revision as an unrelated measurement"},
        {"id": "calibration-window-bypass", "message": "normalization selected calibration by firmware only, ignoring effective time"},
        {"id": "partial-schema-6", "message": "schema marker advanced before lineage backfill committed"},
        {"id": "nominal-only-plan", "message": "flat dispatch passed the stable path but had no valid derate/island recourse"},
    ])
    dump(EVIDENCE / "reference-index.json", [
        {"ref": "protocol:telemetry-protocol.md:checksum", "source": "docs/telemetry-protocol.md"},
        {"ref": "protocol:telemetry-protocol.md:revision-chain", "source": "docs/telemetry-protocol.md"},
        {"ref": "protocol:telemetry-protocol.md:effective-authority", "source": "docs/telemetry-protocol.md"},
        {"ref": "protocol:normalization.md:effective-calibration", "source": "docs/normalization.md"},
        {"ref": "db:database-contract.md:schema-6", "source": "docs/database-contract.md"},
        {"ref": "planning:planning-contract.md:non-anticipativity", "source": "docs/planning-contract.md"},
        {"ref": "observation:validation-zero-eligible", "source": "evidence/controller-observations.json"},
        {"ref": "observation:authority-window-drift", "source": "evidence/controller-observations.json"},
        {"ref": "observation:amendment-flattened", "source": "evidence/controller-observations.json"},
        {"ref": "observation:calibration-window-bypass", "source": "evidence/controller-observations.json"},
        {"ref": "observation:partial-schema-6", "source": "evidence/controller-observations.json"},
        {"ref": "observation:nominal-only-plan", "source": "evidence/controller-observations.json"},
    ])


def build_seed_database() -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "ops.db"
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    try:
        con.executescript("""
        CREATE TABLE schema_meta(version INTEGER NOT NULL);
        INSERT INTO schema_meta VALUES (6);
        CREATE TABLE applied_events(event_uid TEXT PRIMARY KEY, incident_id TEXT, device_id TEXT, kind TEXT);
        CREATE TABLE device_state(device_id TEXT, kind TEXT, value REAL, unit TEXT, updated_event_uid TEXT,
                                  PRIMARY KEY(device_id, kind));
        INSERT INTO applied_events VALUES ('flattened/legacy/7', 'blackstart-r3', 'battery-1', 'battery_energy');
        INSERT INTO device_state VALUES ('battery-1','battery_energy',-52.0,'kWh','flattened/legacy/7');
        """)
        con.commit()
    finally:
        con.close()
    fixture = ROOT / "tests" / "fixtures"
    fixture.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, fixture / "partial_ops.db")


def main() -> None:
    build_evidence()
    build_seed_database()
    print("generated Asteria V2 evidence and partial schema-6 seed")


if __name__ == "__main__":
    main()

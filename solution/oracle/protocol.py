from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

CHECKSUM_FIELDS = (
    "incident_id", "device_id", "boot_id", "seq", "kind", "revision", "op",
    "target_revision", "raw_value", "raw_unit", "firmware", "quality", "device_time",
)
UNITS = {"battery_energy": "kWh", "generator_power": "kW", "feeder_load": "kW", "pv_power": "kW"}


def instant(value: str) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp must be UTC Z form")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp must be UTC")
    return parsed


def iter_records(root: str | Path) -> Iterable[dict[str, Any]]:
    for path in sorted((Path(root) / "gateways").glob("*.jsonl.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for line in handle:
                yield json.loads(line)


def checksum_for(row: dict[str, Any]) -> str:
    payload = {key: row[key] for key in CHECKSUM_FIELDS}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def is_eligible(row: dict[str, Any]) -> bool:
    try:
        if not all(key in row for key in CHECKSUM_FIELDS):
            return False
        seq, rev = row["seq"], row["revision"]
        if isinstance(seq, bool) or not isinstance(seq, int) or seq < 0:
            return False
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 0:
            return False
        instant(row["device_time"])
        if row["quality"] != "good" or checksum_for(row) != row.get("checksum"):
            return False
        if row["op"] == "upsert":
            value = row["raw_value"]
            return (
                isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(float(value)) and isinstance(row["raw_unit"], str)
                and row["target_revision"] == (None if rev == 0 else rev - 1)
            )
        if row["op"] == "retract":
            return rev > 0 and row["target_revision"] == rev - 1 and row["raw_value"] is None and row["raw_unit"] is None
        return False
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def logical_uid(row: dict[str, Any]) -> str:
    return "/".join(str(row[key]) for key in ("incident_id", "device_id", "boot_id", "seq", "kind"))


def revision_uid(row: dict[str, Any]) -> str:
    return f"{logical_uid(row)}/r{row['revision']}"


def _interval_match(rows: list[dict[str, Any]], when: str) -> dict[str, Any]:
    at = instant(when)
    matches = [row for row in rows if instant(row["valid_from"]) <= at < instant(row["valid_to"])]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one effective interval at {when}, got {len(matches)}")
    return matches[0]


def select_revisions(
    records: Iterable[dict[str, Any]], trust: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    all_rows = list(records)
    eligible = [row for row in all_rows if is_eligible(row)]
    trust_by_gateway: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in trust:
        trust_by_gateway[row["gateway"]].append(row)
    groups: dict[str, list[tuple[dict[str, Any], int]]] = defaultdict(list)
    for row in eligible:
        if row.get("gateway") not in trust_by_gateway:
            raise ValueError(f"eligible record uses unknown gateway {row.get('gateway')!r}")
        authority = _interval_match(trust_by_gateway[row["gateway"]], row["device_time"])
        groups[revision_uid(row)].append((row, int(authority["rank"])))

    selected: list[dict[str, Any]] = []
    for uid in sorted(groups):
        ranked = groups[uid]
        best_rank = min(rank for _, rank in ranked)
        best = [row for row, rank in ranked if rank == best_rank]
        payloads = {
            json.dumps({key: row[key] for key in CHECKSUM_FIELDS}, sort_keys=True, separators=(",", ":"))
            for row in best
        }
        if len(payloads) != 1:
            raise ValueError(f"same-rank conflict for {uid}")
        selected.append(sorted(best, key=lambda row: (row["gateway"], row.get("received_at", "")))[0])

    chain_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in selected:
        chain_groups[logical_uid(row)].append(row)
    for uid, chain in chain_groups.items():
        chain.sort(key=lambda row: row["revision"])
        if [row["revision"] for row in chain] != list(range(len(chain))):
            raise ValueError(f"non-contiguous revision chain for {uid}")
        if chain[0]["op"] != "upsert":
            raise ValueError(f"revision zero is not upsert for {uid}")
        if any(row["target_revision"] != row["revision"] - 1 for row in chain[1:]):
            raise ValueError(f"invalid target link for {uid}")

    return selected, {
        "total": len(all_rows), "rejected": len(all_rows) - len(eligible),
        "selected": len(selected), "superseded": len(eligible) - len(selected),
    }


def normalize_upsert(row: dict[str, Any], calibrations: list[dict[str, Any]]) -> dict[str, Any]:
    matches = [
        item for item in calibrations
        if item.get("device_id") == row["device_id"] and item.get("firmware") == row["firmware"]
        and instant(item["valid_from"]) <= instant(row["device_time"]) < instant(item["valid_to"])
    ]
    if len(matches) != 1:
        raise ValueError(f"expected one effective calibration for {revision_uid(row)}, got {len(matches)}")
    kind = row["kind"]
    if kind not in UNITS:
        raise ValueError(f"unknown measurement kind {kind!r}")
    value, unit = float(row["raw_value"]), row["raw_unit"]
    if unit == "W": value, unit = value / 1000.0, "kW"
    elif unit == "Wh": value, unit = value / 1000.0, "kWh"
    if unit != UNITS[kind]:
        raise ValueError(f"invalid unit {unit!r} for {kind!r}")
    result = dict(row)
    result.update(normalized_value=round(value * float(matches[0]["value_multiplier"]), 6), normalized_unit=unit)
    return result


def canonicalize(root: str | Path) -> dict[str, Any]:
    root = Path(root)
    trust = json.loads((root / "gateway-trust-history.json").read_text())
    calibrations = json.loads((root / "calibration-history.json").read_text())
    selected, counts = select_revisions(iter_records(root), trust)
    normalized_by_revision: dict[str, dict[str, Any]] = {}
    for row in selected:
        if row["op"] == "upsert":
            normalized_by_revision[revision_uid(row)] = normalize_upsert(row, calibrations)
    chains: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in selected:
        chains[logical_uid(row)].append(row)
    lineage, active = [], []
    for uid in sorted(chains):
        chain = sorted(chains[uid], key=lambda row: row["revision"])
        final = chain[-1]
        for row in chain:
            status = "superseded_revision"
            if final["op"] == "retract" and row["revision"] in {final["revision"], final["revision"] - 1}:
                status = "retracted"
            elif row is final:
                status = "active"
            norm = normalized_by_revision.get(revision_uid(row), {})
            lineage.append({**row, **norm, "logical_uid": uid, "revision_uid": revision_uid(row), "final_status": status})
        if final["op"] == "upsert":
            active.append({**normalized_by_revision[revision_uid(final)], "event_uid": revision_uid(final)})
    return {"lineage": lineage, "events": sorted(active, key=lambda row: row["event_uid"]), "counts": counts}

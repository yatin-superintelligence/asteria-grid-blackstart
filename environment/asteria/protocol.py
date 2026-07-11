"""Inherited replay protocol. Incident review found this implementation suspect."""
from __future__ import annotations
import gzip, hashlib, json, math
from pathlib import Path
from typing import Any, Iterable

CHECKSUM_FIELDS=("device_id","boot_id","seq","kind","raw_value","raw_unit","firmware","quality")

def iter_records(root: str|Path)->Iterable[dict[str,Any]]:
    for path in sorted((Path(root)/"gateways").glob("*.jsonl.gz")):
        with gzip.open(path,"rt",encoding="utf-8") as handle:
            for line in handle: yield json.loads(line)

def checksum_for(row:dict[str,Any])->str:
    payload={key:row[key] for key in CHECKSUM_FIELDS}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def is_eligible(row:dict[str,Any])->bool:
    try:
        return row.get("quality")=="good" and math.isfinite(float(row["raw_value"])) and checksum_for(row)==row.get("checksum")
    except (KeyError,TypeError,ValueError): return False

def event_uid(row:dict[str,Any])->str:
    return f"{row['device_id']}/{row['boot_id']}/{row['seq']}/{row['kind']}"

def select_records(records:Iterable[dict[str,Any]],trust:list[dict[str,Any]]):
    all_rows=list(records); good=[row for row in all_rows if is_eligible(row)]
    # Historical implementation flattens revisions and derives one global rank.
    rank={row["gateway"]:row["rank"] for row in trust if row["valid_from"]==min(x["valid_from"] for x in trust)}
    chosen={}
    for row in good:
        uid=event_uid(row); current=chosen.get(uid)
        if current is None or rank.get(row["gateway"],999)<rank.get(current["gateway"],999): chosen[uid]=row
    return list(chosen.values()),len(all_rows),len(all_rows)-len(good),len(good)-len(chosen)

def normalize_record(row:dict[str,Any],calibrations:list[dict[str,Any]])->dict[str,Any]:
    matches=[c for c in calibrations if c["device_id"]==row["device_id"] and c["firmware"]==row["firmware"]]
    value=float(row["raw_value"]); unit=row["raw_unit"]
    if unit=="W": value,unit=value/1000,"kW"
    elif unit=="Wh": value,unit=value/1000,"kWh"
    if len(matches)==1: value*=float(matches[0]["value_multiplier"])
    return {**row,"event_uid":event_uid(row),"normalized_value":round(value,6),"normalized_unit":unit}

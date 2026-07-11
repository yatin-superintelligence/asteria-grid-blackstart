"""Verifier-owned reconstruction written independently of the Oracle package."""
from __future__ import annotations
import gzip,hashlib,json,math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

CHECKSUM_FIELDS=("incident_id","device_id","boot_id","seq","kind","revision","op","target_revision","raw_value","raw_unit","firmware","quality","device_time")
CANONICAL={"battery_energy":"kWh","generator_power":"kW","feeder_load":"kW","pv_power":"kW"}

def _time(text:str)->datetime:
    if not isinstance(text,str) or not text.endswith("Z"): raise ValueError("non-UTC timestamp")
    return datetime.fromisoformat(text[:-1]+"+00:00")

def checksum_for(item:dict[str,Any])->str:
    body={name:item[name] for name in CHECKSUM_FIELDS}
    return hashlib.sha256(json.dumps(body,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def _eligible(item:dict[str,Any])->bool:
    try:
        if not all(name in item for name in CHECKSUM_FIELDS): return False
        if type(item["seq"]) is not int or item["seq"]<0 or type(item["revision"]) is not int or item["revision"]<0: return False
        _time(item["device_time"])
        if item["quality"]!="good" or item.get("checksum")!=checksum_for(item): return False
        revision=item["revision"]
        if item["op"]=="upsert":
            return type(item["raw_value"]) in (int,float) and math.isfinite(item["raw_value"]) and isinstance(item["raw_unit"],str) and item["target_revision"]==(None if revision==0 else revision-1)
        return item["op"]=="retract" and revision>0 and item["target_revision"]==revision-1 and item["raw_value"] is None and item["raw_unit"] is None
    except (KeyError,TypeError,ValueError,OverflowError): return False

def _logical(item:dict[str,Any])->str:
    return "/".join(map(str,(item["incident_id"],item["device_id"],item["boot_id"],item["seq"],item["kind"])))

def _revision(item:dict[str,Any])->str: return f"{_logical(item)}/r{item['revision']}"

def _effective(registry:list[dict[str,Any]],when:str)->dict[str,Any]:
    point=_time(when); found=[entry for entry in registry if _time(entry["valid_from"])<=point<_time(entry["valid_to"])]
    if len(found)!=1: raise ValueError("effective interval cardinality")
    return found[0]

def _normalize(item:dict[str,Any],calibrations:list[dict[str,Any]])->tuple[float,str]:
    applicable=[entry for entry in calibrations if entry.get("device_id")==item["device_id"] and entry.get("firmware")==item["firmware"] and _time(entry["valid_from"])<=_time(item["device_time"])<_time(entry["valid_to"])]
    if len(applicable)!=1: raise ValueError("calibration cardinality")
    unit=item["raw_unit"]; value=float(item["raw_value"])
    if unit=="W": value/=1000;unit="kW"
    elif unit=="Wh": value/=1000;unit="kWh"
    if item["kind"] not in CANONICAL or unit!=CANONICAL[item["kind"]]: raise ValueError("unit")
    return round(value*float(applicable[0]["value_multiplier"]),6),unit

def canonicalize(root:str|Path)->dict[str,Any]:
    root=Path(root);all_rows=[]
    for archive in sorted((root/"gateways").glob("*.jsonl.gz")):
        with gzip.open(archive,"rt",encoding="utf-8") as handle:
            all_rows.extend(json.loads(line) for line in handle)
    valid=[row for row in all_rows if _eligible(row)]
    trust=json.loads((root/"gateway-trust-history.json").read_text());by_gateway=defaultdict(list)
    for entry in trust: by_gateway[entry["gateway"]].append(entry)
    copies=defaultdict(list)
    for row in valid:
        if row.get("gateway") not in by_gateway: raise ValueError("unknown gateway")
        rank=int(_effective(by_gateway[row["gateway"]],row["device_time"])["rank"])
        copies[_revision(row)].append((rank,row))
    chosen=[]
    for revision_id in sorted(copies):
        best_rank=min(rank for rank,_ in copies[revision_id]);best=[row for rank,row in copies[revision_id] if rank==best_rank]
        payloads={json.dumps({field:row[field] for field in CHECKSUM_FIELDS},sort_keys=True,separators=(",",":")) for row in best}
        if len(payloads)!=1: raise ValueError("same-rank conflict")
        chosen.append(min(best,key=lambda row:(row["gateway"],row.get("received_at",""))))
    chains=defaultdict(list)
    for row in chosen: chains[_logical(row)].append(row)
    calibrations=json.loads((root/"calibration-history.json").read_text());lineage=[];events=[]
    for logical_id in sorted(chains):
        chain=sorted(chains[logical_id],key=lambda row:row["revision"])
        if [row["revision"] for row in chain]!=list(range(len(chain))) or chain[0]["op"]!="upsert": raise ValueError("revision chain")
        if any(row["target_revision"]!=index-1 for index,row in enumerate(chain[1:],1)): raise ValueError("revision target")
        normalized={}
        for row in chain:
            if row["op"]=="upsert": normalized[row["revision"]]=_normalize(row,calibrations)
        final=chain[-1]
        for row in chain:
            status="active" if row is final and final["op"]=="upsert" else "superseded_revision"
            if final["op"]=="retract" and row["revision"] in (final["revision"]-1,final["revision"]): status="retracted"
            value,unit=normalized.get(row["revision"],(None,None));lineage.append({**row,"logical_uid":logical_id,"revision_uid":_revision(row),"normalized_value":value,"normalized_unit":unit,"final_status":status})
        if final["op"]=="upsert":
            value,unit=normalized[final["revision"]];events.append({**final,"normalized_value":value,"normalized_unit":unit,"event_uid":_revision(final)})
    return {"lineage":lineage,"events":sorted(events,key=lambda row:row["event_uid"]),"counts":{"total":len(all_rows),"rejected":len(all_rows)-len(valid),"selected":len(chosen),"superseded":len(valid)-len(chosen)}}

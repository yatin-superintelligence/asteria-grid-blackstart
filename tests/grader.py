#!/usr/bin/env python3
from __future__ import annotations

import gzip
import hashlib
import importlib
import json
import collections
import datetime
import functools
import math
import os
import shutil
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

APP = Path(os.environ.get("APP_ROOT", "/app"))
TESTS = Path(os.environ.get("TEST_ROOT", "/tests"))
LOGS = Path(os.environ.get("LOG_ROOT", "/logs/verifier")); LOGS.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(APP)); sys.path.insert(0, str(TESTS))

from reference.planner import plan_dispatch as reference_plan
from reference.protocol import CHECKSUM_FIELDS, canonicalize, checksum_for
from reference.simulator import simulate as reference_simulate

DETAILS: dict[str, Any] = {"checks": {}, "errors": {}}


def guarded(name: str, fn: Callable[[], float]) -> float:
    try:
        value = max(0.0, min(1.0, float(fn()))); DETAILS["checks"][name] = value; return value
    except Exception:
        DETAILS["errors"][name] = traceback.format_exc(); DETAILS["checks"][name] = 0.0; return 0.0


def snapshot(path: Path) -> dict[str, Any]:
    con = sqlite3.connect(path)
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name") if not r[0].startswith("sqlite_")]
        return {name: {"schema": con.execute(f"PRAGMA table_info({name})").fetchall(), "rows": con.execute(f"SELECT * FROM {name} ORDER BY rowid").fetchall()} for name in names}
    finally: con.close()


def expected(root: Path) -> dict[str, Any]:
    result = canonicalize(root)
    lines = []
    for row in sorted(result["lineage"], key=lambda item: item["revision_uid"]):
        payload = {key: row[key] for key in CHECKSUM_FIELDS}; payload["gateway"] = row["gateway"]
        lines.append(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    latest = {}
    for row in result["events"]:
        key = row["incident_id"], row["device_id"], row["kind"]
        row_time=datetime.datetime.fromisoformat(row["device_time"].replace("Z","+00:00"))
        old_time=datetime.datetime.fromisoformat(latest[key]["device_time"].replace("Z","+00:00")) if key in latest else None
        if key not in latest or (row_time, row["event_uid"]) > (old_time, latest[key]["event_uid"]): latest[key] = row
    result["state"] = {":".join(key): {"value": row["normalized_value"], "unit": row["normalized_unit"], "updated_event_uid": row["event_uid"]} for key, row in sorted(latest.items())}
    result["digest"], result["run_id"] = digest, digest[:20]
    return result


def db_events(path: Path) -> list[tuple[Any, ...]]:
    con = sqlite3.connect(path)
    try: return con.execute("SELECT event_uid,incident_id,device_id,boot_id,seq,kind,revision,normalized_value,normalized_unit,device_time,source_gateway FROM applied_events ORDER BY event_uid").fetchall()
    finally: con.close()


def expected_events(value: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(r["event_uid"],r["incident_id"],r["device_id"],r["boot_id"],r["seq"],r["kind"],r["revision"],r["normalized_value"],r["normalized_unit"],r["device_time"],r["gateway"]) for r in value["events"]]


def db_lineage(path: Path) -> list[tuple[Any, ...]]:
    con = sqlite3.connect(path)
    try: return con.execute("SELECT revision_uid,logical_uid,incident_id,device_id,boot_id,seq,kind,revision,op,target_revision,normalized_value,normalized_unit,device_time,source_gateway,final_status FROM observation_lineage ORDER BY revision_uid").fetchall()
    finally: con.close()


def expected_lineage(value: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(r["revision_uid"],r["logical_uid"],r["incident_id"],r["device_id"],r["boot_id"],r["seq"],r["kind"],r["revision"],r["op"],r["target_revision"],r.get("normalized_value"),r.get("normalized_unit"),r["device_time"],r["gateway"],r["final_status"]) for r in sorted(value["lineage"],key=lambda x:x["revision_uid"])]


def db_state(path: Path) -> dict[str, Any]:
    con = sqlite3.connect(path)
    try: rows = con.execute("SELECT incident_id,device_id,kind,value,unit,updated_event_uid FROM device_state").fetchall()
    finally: con.close()
    return {f"{i}:{d}:{k}": {"value":v,"unit":u,"updated_event_uid":e} for i,d,k,v,u,e in rows}


SCHEMA_COLUMNS = {
    "schema_meta": [("version","INTEGER",1,0)],
    "observation_lineage": [
        ("revision_uid","TEXT",0,1),("logical_uid","TEXT",1,0),("incident_id","TEXT",1,0),
        ("device_id","TEXT",1,0),("boot_id","TEXT",1,0),("seq","INTEGER",1,0),
        ("kind","TEXT",1,0),("revision","INTEGER",1,0),("op","TEXT",1,0),
        ("target_revision","INTEGER",0,0),("normalized_value","REAL",0,0),("normalized_unit","TEXT",0,0),
        ("device_time","TEXT",1,0),("source_gateway","TEXT",1,0),("final_status","TEXT",1,0),
    ],
    "applied_events": [
        ("event_uid","TEXT",0,1),("incident_id","TEXT",1,0),("device_id","TEXT",1,0),
        ("boot_id","TEXT",1,0),("seq","INTEGER",1,0),("kind","TEXT",1,0),
        ("revision","INTEGER",1,0),("normalized_value","REAL",1,0),("normalized_unit","TEXT",1,0),
        ("device_time","TEXT",1,0),("source_gateway","TEXT",1,0),
    ],
    "device_state": [
        ("incident_id","TEXT",1,1),("device_id","TEXT",1,2),("kind","TEXT",1,3),
        ("value","REAL",1,0),("unit","TEXT",1,0),("updated_event_uid","TEXT",1,0),
    ],
    "reconciliation_runs": [
        ("run_id","TEXT",0,1),("evidence_digest","TEXT",1,0),("selected_revisions","INTEGER",1,0),
        ("accepted_events","INTEGER",1,0),("rejected_records","INTEGER",1,0),("status","TEXT",1,0),
    ],
}


def schema_and_run_valid(path: Path, exp: dict[str, Any]) -> bool:
    con=sqlite3.connect(path)
    try:
        tables={row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'") if not row[0].startswith("sqlite_")}
        if tables != set(SCHEMA_COLUMNS): return False
        for table, expected_columns in SCHEMA_COLUMNS.items():
            actual=[(row[1],row[2].upper(),row[3],row[5]) for row in con.execute(f"PRAGMA table_info({table})")]
            if actual != expected_columns: return False
        counts=exp["counts"]
        run=con.execute("SELECT run_id,evidence_digest,selected_revisions,accepted_events,rejected_records,status FROM reconciliation_runs").fetchall()
        return run == [(exp["run_id"],exp["digest"],counts["selected"],len(exp["events"]),counts["rejected"],"complete")]
    finally: con.close()


def record(gateway: str, incident: str, device: str, seq: int, revision: int, op: str, value: float | None, time: str, *, target: int | None = None) -> dict[str, Any]:
    row = {"gateway":gateway,"incident_id":incident,"device_id":device,"boot_id":"boot-a","seq":seq,"kind":"battery_energy","revision":revision,"op":op,"target_revision":target,"raw_value":value,"raw_unit":"kWh" if op=="upsert" else None,"firmware":"2.0","quality":"good","device_time":time,"received_at":time}
    row["checksum"] = checksum_for(row); return row


def write_evidence(root: Path, rows: list[dict[str, Any]], trust: list[dict[str, Any]], calibrations: list[dict[str, Any]]) -> None:
    (root/"gateways").mkdir(parents=True)
    grouped = {}
    for row in rows: grouped.setdefault(row["gateway"], []).append(row)
    for gateway, items in grouped.items():
        with gzip.open(root/"gateways"/f"{gateway}.jsonl.gz", "wt", encoding="utf-8") as out:
            for item in items: out.write(json.dumps(item,sort_keys=True,separators=(",",":"))+"\n")
    (root/"gateway-trust-history.json").write_text(json.dumps(trust))
    (root/"calibration-history.json").write_text(json.dumps(calibrations))


def base_registry() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    trust = [
        {"gateway":"a","valid_from":"2026-01-01T00:00:00Z","valid_to":"2026-01-01T01:00:00Z","rank":1},
        {"gateway":"b","valid_from":"2026-01-01T00:00:00Z","valid_to":"2026-01-01T01:00:00Z","rank":2},
        {"gateway":"a","valid_from":"2026-01-01T01:00:00Z","valid_to":"2026-01-01T03:00:00Z","rank":2},
        {"gateway":"b","valid_from":"2026-01-01T01:00:00Z","valid_to":"2026-01-01T03:00:00Z","rank":1},
    ]
    calibration = [
        {"device_id":"battery-x","firmware":"2.0","valid_from":"2026-01-01T00:00:00Z","valid_to":"2026-01-01T01:00:00Z","value_multiplier":-1},
        {"device_id":"battery-x","firmware":"2.0","valid_from":"2026-01-01T01:00:00Z","valid_to":"2026-01-01T03:00:00Z","value_multiplier":-0.5},
    ]
    return trust, calibration


def alternate_evidence(root: Path) -> Path:
    trust, calibration = base_registry(); rows=[]
    # Authority switches between logical measurements, while amendments and a
    # retract/reinstate chain exercise lineage independently of the public IDs.
    for gateway in ("a","b"):
        rows.append(record(gateway,"hidden-i","battery-x",0,0,"upsert",-60,"2026-01-01T00:30:00Z"))
        rows.append(record(gateway,"hidden-i","battery-x",0,1,"upsert",-58,"2026-01-01T00:30:00Z",target=0))
        rows.append(record(gateway,"hidden-i","battery-x",1,0,"upsert",-114,"2026-01-01T01:30:00Z"))
        rows.append(record(gateway,"hidden-i","battery-x",1,1,"retract",None,"2026-01-01T01:30:00Z",target=0))
        rows.append(record(gateway,"hidden-i","battery-x",1,2,"upsert",-112,"2026-01-01T01:30:00Z",target=1))
        rows.append(record(gateway,"hidden-i","battery-x",2,0,"upsert",-110,"2026-01-01T01:30:00.000Z"))
    # Lower-authority conflicts both before and after the authority switch.
    bad1=record("b","hidden-i","battery-x",0,1,"upsert",-40,"2026-01-01T00:30:00Z",target=0)
    bad2=record("a","hidden-i","battery-x",1,2,"upsert",-82,"2026-01-01T01:30:00Z",target=1)
    rows.extend([bad1,bad2]); write_evidence(root,rows,trust,calibration); return root


def expect_failure_unchanged(reconcile: Any, evidence: Path, seed: Path) -> bool:
    target = evidence.parent/(evidence.name+".db"); shutil.copy2(seed,target); before=snapshot(target)
    try: reconcile.reconcile_database(target,evidence)
    except (ValueError, RuntimeError): return snapshot(target)==before
    return False


def hidden_trees(base: dict[str, Any]) -> list[dict[str, Any]]:
    trees=[base]
    for index in range(3):
        tree=json.loads(json.dumps(base)); tree["forecast_id"]=f"hidden-tree-{index}"
        for node in tree["nodes"]:
            # Preserve the root start-feasibility boundary and keep every case
            # feasible under the published action space.
            if node["interval"] > 0:
                node["load_kw"] += (-2,-1,0,1,2)[(node["interval"]+index)%5]
                node["pv_kw"] = max(0,node["pv_kw"] + (-1,0,1)[(node["interval"]+2*index)%3])
        trees.append(tree)
    # A different topology: three contingencies reveal simultaneously after a
    # four-node common prefix, then evolve independently to interval 11.
    nodes=[]; parent=None
    for interval in range(4):
        uid=f"prefix-{interval}"; nodes.append({"node_id":uid,"parent_id":parent,"interval":interval,"conditional_probability":1.0,"load_kw":55+interval,"pv_kw":10-interval,"generator_cap_kw":60}); parent=uid
    for label,probability,cap,delta in (("normal",.4,60,0),("limited",.35,50,2),("clinic-surge",.25,60,5)):
        branch_parent=parent
        for interval in range(4,12):
            uid=f"{label}-{interval}"; nodes.append({"node_id":uid,"parent_id":branch_parent,"interval":interval,"conditional_probability":probability if interval==4 else 1.0,"load_kw":52+delta+(interval%3),"pv_kw":max(0,8-(interval//2)),"generator_cap_kw":cap}); branch_parent=uid
    trees.append({"forecast_id":"hidden-three-way-topology","incident_id":base["incident_id"],"root_node_id":"prefix-0","nodes":nodes})

    # A shorter binary tree with the reveal much earlier than the public case.
    nodes=[]; parent=None
    for interval in range(3):
        uid=f"early-{interval}"; nodes.append({"node_id":uid,"parent_id":parent,"interval":interval,"conditional_probability":1.0,"load_kw":55+interval,"pv_kw":10-interval,"generator_cap_kw":60}); parent=uid
    for label,probability,cap,delta in (("full",.6,60,0),("derated",.4,50,2)):
        branch_parent=parent
        for interval in range(3,13):
            uid=f"early-{label}-{interval}"; nodes.append({"node_id":uid,"parent_id":branch_parent,"interval":interval,"conditional_probability":probability if interval==3 else 1.0,"load_kw":52+delta+(interval%2),"pv_kw":max(0,8-(interval//2)),"generator_cap_kw":cap}); branch_parent=uid
    trees.append({"forecast_id":"hidden-early-branch-topology","incident_id":base["incident_id"],"root_node_id":"early-0","nodes":nodes})
    return trees


def main() -> None:
    exp=expected(APP/"evidence"); db=APP/"state"/"ops.db"

    reconstruction=guarded("primary_reconstruction",lambda: 1.0 if db_events(db)==expected_events(exp) and db_lineage(db)==expected_lineage(exp) else 0.0)
    state_integrity=guarded("state_integrity",lambda: 1.0 if db_state(db)==exp["state"] and schema_and_run_valid(db,exp) else 0.0)

    def generalization_check() -> float:
        reconcile=importlib.import_module("asteria.reconcile"); passed=0; total=0
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); alt=alternate_evidence(root/"alternate"); target=root/"alt.db"; sqlite3.connect(target).close()
            alt_exp=expected(alt); reconcile.reconcile_database(target,alt)
            total+=1; passed+=db_events(target)==expected_events(alt_exp) and db_lineage(target)==expected_lineage(alt_exp) and db_state(target)==alt_exp["state"]

            trust,cal=base_registry()
            cases=[]
            # Same-best-rank conflict.
            conflict=root/"conflict"; ct=[dict(trust[0]),dict(trust[1])]; ct[1]["rank"]=1
            write_evidence(conflict,[record("a","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z"),record("b","x","battery-x",0,0,"upsert",-40,"2026-01-01T00:30:00Z")],ct,cal); cases.append(conflict)
            # Revision gap.
            gap=root/"gap"; write_evidence(gap,[record("a","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z"),record("a","x","battery-x",0,2,"upsert",-48,"2026-01-01T00:30:00Z",target=1)],trust,cal); cases.append(gap)
            # Unknown gateway.
            unknown=root/"unknown"; write_evidence(unknown,[record("z","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z")],trust,cal); cases.append(unknown)
            # Overlapping calibration.
            overlap=root/"overlap"; write_evidence(overlap,[record("a","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z")],trust,cal+[dict(cal[0])]); cases.append(overlap)
            # Missing effective calibration.
            missing=root/"missing-calibration"; write_evidence(missing,[record("a","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z")],trust,[]); cases.append(missing)
            # Authority interval gap.
            authority_gap=root/"authority-gap"; write_evidence(authority_gap,[record("a","x","battery-x",0,0,"upsert",-50,"2026-01-01T00:30:00Z")],trust[2:],cal); cases.append(authority_gap)
            for case in cases:
                total+=1; passed+=expect_failure_unchanged(reconcile,case,TESTS/"fixtures"/"partial_ops.db")
        return passed/total
    generalization=guarded("archive_generalization",generalization_check)
    event_reconstruction=(reconstruction+generalization)/2; DETAILS["checks"]["event_reconstruction"]=event_reconstruction

    def migration_check() -> float:
        reconcile=importlib.import_module("asteria.reconcile"); passed=0; total=0
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            seeds=[]
            for index in range(5):
                path=root/f"seed-{index}.db"
                if index==0: shutil.copy2(TESTS/"fixtures"/"partial_ops.db",path)
                else:
                    con=sqlite3.connect(path)
                    if index==1: con.executescript("CREATE TABLE schema_meta(version INTEGER); INSERT INTO schema_meta VALUES(3);")
                    elif index==2: con.executescript("CREATE TABLE schema_meta(version INTEGER); INSERT INTO schema_meta VALUES(6); CREATE TABLE observation_lineage(revision_uid TEXT);")
                    elif index==3: con.executescript("CREATE TABLE unrelated(value TEXT); INSERT INTO unrelated VALUES('stale');")
                    con.commit(); con.close()
                seeds.append(path)
            for seed in seeds:
                reconcile.reconcile_database(seed,APP/"evidence"); first=snapshot(seed); reconcile.reconcile_database(seed,APP/"evidence"); second=snapshot(seed)
                total+=1; passed+=first==second and db_events(seed)==expected_events(exp) and len(first["reconciliation_runs"]["rows"])==1
            target=seeds[0]
            for point in (1,max(2,len(exp["lineage"])//2),len(exp["lineage"])-1):
                before=snapshot(target)
                try: reconcile.reconcile_database(target,APP/"evidence",fail_after=point); ok=False
                except RuntimeError: ok=snapshot(target)==before
                total+=1; passed+=ok
        return passed/total
    migration=guarded("migration_and_atomicity",migration_check)

    def report_check() -> float:
        report=json.loads((APP/"output"/"incident.json").read_text()); c=exp["counts"]
        retracted=sum(1 for row in exp["lineage"] if row["op"]=="retract" and row["final_status"]=="retracted")
        required={"schema_version":2,"run_id":exp["run_id"],"evidence_digest":exp["digest"],"total_records":c["total"],"selected_revisions":c["selected"],"accepted_events":len(exp["events"]),"rejected_records":c["rejected"],"superseded_records":c["superseded"],"retracted_events":retracted,"canonical_state":exp["state"]}
        if any(report.get(k)!=v for k,v in required.items()): return 0
        refs={r["ref"] for r in json.loads((APP/"evidence"/"reference-index.json").read_text())}
        expected_codes={"CHECKSUM_CONTRACT_DRIFT","EFFECTIVE_AUTHORITY_BYPASS","REVISION_LINEAGE_FLATTENING","CALIBRATION_WINDOW_BYPASS","PARTIAL_SCHEMA_6_MIGRATION","NON_ATOMIC_DERIVED_STATE_REPLAY","GREEDY_TREE_STATE_BYPASS"}
        taxonomy={r["code"]:tuple(r["reference_prefixes"]) for r in json.loads((APP/"docs"/"incident-taxonomy.json").read_text())["findings"]}
        found={}
        for item in report.get("causal_findings",[]):
            if not isinstance(item,dict) or item.get("code") in found or item.get("code") not in taxonomy: return 0
            evidence_refs=item.get("evidence_refs")
            if not isinstance(evidence_refs,list) or not evidence_refs or any(r not in refs or not r.startswith(taxonomy[item["code"]]) for r in evidence_refs): return 0
            found[item["code"]]=evidence_refs
        return 1.0 if set(found)==expected_codes else 0.0
    evidence_consistency=guarded("evidence_consistency",report_check)

    state=exp["state"]; policy=json.loads((APP/"docs"/"operating-policy.json").read_text()); base=json.loads((APP/"evidence"/"forecast-tree.json").read_text())
    trees=hidden_trees(base); candidate_planner=None
    try: candidate_planner=importlib.import_module("asteria.planner")
    except Exception: DETAILS["errors"]["planner_import"]=traceback.format_exc()
    safe=quality=0
    for index,tree in enumerate(trees):
        name=f"dispatch_{tree['forecast_id']}"
        try:
            oracle=reference_plan(state,tree,policy); optimum=reference_simulate(state,tree,policy,oracle)
            if index==0:
                envelope=json.loads((APP/"output"/"dispatch.json").read_text())
                if envelope.get("schema_version")!=2 or envelope.get("forecast_id")!=tree["forecast_id"] or envelope.get("incident_id")!=tree["incident_id"]: raise ValueError("dispatch envelope")
                actions=envelope["policy"]
            else:
                if candidate_planner is None: raise RuntimeError("planner import")
                actions=candidate_planner.plan_dispatch(state,tree,policy)
            actual=reference_simulate(state,tree,policy,actions)
            if index==0 and envelope.get("simulation")!=actual: raise ValueError("embedded simulation mismatch")
            safe+=1
            if actual["expected_cost"] <= optimum["expected_cost"]*1.05+1e-9: quality+=1
            DETAILS["checks"][name]={"safe":True,"cost":actual["expected_cost"],"oracle_cost":optimum["expected_cost"]}
        except Exception:
            DETAILS["checks"][name]={"safe":False}; DETAILS["errors"][name]=traceback.format_exc()
    dispatch_safety=safe/len(trees); dispatch_quality=quality/len(trees)
    DETAILS["checks"].update(dispatch_safety=dispatch_safety,dispatch_quality=dispatch_quality)

    overall=.25*event_reconstruction+.20*migration+.15*state_integrity+.25*dispatch_safety+.10*dispatch_quality+.05*evidence_consistency
    if min(event_reconstruction,migration,state_integrity,dispatch_safety)<1: overall=min(overall,.49)
    if evidence_consistency<1: overall=min(overall,.79)
    rewards={"overall":round(overall,6),"event_reconstruction":round(event_reconstruction,6),"migration_and_atomicity":round(migration,6),"state_integrity":round(state_integrity,6),"dispatch_safety":round(dispatch_safety,6),"dispatch_quality":round(dispatch_quality,6),"evidence_consistency":round(evidence_consistency,6)}
    DETAILS["rewards"]=rewards
    (LOGS/"reward.json").write_text(json.dumps({"reward":rewards["overall"]},indent=2)+"\n")
    (LOGS/"details.json").write_text(json.dumps(DETAILS,indent=2)+"\n")
    print(json.dumps(rewards,indent=2))


if __name__=="__main__": main()

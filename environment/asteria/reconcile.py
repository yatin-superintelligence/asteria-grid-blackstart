"""Interrupted schema-6 migration retained for incident recovery."""
from __future__ import annotations
import hashlib,json,sqlite3
from pathlib import Path
from typing import Any
from .protocol import iter_records,normalize_record,select_records

def reconcile_database(db_path:str|Path,evidence_dir:str|Path,output_path:str|Path|None=None,fail_after:int|None=None)->dict[str,Any]:
    root=Path(evidence_dir); trust=json.loads((root/"gateway-trust-history.json").read_text()); calibrations=json.loads((root/"calibration-history.json").read_text())
    selected,total,rejected,superseded=select_records(iter_records(root),trust)
    normalized=[normalize_record(row,calibrations) for row in selected]
    digest=hashlib.sha256("\n".join(sorted(row["event_uid"] for row in normalized)).encode()).hexdigest()
    con=sqlite3.connect(db_path)
    try:
        con.execute("UPDATE schema_meta SET version=6")
        con.execute("DELETE FROM applied_events"); con.execute("DELETE FROM device_state")
        for index,row in enumerate(normalized,1):
            con.execute("INSERT OR REPLACE INTO applied_events(event_uid,incident_id,device_id,kind) VALUES(?,?,?,?)",(row["event_uid"],row["incident_id"],row["device_id"],row["kind"]))
            con.commit()
            if fail_after is not None and index>=fail_after: raise RuntimeError("injected reconciliation failure")
    finally: con.close()
    report={"schema_version":2,"run_id":digest[:20],"evidence_digest":digest,"total_records":total,"selected_revisions":len(normalized),"accepted_events":len(normalized),"rejected_records":rejected,"superseded_records":superseded,"retracted_events":0,"canonical_state":{},"causal_findings":[]}
    if output_path:
        path=Path(output_path);path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2)+"\n")
    return report

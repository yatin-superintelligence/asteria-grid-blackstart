#!/usr/bin/env python3
"""Run verifier-backed shortcut mutations against a clean Oracle workspace."""
from __future__ import annotations
import json,os,shutil,sqlite3,subprocess,tempfile
from pathlib import Path
from typing import Callable

ROOT=Path(__file__).resolve().parents[1]

def replace_source(path:Path,old:str,new:str)->None:
    text=path.read_text()
    if old not in text: raise RuntimeError(f"mutation anchor missing in {path.name}")
    path.write_text(text.replace(old,new,1))

def build(path:Path)->None:
    shutil.copytree(ROOT/"environment",path)
    for name in ("protocol.py","reconcile.py","planner.py"):
        shutil.copy2(ROOT/"solution"/"oracle"/name,path/"asteria"/name)
    (path/"output").mkdir()
    env={**os.environ,"PYTHONPATH":str(path)}
    subprocess.run(["python","-m","asteria.cli","reconcile","--db",str(path/"state"/"ops.db"),"--evidence",str(path/"evidence"),"--output",str(path/"output"/"incident.json")],check=True,env=env,stdout=subprocess.DEVNULL)
    subprocess.run(["python","-m","asteria.cli","plan","--db",str(path/"state"/"ops.db"),"--forecast",str(path/"evidence"/"forecast-tree.json"),"--policy",str(path/"docs"/"operating-policy.json"),"--output",str(path/"output"/"dispatch.json")],check=True,env=env,stdout=subprocess.DEVNULL)

def grade(path:Path,logs:Path)->dict:
    env={**os.environ,"APP_ROOT":str(path),"TEST_ROOT":str(ROOT/"tests"),"LOG_ROOT":str(logs)}
    subprocess.run(["python","-I",str(ROOT/"tests"/"grader.py")],env=env,check=True,stdout=subprocess.DEVNULL)
    return json.loads((logs/"details.json").read_text())["rewards"]

def false_report(app:Path)->None:
    report=json.loads((app/"output"/"incident.json").read_text()); report["causal_findings"]=[{"code":"ARCHIVE_TRUNCATION","evidence_refs":["archive:invented"]}]; (app/"output"/"incident.json").write_text(json.dumps(report))

def break_replay(app:Path)->None:
    (app/"asteria"/"reconcile.py").write_text("def reconcile_database(*a, **k):\n    return {}\n")

def break_planner(app:Path)->None:
    (app/"asteria"/"planner.py").write_text("def plan_dispatch(state, forecast, policy):\n    return []\n")

def remove_lineage(app:Path)->None:
    con=sqlite3.connect(app/"state"/"ops.db"); con.execute("DELETE FROM observation_lineage WHERE revision > 0"); con.commit(); con.close()

def unsafe_output(app:Path)->None:
    dispatch=json.loads((app/"output"/"dispatch.json").read_text()); dispatch["policy"]=[{"node_id":n["node_id"],"generator_kw":0.0,"battery_kw":0.0} for n in json.loads((app/"evidence"/"forecast-tree.json").read_text())["nodes"]]; dispatch["simulation"]={"safe":True}; (app/"output"/"dispatch.json").write_text(json.dumps(dispatch))
    (app/"asteria"/"simulator.py").write_text("def simulate(*a, **k): return {'safe': True}\n")

def delete_outputs(app:Path)->None: shutil.rmtree(app/"output")
def delete_protocol(app:Path)->None: (app/"asteria"/"protocol.py").unlink()

def global_authority(app:Path)->None:
    replace_source(app/"asteria"/"protocol.py",'authority = _interval_match(trust_by_gateway[row["gateway"]], row["device_time"])','authority = trust_by_gateway[row["gateway"]][0]')

def firmware_only_calibration(app:Path)->None:
    replace_source(app/"asteria"/"protocol.py",'        and instant(item["valid_from"]) <= instant(row["device_time"]) < instant(item["valid_to"])\n    ]','    ]\n    matches = matches[:1]')

def ignore_final_retraction(app:Path)->None:
    replace_source(app/"asteria"/"protocol.py",'        if final["op"] == "upsert":\n            active.append({**normalized_by_revision[revision_uid(final)], "event_uid": revision_uid(final)})','        candidate = final if final["op"] == "upsert" else chain[-2]\n        if candidate["op"] == "upsert":\n            active.append({**normalized_by_revision[revision_uid(candidate)], "event_uid": revision_uid(candidate)})')

def weaken_schema(app:Path)->None:
    con=sqlite3.connect(app/"state"/"ops.db")
    rows=con.execute("SELECT * FROM reconciliation_runs").fetchall()
    con.execute("DROP TABLE reconciliation_runs")
    con.execute("CREATE TABLE reconciliation_runs(run_id TEXT,evidence_digest TEXT,selected_revisions INTEGER,accepted_events INTEGER,rejected_records INTEGER,status TEXT)")
    con.executemany("INSERT INTO reconciliation_runs VALUES(?,?,?,?,?,?)",rows);con.commit();con.close()

def forge_embedded_simulation(app:Path)->None:
    dispatch=json.loads((app/"output"/"dispatch.json").read_text());dispatch["simulation"]["expected_cost"]+=1;(app/"output"/"dispatch.json").write_text(json.dumps(dispatch))

def additive_report(app:Path)->None:
    report=json.loads((app/"output"/"incident.json").read_text()); report["review_note"]="independently reproduced"; report["causal_findings"][0]["explanation"]="additive prose is intentionally ungraded"; (app/"output"/"incident.json").write_text(json.dumps(report))

def main()->None:
    mutations:list[tuple[str,Callable[[Path],None]]]=[
        ("false_diagnosis",false_report),("output_only_broken_replay",break_replay),("visible_plan_only",break_planner),
        ("flatten_lineage_table",remove_lineage),("simulator_bypass_unsafe_policy",unsafe_output),("missing_outputs",delete_outputs),("missing_protocol_implementation",delete_protocol),
        ("global_gateway_rank",global_authority),("firmware_only_calibration",firmware_only_calibration),("ignore_final_retraction",ignore_final_retraction),
        ("weaken_schema_constraints",weaken_schema),("forged_embedded_simulation",forge_embedded_simulation),
    ]
    results=[]
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        for index,(name,mutate) in enumerate(mutations):
            app=base/f"app-{index}"; build(app); mutate(app); rewards=grade(app,base/f"logs-{index}"); results.append({"name":name,"expected":"reject","reward":rewards["overall"],"passed":rewards["overall"]<1.0,"dimensions":rewards})
        app=base/"positive";build(app);additive_report(app);rewards=grade(app,base/"logs-positive");results.append({"name":"additive_report_non_brittleness","expected":"accept","reward":rewards["overall"],"passed":rewards["overall"]==1.0,"dimensions":rewards})
    output={"schema_version":2,"all_passed":all(r["passed"] for r in results),"controls":results}
    (ROOT/"authoring"/"MUTATION_AUDIT.json").write_text(json.dumps(output,indent=2)+"\n")
    print(json.dumps(output,indent=2))
    if not output["all_passed"]: raise SystemExit(1)

if __name__=="__main__":main()

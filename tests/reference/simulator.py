"""Verifier simulator using node reach probabilities and topological state flow."""
from __future__ import annotations
from typing import Any

class SafetyViolation(ValueError): pass

def _setpoint(value:Any,allowed:list[float],name:str)->float:
    if type(value) not in (int,float): raise SafetyViolation(f"{name} type")
    for candidate in allowed:
        if abs(float(value)-float(candidate))<=1e-9:return float(candidate)
    raise SafetyViolation(f"{name} setpoint")

def simulate(state:dict[str,Any],forecast:dict[str,Any],policy:dict[str,Any],plan:list[dict[str,Any]])->dict[str,Any]:
    rows={node["node_id"]:node for node in forecast["nodes"]}
    if len(rows)!=len(forecast["nodes"]) or forecast["root_node_id"] not in rows: raise SafetyViolation("tree identity")
    children={uid:[] for uid in rows}
    for uid,node in rows.items():
        parent=node["parent_id"]
        if parent is not None:
            if parent not in rows: raise SafetyViolation("parent")
            children[parent].append(uid)
    if len(plan)!=len(rows):raise SafetyViolation("policy length")
    actions={}
    for action in plan:
        if not isinstance(action,dict) or set(action)!={"node_id","generator_kw","battery_kw"}:raise SafetyViolation("action contract")
        uid=action["node_id"]
        if uid not in rows or uid in actions:raise SafetyViolation("action identity")
        actions[uid]=action
    if set(actions)!=set(rows):raise SafetyViolation("missing action")
    battery,generator=policy["battery"],policy["generator"];dt=float(policy["interval_hours"]);incident=forecast["incident_id"]
    initial=(float(state[f"{incident}:battery-1:battery_energy"]["value"]),float(state[f"{incident}:generator-1:generator_power"]["value"]),int(generator["initial_off_intervals"]))
    if initial[1]>0:initial=(initial[0],initial[1],int(generator["initial_on_intervals"]))
    incoming={forecast["root_node_id"]:initial};reach={forecast["root_node_id"]:1.0};trace=[];expected_cost=0.0
    for uid in sorted(rows,key=lambda key:(int(rows[key]["interval"]),key)):
        if uid not in incoming:raise SafetyViolation("disconnected tree")
        energy,previous,duration=incoming[uid];node=rows[uid];action=actions[uid]
        gen=_setpoint(action["generator_kw"],generator["allowed_setpoints_kw"],"generator");batt=_setpoint(action["battery_kw"],battery["allowed_setpoints_kw"],"battery")
        if gen>float(node["generator_cap_kw"])+1e-9:raise SafetyViolation("generator cap")
        old_on,new_on=previous>0,gen>0
        if new_on and not old_on:
            if duration<int(generator["min_down_intervals"]) or abs(gen-float(generator["min_kw"]))>1e-9:raise SafetyViolation("start")
        elif old_on and not new_on:
            if duration<int(generator["min_up_intervals"]):raise SafetyViolation("minimum up")
        elif new_on and abs(gen-previous)>float(generator["ramp_kw_per_interval"])+1e-9:raise SafetyViolation("ramp")
        next_duration=duration+1 if old_on==new_on else 1
        supply=float(node["pv_kw"])+gen+batt
        if supply+1e-9<float(node["load_kw"]):raise SafetyViolation("protected load")
        next_energy=energy-batt*dt
        if not float(battery["min_energy_kwh"])-1e-9<=next_energy<=float(battery["max_energy_kwh"])+1e-9:raise SafetyViolation("battery bound")
        step=gen*dt*float(generator["fuel_cost_per_kwh"])+abs(batt)*dt*float(battery["throughput_cost_per_kwh"])
        if new_on and not old_on:step+=float(generator["start_cost"])
        expected_cost+=reach[uid]*step
        trace.append({"node_id":uid,"battery_energy_kwh":round(next_energy,6),"curtailed_kw":round(max(0.0,supply-float(node["load_kw"])),6)})
        if children[uid]:
            probability=sum(float(rows[child]["conditional_probability"]) for child in children[uid])
            if abs(probability-1.0)>1e-9:raise SafetyViolation("child probability")
            for child in children[uid]:
                incoming[child]=(next_energy,gen,next_duration);reach[child]=reach[uid]*float(rows[child]["conditional_probability"])
        else:
            if next_energy<float(battery["final_reserve_kwh"])-1e-9:raise SafetyViolation("terminal reserve")
            if new_on and next_duration<int(generator["min_up_intervals"]):raise SafetyViolation("terminal minimum up")
    return {"safe":True,"expected_cost":round(expected_cost,6),"node_count":len(rows),"trace":sorted(trace,key=lambda row:row["node_id"])}

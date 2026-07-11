"""Exact verifier dynamic program over information-tree nodes."""
from __future__ import annotations
from functools import cache
from typing import Any

def plan_dispatch(state:dict[str,Any],forecast:dict[str,Any],policy:dict[str,Any])->list[dict[str,Any]]:
    node={row["node_id"]:row for row in forecast["nodes"]};descendants={uid:[] for uid in node};roots=[]
    for uid,row in node.items():
        parent=row["parent_id"]
        if parent is None:roots.append(uid)
        else:
            if parent not in node or int(row["interval"])!=int(node[parent]["interval"])+1:raise ValueError("tree")
            descendants[parent].append(uid)
    root=forecast["root_node_id"]
    if roots!=[root]:raise ValueError("root")
    for uid,kids in descendants.items():
        if kids and abs(sum(float(node[k]["conditional_probability"]) for k in kids)-1)>1e-9:raise ValueError("probabilities")
    battery,generator=policy["battery"],policy["generator"];step_hours=float(policy["interval_hours"])
    if abs(step_hours-.25)>1e-12:raise ValueError("interval")
    incident=forecast["incident_id"];energy=float(state[f"{incident}:battery-1:battery_energy"]["value"]);initial_output=int(round(float(state[f"{incident}:generator-1:generator_power"]["value"])))
    initial_age=int(generator["initial_on_intervals"] if initial_output else generator["initial_off_intervals"])

    def transition(old:int,age:int,new:int)->bool:
        if old==0 and new>0:return age>=int(generator["min_down_intervals"]) and new==int(generator["min_kw"])
        if old>0 and new==0:return age>=int(generator["min_up_intervals"])
        return new==0 or abs(new-old)<=int(generator["ramp_kw_per_interval"])

    @cache
    def optimize(uid:str,ticks:int,old:int,age:int):
        best=None;row=node[uid]
        for generator_kw in map(int,generator["allowed_setpoints_kw"]):
            if generator_kw>float(row["generator_cap_kw"])+1e-9 or not transition(old,age,generator_kw):continue
            for battery_kw in map(int,battery["allowed_setpoints_kw"]):
                if float(row["pv_kw"])+generator_kw+battery_kw+1e-9<float(row["load_kw"]):continue
                next_ticks=ticks-battery_kw;next_energy=next_ticks*.25
                if not float(battery["min_energy_kwh"])-1e-9<=next_energy<=float(battery["max_energy_kwh"])+1e-9:continue
                same=(old>0)==(generator_kw>0);next_age=age+1 if same else 1
                next_age=min(next_age,int(generator["min_up_intervals"] if generator_kw else generator["min_down_intervals"]))
                local=generator_kw*step_hours*float(generator["fuel_cost_per_kwh"])+abs(battery_kw)*step_hours*float(battery["throughput_cost_per_kwh"])
                if old==0 and generator_kw>0:local+=float(generator["start_cost"])
                selected=[(uid,generator_kw,battery_kw)];value=local;valid=True
                if descendants[uid]:
                    for child in sorted(descendants[uid]):
                        branch=optimize(child,next_ticks,generator_kw,next_age)
                        if branch is None:valid=False;break
                        value+=float(node[child]["conditional_probability"])*branch[0];selected.extend(branch[1])
                elif next_energy<float(battery["final_reserve_kwh"])-1e-9 or (generator_kw>0 and next_age<int(generator["min_up_intervals"])):continue
                if not valid:continue
                candidate=(round(value,12),tuple(sorted(selected)))
                if best is None or candidate<best:best=candidate
        return best
    answer=optimize(root,int(round(energy/.25)),initial_output,initial_age)
    if answer is None:raise ValueError("infeasible")
    return [{"node_id":uid,"generator_kw":float(gen),"battery_kw":float(batt)} for uid,gen,batt in answer[1]]

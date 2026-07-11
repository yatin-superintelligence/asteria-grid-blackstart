"""Legacy nominal scheduler predating information-tree dispatch."""
from __future__ import annotations
from typing import Any

def plan_dispatch(state:dict[str,Any],forecast:dict[str,Any],policy:dict[str,Any])->list[dict[str,Any]]:
    actions=[]
    for node in forecast["nodes"]:
        deficit=float(node["load_kw"])-float(node["pv_kw"])
        generator=min(float(node["generator_cap_kw"]),40.0 if deficit>25 else 20.0)
        battery=max(0.0,deficit-generator)
        actions.append({"node_id":node["node_id"],"generator_kw":generator,"battery_kw":battery})
    return actions

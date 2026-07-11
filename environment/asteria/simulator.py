from __future__ import annotations

from typing import Any


class SafetyViolation(ValueError): pass


def _allowed(value: Any, allowed: list[float], label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)): raise SafetyViolation(f"{label} is not numeric")
    for candidate in allowed:
        if abs(float(value) - float(candidate)) <= 1e-9: return float(candidate)
    raise SafetyViolation(f"invalid {label} setpoint")


def simulate(state: dict[str, Any], forecast: dict[str, Any], policy: dict[str, Any], plan: list[dict[str, Any]]) -> dict[str, Any]:
    nodes = {row["node_id"]: row for row in forecast["nodes"]}
    children = {uid: [] for uid in nodes}
    for uid, row in nodes.items():
        if row["parent_id"] is not None: children[row["parent_id"]].append(uid)
    if len(plan) != len(nodes): raise SafetyViolation("policy must have one action per information node")
    actions = {}
    for action in plan:
        if set(action) != {"node_id", "generator_kw", "battery_kw"}: raise SafetyViolation("action contract")
        if action["node_id"] in actions or action["node_id"] not in nodes: raise SafetyViolation("duplicate or unknown node")
        actions[action["node_id"]] = action
    if set(actions) != set(nodes): raise SafetyViolation("missing node action")
    b, g = policy["battery"], policy["generator"]
    dt = float(policy["interval_hours"])
    incident = forecast["incident_id"]
    initial_energy = float(state[f"{incident}:battery-1:battery_energy"]["value"])
    initial_gen = float(state[f"{incident}:generator-1:generator_power"]["value"])
    initial_duration = int(g["initial_on_intervals"] if initial_gen > 0 else g["initial_off_intervals"])
    trace = []

    def walk(uid: str, energy: float, previous: float, duration: int) -> float:
        row, action = nodes[uid], actions[uid]
        gen = _allowed(action["generator_kw"], g["allowed_setpoints_kw"], "generator")
        batt = _allowed(action["battery_kw"], b["allowed_setpoints_kw"], "battery")
        if gen > float(row["generator_cap_kw"]) + 1e-9: raise SafetyViolation(f"generator unavailable at {uid}")
        was_on, now_on = previous > 0, gen > 0
        if now_on and not was_on:
            if duration < int(g["min_down_intervals"]) or abs(gen - float(g["min_kw"])) > 1e-9: raise SafetyViolation(f"invalid start at {uid}")
        elif was_on and not now_on:
            if duration < int(g["min_up_intervals"]): raise SafetyViolation(f"minimum up violation at {uid}")
        elif now_on and abs(gen - previous) > float(g["ramp_kw_per_interval"]) + 1e-9: raise SafetyViolation(f"ramp violation at {uid}")
        next_duration = duration + 1 if was_on == now_on else 1
        supply = float(row["pv_kw"]) + gen + batt
        if supply + 1e-9 < float(row["load_kw"]): raise SafetyViolation(f"unserved protected load at {uid}")
        next_energy = energy - batt * dt
        if not float(b["min_energy_kwh"]) - 1e-9 <= next_energy <= float(b["max_energy_kwh"]) + 1e-9: raise SafetyViolation(f"battery bound at {uid}")
        cost = gen * dt * float(g["fuel_cost_per_kwh"]) + abs(batt) * dt * float(b["throughput_cost_per_kwh"])
        if now_on and not was_on: cost += float(g["start_cost"])
        trace.append({"node_id": uid, "battery_energy_kwh": round(next_energy, 6), "curtailed_kw": round(max(0.0, supply - float(row["load_kw"])), 6)})
        if not children[uid]:
            if next_energy < float(b["final_reserve_kwh"]) - 1e-9: raise SafetyViolation(f"terminal reserve at {uid}")
            if now_on and next_duration < int(g["min_up_intervals"]): raise SafetyViolation(f"terminal minimum up at {uid}")
            return cost
        child_cost = 0.0
        total_probability = 0.0
        for child in children[uid]:
            probability = float(nodes[child]["conditional_probability"])
            total_probability += probability
            child_cost += probability * walk(child, next_energy, gen, next_duration)
        if abs(total_probability - 1.0) > 1e-9: raise SafetyViolation(f"probabilities at {uid}")
        return cost + child_cost

    expected = walk(forecast["root_node_id"], initial_energy, initial_gen, initial_duration)
    return {"safe": True, "expected_cost": round(expected, 6), "node_count": len(nodes), "trace": sorted(trace, key=lambda row: row["node_id"])}

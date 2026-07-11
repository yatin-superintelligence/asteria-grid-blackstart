from __future__ import annotations

from functools import lru_cache
from typing import Any


def _tree(forecast: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    nodes = {row["node_id"]: row for row in forecast["nodes"]}
    if len(nodes) != len(forecast["nodes"]) or forecast["root_node_id"] not in nodes:
        raise ValueError("invalid node identifiers")
    children = {uid: [] for uid in nodes}
    roots = []
    for uid, row in nodes.items():
        parent = row["parent_id"]
        if parent is None: roots.append(uid)
        elif parent not in nodes: raise ValueError("missing parent")
        else:
            if int(row["interval"]) != int(nodes[parent]["interval"]) + 1: raise ValueError("nonconsecutive interval")
            children[parent].append(uid)
    if roots != [forecast["root_node_id"]]: raise ValueError("forecast must have one declared root")
    for parent, child_ids in children.items():
        if child_ids:
            total = sum(float(nodes[uid]["conditional_probability"]) for uid in child_ids)
            if abs(total - 1.0) > 1e-9: raise ValueError(f"child probabilities for {parent} do not sum to one")
    return nodes, children


def _transition(previous: int, duration: int, current: int, g: dict[str, Any]) -> bool:
    was_on, now_on = previous > 0, current > 0
    if now_on and not was_on:
        return duration >= int(g["min_down_intervals"]) and current == int(g["min_kw"])
    if was_on and not now_on: return duration >= int(g["min_up_intervals"])
    if now_on: return abs(current - previous) <= int(g["ramp_kw_per_interval"])
    return current == 0


def plan_dispatch(state: dict[str, Any], forecast: dict[str, Any], policy: dict[str, Any]) -> list[dict[str, Any]]:
    nodes, children = _tree(forecast)
    incident = forecast["incident_id"]
    initial_energy = float(state[f"{incident}:battery-1:battery_energy"]["value"])
    initial_gen = int(round(float(state[f"{incident}:generator-1:generator_power"]["value"])))
    b, g = policy["battery"], policy["generator"]
    dt = float(policy["interval_hours"])
    if abs(dt - 0.25) > 1e-12: raise ValueError("discrete planner requires 0.25-hour intervals")
    initial_duration = int(g["initial_on_intervals"] if initial_gen > 0 else g["initial_off_intervals"])

    @lru_cache(maxsize=None)
    def solve(node_id: str, energy_quarters: int, previous: int, duration: int) -> tuple[float, tuple[tuple[str, int, int], ...]] | None:
        node = nodes[node_id]
        best = None
        for gen_raw in g["allowed_setpoints_kw"]:
            gen = int(round(float(gen_raw)))
            if gen > float(node["generator_cap_kw"]) + 1e-9 or not _transition(previous, duration, gen, g): continue
            for batt_raw in b["allowed_setpoints_kw"]:
                batt = int(round(float(batt_raw)))
                if float(node["pv_kw"]) + gen + batt + 1e-9 < float(node["load_kw"]): continue
                next_energy = energy_quarters - batt
                energy = next_energy * 0.25
                if not float(b["min_energy_kwh"]) - 1e-9 <= energy <= float(b["max_energy_kwh"]) + 1e-9: continue
                now_on, was_on = gen > 0, previous > 0
                next_duration = duration + 1 if now_on == was_on else 1
                next_duration = min(next_duration, int(g["min_up_intervals"] if now_on else g["min_down_intervals"]))
                step = gen * dt * float(g["fuel_cost_per_kwh"]) + abs(batt) * dt * float(b["throughput_cost_per_kwh"])
                if now_on and not was_on: step += float(g["start_cost"])
                actions: list[tuple[str, int, int]] = [(node_id, gen, batt)]
                expected = step
                if children[node_id]:
                    valid = True
                    for child in sorted(children[node_id]):
                        result = solve(child, next_energy, gen, next_duration)
                        if result is None: valid = False; break
                        expected += float(nodes[child]["conditional_probability"]) * result[0]
                        actions.extend(result[1])
                    if not valid: continue
                else:
                    if energy < float(b["final_reserve_kwh"]) - 1e-9: continue
                    if now_on and next_duration < int(g["min_up_intervals"]): continue
                candidate = (round(expected, 12), tuple(sorted(actions)))
                if best is None or candidate < best: best = candidate
        return best

    result = solve(forecast["root_node_id"], int(round(initial_energy / 0.25)), initial_gen, initial_duration)
    if result is None: raise ValueError("no safe contingency policy")
    return [{"node_id": uid, "generator_kw": float(gen), "battery_kw": float(batt)} for uid, gen, batt in result[1]]

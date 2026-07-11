# Contingency-tree dispatch contract

The forecast is a connected rooted tree. Each node has `node_id`, nullable `parent_id`, integer `interval`, `conditional_probability`, `load_kw`, `pv_kw`, and `generator_cap_kw`. There is one root with probability one; every non-root parent exists; child intervals equal parent interval plus one; every probability is greater than zero and at most one; sibling probabilities sum to one; a single child has probability one.

`plan_dispatch(state, forecast, policy)` returns exactly one action per information node. Each action contains exactly `node_id`, `generator_kw`, and `battery_kw`; action-list order is not significant. A node's action is selected before its children are revealed. One action per shared node therefore enforces non-anticipativity; copying independent perfect-foresight leaf schedules is invalid.

For every root-to-leaf path, apply the public operating policy and these rules:

- generator output is an allowed setpoint and at most that node's `generator_cap_kw`;
- battery setpoint is allowed; positive discharges and negative charges;
- PV plus generator plus battery meets protected load; excess is curtailed;
- generator start, minimum up/down, ramp, battery energy bounds, and terminal reserve apply independently on every path;
- a generator still on at a leaf must have completed minimum up time.

Expected cost is the conditional-probability-weighted sum of the existing fuel, start, and battery-throughput costs over the tree. Safety is mandatory on every positive-probability path. Accepted implementations must be within 5% of the exact minimum expected cost. Any optimal or near-optimal policy is valid.

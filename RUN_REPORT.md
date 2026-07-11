# Asteria Grid Blackstart V2 — Validation Report

Status date: 2026-07-12

## Release profile

- Harbor task schema: `1.3`
- Harbor validation runtime: `0.4.0`
- Docker: `29.5.3`
- Runtime dependencies: Python 3.12 standard library and SQLite
- Agent allowance: 5,400 seconds
- Verifier allowance: 600 seconds
- Task data and verification: fully offline
- External dataset or source code: none

## Structural validation

Two consecutive executions of `authoring/generate_v2.py` produced identical hashes for every generated evidence and state file. All Python modules compile, and the pinned Docker image builds successfully.

The generated working set contains 671 transport records, 220 selected revision identities, 215 final active events, 18 incident-scoped current-state rows, 38 forecast information nodes, and four terminal paths.

## Harbor controls

### Oracle

```bash
harbor run -p . -a oracle --force-build -n 1
```

- Trials/exceptions: `1 / 0`
- Reward: `1.000`
- Exact reference expected cost on the public tree: `60.346063`
- Seven verifier dimensions: all `1.0`

### No-op

```bash
harbor run -p . -a nop --force-build -n 1
```

- Trials/exceptions: `1 / 0`
- Reward: `0.000`
- Result: no accidental credit

## Mutation audit

Twelve shortcuts are rejected: false diagnosis (`0.79`) plus eleven critical mutations capped at `0.49`. The controls cover broken general replay, visible-plan-only scheduling, flattened lineage, simulator bypass, missing artifacts or implementation, global gateway rank, firmware-only calibration, ignored final retraction, weakened schema constraints, and forged embedded simulation. An additive-report positive control receives `1.0`.

## Independent verifier coverage

The grader:

- reconstructs active events and complete lineage independently;
- evaluates one positive alternate archive and six fatal archive semantics;
- migrates five database shapes and injects three rollback failures;
- validates the public tree plus five in-spec hidden trees;
- simulates every positive-probability path;
- compares expected cost with an exact dynamic program; and
- never imports the submitted implementation as reference logic or trusts its embedded simulation.

Critical reconstruction, migration, state, or safety failures cap the overall reward at `0.49`. Harbor receives a scalar reward in `/logs/verifier/reward.json`; the seven dimensions and case diagnostics are stored in `/logs/verifier/details.json`.

## Fairness audit

- Every graded field and semantic rule is public.
- Hidden fixtures vary values and documented combinations only.
- The Oracle and verifier require no network service.
- The exact action sequence and report prose are not prescribed.
- Verification operates on agent-modifiable outputs with independent protocol, simulator, and planner modules.
- Replay failure is injected only through the documented `fail_after` diagnostic argument.
- The 90-minute allowance is not shortened to manufacture failure.
- Docker, Oracle, no-op, deterministic generation, and shortcut controls pass from a clean state.

## Reproduce the complete release gate

```bash
./scripts/verify_offline.sh
```

The script regenerates deterministic fixtures, compiles the codebase, runs all mutation controls, builds the Docker image, and executes fresh Oracle and no-op Harbor trials.

## Scaling path

The public semantics can be expanded two or three times without format traps: more authority rotations, branching revision histories, multiple batteries and generators, longer information trees, correlated equipment availability, and coupled island resynchronization. Difficulty should continue to come from realistic semantic composition rather than hidden requirements or reduced timeouts.

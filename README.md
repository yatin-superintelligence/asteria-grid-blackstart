# Asteria Grid Blackstart

A self-contained long-horizon Harbor benchmark for recovering a multi-incident microgrid audit ledger and producing a safe, near-optimal policy over a contingency tree.

The task couples five independently familiar problems—telemetry forensics, effective-dated data, revision lineage, transactional SQLite migration, and constrained planning—so that a shortcut in one layer produces plausible but wrong downstream state.

## Current validation

| Control | V2 reward | Result |
|---|---:|---|
| Oracle | `1.000` | All seven dimensions passed in a fresh Harbor container |
| No-op | `0.000` | No accidental credit |
| Mutation suite | 12/12 rejected | Positive non-brittleness control passed |

The release gate is fully offline and deterministic. It validates the task independently of any particular coding agent or inference service.

## What the agent must recover

- 671 transport records from three redundant gateways
- effective gateway authority that changes during the evidence window
- effective calibration intervals evaluated at device time
- contiguous amendment, retraction, and reinstatement chains
- a complete schema-6 lineage ledger, active-event ledger, and incident-scoped state
- atomic/idempotent replay from misleading, legacy, partial, or empty databases
- a 38-node non-anticipative dispatch policy over four terminal paths
- a causal report tied to stable evidence references

The public forecast is a tree of information states. An action at an ancestor is shared by every descendant, which prevents independent perfect-foresight schedules from being merged after the fact.

## Repository structure

```text
asteria-grid-blackstart/
├── instruction.md
├── task.toml
├── environment/
│   ├── Dockerfile
│   ├── asteria/                 # realistic defective seed
│   ├── docs/                    # complete public contracts
│   ├── evidence/                # immutable deterministic evidence
│   └── state/ops.db             # misleading partial schema 6
├── solution/
│   ├── solve.sh
│   └── oracle/                  # general reference solution
├── tests/
│   ├── test.sh
│   ├── grader.py
│   ├── fixtures/
│   └── reference/               # verifier-owned reconstruction/planning logic
├── authoring/
│   ├── generate_v2.py
│   ├── mutation_audit.py
│   └── MUTATION_AUDIT.json
├── TASK_DESIGN.md
├── RUN_REPORT.md
└── RELEASE_CHECKLIST.md
```

Harbor exposes `instruction.md` and `environment/` to the working agent. It injects `solution/` only for Oracle validation and `tests/` only after agent work ends.

## Reproduce offline

```bash
python authoring/generate_v2.py
python -m compileall -q environment/asteria solution/oracle tests authoring
python authoring/mutation_audit.py
docker build -t asteria-grid-blackstart:v2 environment
harbor run -p . -a oracle --force-build -n 1
harbor run -p . -a nop --force-build -n 1
harbor view ./jobs
```

No model credential is needed for these checks. The benchmark and verifier do not fetch task data or dependencies.

## Agent execution

Harbor is the runner: it builds the isolated environment, starts the selected coding harness, sends `instruction.md`, records the complete session, invokes the verifier, and publishes output/state/code artifacts.

```bash
harbor run -p . \
  -a <agent> \
  -m <model> \
  --force-build -n 1 \
  -o ../../harbor-jobs/asteria-evaluation
```

“Harbor on prem” means the runner and environment execute on operator-controlled infrastructure; it does not change the task-directory format.

## Verifier design

The grader independently reconstructs active events and full lineage, checks one positive alternate archive plus six fatal archive semantics, migrates five database shapes, injects three rollback failures, validates the public tree plus five in-spec hidden trees, simulates every path, and compares expected cost with an exact dynamic program. It never imports the agent's implementation as reference logic or trusts its simulator.

`/logs/verifier/reward.json` contains Harbor's scalar reward. `/logs/verifier/details.json` contains the seven dimensions and case diagnostics. Critical reconstruction, migration, state, or safety failure caps overall reward at `0.49`.

## Scaling path

If the named target models solve V2 reliably, the same public semantics can be expanded two or three times without format traps: more authority rotations, branching revision histories, multiple batteries/generators, longer information trees, correlated equipment availability, and coupled island resynchronization. Difficulty should continue to come from realistic semantic composition, not hidden requirements or shorter timeouts.

## Provenance

The scenario, records, code, fixtures, Oracle, and verifier were created from scratch. No benchmark, issue, CTF, public task, or proprietary dataset was ported. See `PROVENANCE.md` for the runtime and licensing boundary.

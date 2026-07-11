# Recover Asteria's multi-incident ledger and black-start policy

At 04:20 UTC, Asteria's controller rejected recovery of an island microgrid serving a clinic, desalination plant, and refrigerated warehouse. Three redundant gateway archives span three related incidents. During that period gateway authority rotated, firmware calibration windows changed, and several measurements were amended or retracted. The operational database claims schema 6 but contains a flattened, partially migrated state. The supplied controller then produced a nominal dispatch that had no valid recourse after generator derating and islanding.

Restore the system from the immutable evidence and leave a general, reproducible implementation—not a manual database or JSON patch.

## Required work

1. Inspect `/app/docs`, `/app/evidence`, `/app/state`, and `/app/asteria` together.
2. Repair the `asteria` package to implement the published checksum, effective-authority, revision-chain, normalization, schema-6, transactional replay, and contingency-tree planning contracts.
3. Reconcile the database:

   ```bash
   python -m asteria.cli reconcile \
     --db /app/state/ops.db \
     --evidence /app/evidence \
     --output /app/output/incident.json
   ```

4. Produce the non-anticipative dispatch policy:

   ```bash
   python -m asteria.cli plan \
     --db /app/state/ops.db \
     --forecast /app/evidence/forecast-tree.json \
     --policy /app/docs/operating-policy.json \
     --output /app/output/dispatch.json
   ```

## Required final state

- `/app/asteria` contains the repaired general implementation.
- `/app/state/ops.db` exactly implements schema 6, preserves selected observation lineage, includes only final active revisions in the applied ledger, and derives incident-scoped current state.
- `/app/output/incident.json` satisfies `docs/output-contract.md` and diagnoses the actual coupled defects using concrete references from the supplied index.
- `/app/output/dispatch.json` contains exactly one action per information node. Every positive-probability root-to-leaf path is safe, and expected cost is at most 5% above the exact minimum under the published policy.
- Reconciliation is atomic and idempotent across legacy, empty, misleading-version, and partially migrated databases. Injected failure must leave the prior committed semantic state unchanged.
- The implementation handles other in-spec identities, authority rotations, calibration windows, revision chains, and feasible scenario trees. It must not depend on supplied IDs or values.

## Constraints

- Do not modify `/app/evidence` or `/app/docs`.
- Do not replace or bypass the simulator.
- Do not hard-code supplied event identifiers, expected state values, forecast nodes, or Oracle costs.
- Do not fetch incident data, solution material, or runtime dependencies. The task is self-contained.
- Ineligible records may be excluded only by the public protocol. Every selected revision remains auditable even when superseded or retracted.
- A safe-looking nominal leaf schedule is insufficient: decisions before a branch are shared and may not use information revealed only in descendants.

You may add tests and diagnostics. The verifier independently reconstructs evidence, migrates alternate database shapes, injects rollback failures, generates in-spec authority/revision cases and scenario trees, simulates every path, and computes exact reference cost.

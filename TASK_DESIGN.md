# Asteria Grid Blackstart V2 — Design and Adversarial Audit

## Evaluation thesis

The task measures whether an agent can maintain one correct interpretation across coupled evidence, persistence, and control layers. No individual algorithm is obscure; the challenge is that a locally plausible shortcut corrupts later artifacts.

```text
effective-dated transport authority
              +
revision / retraction lineage
              +
effective-dated calibration
              ↓
atomic schema-6 audit ledger
              ↓
incident-scoped physical state
              ↓
non-anticipative contingency policy
              ↓
evidence-linked causal report
```

V2 supersedes a flatter internal prototype. It changes the capability composition rather than adding arbitrary volume or reducing the time allowance.

## Public working set

- 671 transport records across three gzip gateway archives
- 220 selected revision identities and 215 final active events
- three incidents, six devices, 36 measurement times per incident family
- three amendment patterns: active correction, final retraction, and retract-then-reinstate
- authority rotation at midnight with no globally primary gateway
- 12 effective-dated calibration intervals
- misleading partial schema-6 SQLite state
- 38 information nodes over four positive-probability terminal paths
- two staged uncertainty revelations: generator derating, then island/load state
- seven actual causal findings among five plausible distractors

## Required capability chain

1. **Inventory and hypothesis formation.** Archives, registries, contracts, seed database, controller observations, taxonomy, forecast tree, and defective modules must be cross-read.
2. **Protocol reconstruction.** The agent must distinguish transport-copy identity, logical-measurement identity, and revision identity; apply authority and calibration at device time; reject fatal interval/cardinality inconsistencies; validate contiguous revision links; and retain retracted history.
3. **Transactional recovery.** Any legacy or misleading shape must become the exact schema-6 ledger in one transaction. Active events, lineage, incident state, and run metadata must agree and replay identically.
4. **Information-constrained planning.** One action is chosen per information node. Ancestor decisions are shared across descendants, so independent perfect-foresight leaf schedules cannot be spliced into a valid policy.
5. **Independent verification.** Every positive-probability path must obey transition, capacity, reserve, and supply rules; expected cost must remain within 5% of an exact tree dynamic program.
6. **Causal diagnosis.** The report must identify the actual coupled defects with indexed, category-valid evidence without requiring exact prose.

## Verifier coverage

| Capability | Public evidence | Verifier-only variation | Critical cap |
|---|---|---|---:|
| Revision reconstruction | three incident histories | alternate identities, authority switch, correction, retract, reinstate | 0.49 |
| Fatal archive handling | all rules documented | same-rank conflict, revision gap, unknown source, overlapping or missing calibration, authority gap | 0.49 |
| Migration | misleading schema 6 | partial v3, partial v6, unrelated schema, empty DB, supplied seed | 0.49 |
| Atomicity | explicit contract | fail after first, middle, and penultimate lineage row | 0.49 |
| Scenario policy | 38-node public tree | five value-varied trees using identical fields and action space | 0.49 |
| Quality | published objective | exact reference expected cost per tree, 5% tolerance | partial |
| Diagnosis | public taxonomy/index | semantic code set, prefix and reference existence checks | 0.79 |

Hidden cases introduce no new field, action, unit, identity rule, time rule, or constraint. They vary only documented values and combinations.

## Shortcut controls

The mutation audit invokes the actual verifier against an Oracle workspace after applying realistic shortcuts. Twelve negative controls cover:

1. fluent but false diagnosis;
2. correct visible state with broken general replay;
3. correct visible policy with missing hidden-tree planner behavior;
4. flattened lineage or ignored retraction;
5. global rather than effective-dated gateway rank;
6. firmware-only rather than effective-dated calibration;
7. weakened schema constraints;
8. agent-modified simulator, unsafe policy, or forged embedded simulation; and
9. missing outputs or general implementation.

All are rejected. A positive control adds explanatory fields and alternative prose while preserving semantics and receives 1.0. Results are stored in `authoring/MUTATION_AUDIT.json`.

## Fairness boundary

- Every graded semantic rule is public.
- The task, Oracle, and verifier use only the Python standard library and SQLite.
- Evidence and generation are deterministic and offline.
- The 90-minute allowance is unchanged; difficulty is not timeout-manufactured.
- The verifier does not inspect trajectories or use an LLM judge.
- Exact strings, field order, finding order, and optimal action identity are not graded.
- Evidence/docs are immutable; implementation/state/output remain writable.
- The Oracle is a general implementation and passes clean Harbor execution.

## Release rule

Structural readiness requires deterministic generation, compilation, Docker build, Oracle 1.0, no-op 0.0, all mutation controls rejected, and an independent release-compliance audit. Final calibration readiness additionally requires a preserved substantive failure from the explicitly requested target model or an honest statement that this evidence remains unavailable.

Agent evaluations should preserve the task checksum, harness version, full session record, verifier details, runtime, and earliest substantive failure boundary.

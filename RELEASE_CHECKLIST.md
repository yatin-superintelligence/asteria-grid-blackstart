# Asteria V2 release checklist

## Harbor package

- [x] Stable public slug `asteria-labs/asteria-grid-blackstart`.
- [x] Clear instruction, schema-1.3 metadata, pinned Dockerfile, executable Oracle and verifier entrypoints, realistic seed artifacts, README, validation report, and provenance.
- [x] Verifier writes scalar `/logs/verifier/reward.json` and seven-dimension `/logs/verifier/details.json`.
- [x] Agent timeout is 90 minutes; verifier timeout is 10 minutes.

## Fairness and reproducibility

- [x] Evidence generation is deterministic across consecutive runs.
- [x] All Python modules compile.
- [x] Docker builds from the pinned base image.
- [x] Fresh Harbor Oracle receives `1.000` with zero exceptions.
- [x] Fresh Harbor no-op receives `0.000` with zero exceptions.
- [x] One alternate archive, six fatal semantics, five database shapes, and three rollback points are verifier-owned.
- [x] The public tree plus five hidden scenario trees use only documented fields and rules.
- [x] Twelve shallow or deceptive mutations are rejected; the additive positive control passes.
- [x] No network data, private machine state, random service, learned judge, session grading, exact prose, or hidden domain rule affects reward.

## Long-horizon quality

- [x] Requires linked inspection, hypothesis formation, protocol repair, lineage recovery, migration, atomic replay, information-constrained planning, simulation, diagnosis, and final verification.
- [x] Verifier independently reconstructs evidence and computes exact expected-cost reference policies.
- [x] Critical semantic failures cap reward below `0.5`.
- [x] Difficulty comes from realistic cross-layer composition rather than ambiguity, hidden APIs, or reduced time allowances.

## Public release

- [x] Repository contains only task, authoring, verification, and reproducibility artifacts.
- [x] No credentials, private paths, generated job directories, or evaluation-session artifacts are included.
- [x] Provenance and licensing boundaries are explicit.

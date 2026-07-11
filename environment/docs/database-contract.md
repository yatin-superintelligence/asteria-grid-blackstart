# Operational database contract: schema 6

The SQLite database is disposable derived state. Reconciliation replaces any legacy or partially migrated shape in one `BEGIN IMMEDIATE` transaction.

## Required tables

- `schema_meta(version INTEGER NOT NULL)`: exactly one row, value `6`.
- `observation_lineage(revision_uid TEXT PRIMARY KEY, logical_uid TEXT NOT NULL, incident_id TEXT NOT NULL, device_id TEXT NOT NULL, boot_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, revision INTEGER NOT NULL, op TEXT NOT NULL, target_revision INTEGER, normalized_value REAL, normalized_unit TEXT, device_time TEXT NOT NULL, source_gateway TEXT NOT NULL, final_status TEXT NOT NULL)`.
- `applied_events(event_uid TEXT PRIMARY KEY, incident_id TEXT NOT NULL, device_id TEXT NOT NULL, boot_id TEXT NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL, revision INTEGER NOT NULL, normalized_value REAL NOT NULL, normalized_unit TEXT NOT NULL, device_time TEXT NOT NULL, source_gateway TEXT NOT NULL)`.
- `device_state(incident_id TEXT NOT NULL, device_id TEXT NOT NULL, kind TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, updated_event_uid TEXT NOT NULL, PRIMARY KEY(incident_id, device_id, kind))`.
- `reconciliation_runs(run_id TEXT PRIMARY KEY, evidence_digest TEXT NOT NULL, selected_revisions INTEGER NOT NULL, accepted_events INTEGER NOT NULL, rejected_records INTEGER NOT NULL, status TEXT NOT NULL)`.

`final_status` is `active`, `superseded_revision`, or `retracted`. The final upsert of an active chain is `active`; earlier revisions are `superseded_revision`; a final retract and the upsert it withdraws are `retracted`.

## Identifiers and digest

`logical_uid` is the five identity fields joined by `/`. `revision_uid` appends `/r{revision}`. `event_uid` is the active revision UID.

The evidence digest has one line per selected revision, ordered lexically by `revision_uid`. Each line is compact sorted-key JSON containing exactly the 13 checksum fields listed in `telemetry-protocol.md` plus `gateway`. It excludes `checksum`, `received_at`, and every unknown field. Join those lines with one newline and no trailing newline, encode as UTF-8, and take SHA-256. `run_id` is the first 20 lowercase hex characters of that digest.

## Current-state selection

Build `device_state` independently for each `(incident_id, device_id, kind)`. Among final active events for that key, choose the event with the greatest parsed UTC `device_time`; break an exact timestamp tie by lexically greatest `event_uid`. Retractions never update state. String insertion order, gateway receipt time, incident order, and revision number across different logical measurements are not state-ordering rules.

## Atomicity and idempotence

Schema replacement, lineage, active events, state, and completed run insertion are one transaction. Any exception, including injected failure, leaves the last committed semantic database unchanged. Replaying unchanged evidence yields the identical semantic snapshot and exactly one completed run row.

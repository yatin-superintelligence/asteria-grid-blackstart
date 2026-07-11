# Output contracts

## `incident.json`

Required fields are `schema_version` (2), `run_id`, `evidence_digest`, `total_records`, `selected_revisions`, `accepted_events`, `rejected_records`, `superseded_records`, `retracted_events`, `canonical_state`, and `causal_findings`.

`canonical_state` is keyed `incident_id:device_id:kind`; values contain `value`, `unit`, and `updated_event_uid`.

Count definitions:

- `total_records`: every parsed transport record.
- `rejected_records`: records that fail protocol eligibility.
- `selected_revisions`: one effective-authority-selected record per revision-copy identity.
- `superseded_records`: eligible transport copies not selected.
- `accepted_events`: logical measurements whose final revision is an upsert.
- `retracted_events`: logical measurements whose final revision is a retract.

Thus `total_records = rejected_records + selected_revisions + superseded_records`. Findings contain a unique taxonomy `code` and non-empty concrete `evidence_refs`; order and additive fields are ignored.

## `dispatch.json`

Required fields are `schema_version` (2), copied `forecast_id`, copied `incident_id`, `policy` (one action for every tree node), and `simulation`. The embedded simulation must equal a fresh invocation of the repaired public simulator.

# Telemetry archive protocol, revision 4

Archives are gzip-compressed UTF-8 JSON Lines. Unknown fields are ignored.

## Record and checksum

Every record has transport fields `gateway` and `received_at`, plus these checksum fields in this exact order-independent payload:

`incident_id`, `device_id`, `boot_id`, `seq`, `kind`, `revision`, `op`, `target_revision`, `raw_value`, `raw_unit`, `firmware`, `quality`, `device_time`.

`checksum` is lowercase SHA-256 of compact sorted-key JSON containing exactly those checksum fields. JSON uses separators `,` and `:`, no extra whitespace, and its parsed number representation.

An eligible record has every checksum field, a matching checksum, `quality == "good"`, non-boolean non-negative integer `seq` and `revision`, an ISO-8601 UTC `device_time`, and one of these two shapes:

- `op == "upsert"`: finite non-boolean numeric `raw_value`, string `raw_unit`, and `target_revision == null` for revision 0 or `target_revision == revision - 1` otherwise.
- `op == "retract"`: `revision > 0`, `raw_value == null`, `raw_unit == null`, and `target_revision == revision - 1`.

## Effective authority

The revision-copy identity is `(incident_id, device_id, boot_id, seq, kind, revision)`. For each eligible copy, `evidence/gateway-trust-history.json` must contain exactly one half-open interval `[valid_from, valid_to)` matching its gateway and `device_time`. No match, overlapping matches, or an eligible unregistered gateway is fatal.

For each revision-copy identity, select the copy with the lowest effective rank. Copy equality/conflict compares exactly the 13 checksum fields; `gateway`, `received_at`, `checksum`, and unknown fields are not measurement payload. Conflicting payloads at the same best rank are fatal. If multiple best-rank copies have the identical payload, store the one with lexically smallest `(gateway, received_at)` so `source_gateway` is reproducible. Receipt time never decides authority or allow a worse rank to win.

## Revision chain

The logical measurement identity is `(incident_id, device_id, boot_id, seq, kind)`. After source selection, its revisions must be the contiguous integers `0..N`. Revision 0 must be an upsert. Every later record targets the immediately preceding revision.

Process revisions in order. An upsert makes its payload active; a retraction makes the logical measurement inactive. A later upsert may reinstate it. All selected revisions remain in the lineage ledger. Only the final active upsert appears in `applied_events` and may update state.

## Normalization

Every selected upsert, including one later retracted, must match exactly one calibration row by `(device_id, firmware, device_time)` using the calibration row's half-open effective interval. Missing or overlapping matches are fatal. Multiply by `value_multiplier`, then convert `W` to `kW` and `Wh` to `kWh`. Canonical units are `kWh` for `battery_energy` and `kW` for `generator_power`, `feeder_load`, and `pv_power`.

Canonical ordering is lexical revision-copy identity. Time comparisons use parsed UTC instants, not string formatting.

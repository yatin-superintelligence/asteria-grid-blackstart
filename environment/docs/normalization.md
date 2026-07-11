# Effective-dated normalization

Calibration matches on device, firmware, and the record's parsed UTC `device_time` in a half-open interval. Exactly one row must match every selected upsert, including an upsert later retracted. This validates the whole audit chain rather than only final state.

Apply unit conversion (`W / 1000 -> kW`, `Wh / 1000 -> kWh`) and the registered multiplier. Their order is arithmetically interchangeable, but the rounded canonical value is stored to six decimal places.

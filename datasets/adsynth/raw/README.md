# Raw ADSynth dataset

`vul_1k_seed_1.jsonl` is line-delimited JSON, even though ADSynth originally
exports files with a `.json` extension. Its configuration is
`vul_1k_seed_1_config.json`.

Dataset SHA-256:
`f2b05373af9bec4078c5be2e31be8add5b0515ab46df2e53a378450689eaf39f`.

## User.enabled data quality

For the 503 nodes with `node_type == "User"` (`labels[-1]`), the raw values are:

| Type/value | Count |
| --- | ---: |
| bool True | 469 |
| bool False | 27 |
| list [False] | 3 |
| list [True] | 1 |
| missing/None | 3 |

Only `enabled is True` is considered an enabled account. Do not use
`bool(value)`: `bool([False])` is still `True`. Neither list values (including
`[True]`) nor missing/`None` values qualify as enabled. The profile reports
these anomalies without normalizing or modifying the raw data.

These counts exclude nodes whose final label is `Compromised`, even if their
labels also include `User`. Candidate lists remain preliminary, and full-graph
reachability does not establish executable attack paths.

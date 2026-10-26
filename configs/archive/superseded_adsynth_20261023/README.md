# Superseded ADSynth registrations (2026-10-23)

UP_2d35eaed58674c27 and UP_cd554e5a15fd466c were created with converter 2.1.0, whose ZIP
timestamps were wall-clock, so identical raw JSONL gave different ZIP SHA-256 values.
Status: `superseded_non_deterministic_conversion`.

| Superseded | Canonical (converter 2.2.0, byte-deterministic) |
|---|---|
| UP_2d35eaed58674c27 | UP_efa823a54f6f4e44 |
| UP_cd554e5a15fd466c | UP_8124cd85d630496b |

Configs are kept for provenance only and are not loaded by the runtime. The upload data stays under outputs/uploads/<id>/ with a SUPERSEDED.json marker.

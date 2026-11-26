# Legacy A3 configs (2026-10-18)

Historical registry only. Kept for provenance; not loaded by the runtime and not part of the active dataset registry.

- The backing bytes (`A3/normalized/...`) are no longer in the active workspace, so these configs cannot be loaded.
- They are superseded operationally by A3 Real V2 (`configs/datasets/A3_REAL_V2_*.yaml`, six snapshots from `A3/incoming/A3_REAL_V2_COMPLETE_20261023`).
- Identities stay distinct: the legacy dataset IDs (`A3_BASELINE_...`, `A3_ACL_ABUSE_...`, `A3_KERBEROAST_...`, `A3_RESTORED_...`) are not the same snapshots as the V2 IDs. Do not repoint these files or reuse their IDs.

Files: a3_baseline.yaml, a3_acl_abuse.yaml, a3_kerberoast.yaml, a3_restored.yaml.

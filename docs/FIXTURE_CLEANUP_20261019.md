# Cleanup fixture ? 2026-10-19

Tr?ng th?i: ?? x?a fixture l?u s?n v? config li?n quan; **ch?a th? x?c nh?n to?n workspace s?ch** v? 18 ???ng d?n l?ch s? v?n Access denied. Kh?ng thay ACL, kh?ng x?a d? li?u ch?a ki?m ch?ng archive.

## Ph?m vi ?? x?a v? archive

33 file thu?c:
- `datasets/ToyGraph/`
- `datasets/fixtures/` (a2_mock, stealth_tradeoff_v1 v? README)
- `configs/testing/`
- `configs/risk/synthetic_stealth.yaml`

Archive m?i, kh?ng ghi ??: `C:\Users\NguyenNhan\Desktop\RL-ADPath_Archives\fixtures_20261019T024616950419Z\before_cleanup.zip`.
SHA-256: `8bfbb99ce71e55fe3abfdf27f2450a5bdc9b151d837b74581896d4523ebaf3f4`.
26 file tr?ng hash v?i archive tr??c; 7 file m?i/thay ??i ???c b? sung. ??i chi?u t?ng file hi?n h?u v?i th?nh vi?n ZIP tr??c khi x?a. Danh s?ch ?? 33 file/hash ? [deleted.json](../outputs/cleanup_fixtures/20261019T024616950419Z/deleted.json).

Ngo?i ra ?? archive, ??i chi?u v? x?a 4.557 file sinh b?i pytest trong t?m basetemp `.runtime/cleanupgenerated`, `cleanupgenerated2`, `cleanupred`, `pytest`, `u19`, `u19final`, `u19verified`, `uqualityred`. ??y l? d? li?u test t?m, kh?ng ph?i upload th?t. Kh?ng chuy?n fixture sang th? m?c kh?c trong repository.

- Archive test t?m: `C:\Users\NguyenNhan\Desktop\RL-ADPath_Archives\RL-ADPath_pytest_archive_20261019T025455574951Z\temporary_test_data.zip`; SHA-256 `52fd8f7faad6f91f6d30f98acf0e7aa0ec37a89a74b8eae0e446b71c0116878e`.
- Archive test t?m: `C:\Users\NguyenNhan\Desktop\RL-ADPath_Archives\RL-ADPath_pytest_archive_20261019T025508987432Z\temporary_test_data.zip`; SHA-256 `70fa39338b41b5369380d6d457a4ea713bcecff4be30a61cc846fa7f1fc5b0a6`.

## Gi? l?i v? ki?m ch?ng

- B?n snapshot th?t `A3/normalized/{baseline,acl_abuse,kerberoast,restored}`, ZIP g?c, manifest v? evidence ?i k?m.
- `outputs/A3_current`: model, benchmark, analysis v? k?t qu? A3 hi?n h?nh.
- `outputs/uploads/UP_788cd39fc5f548d5`, ZIP g?c, provenance; t?t c? task/job/upload acceptance hi?n h?nh. Kh?ng x?a theo ti?n t? UP_.
- ??i chi?u 370 file ???c b?o v? tr??c?sau: **0 thay ??i**. [Bi?n b?n hash/registry](../outputs/cleanup_fixtures/20261019T024616950419Z/preservation_and_registry.json).
- Registry hi?n c? ??ng 4 A3 + upload tr?n; static export kh?ng c? fixture. `datasets/` hi?n r?ng. Upload HTTP integration d?ng importer/registry/job th?t v?i ZIP sinh t?m, ??c l?p A3, v?n qua.

## Thay ??i test v? tham chi?u

`tests/synthetic_inputs.py` d?ng object/ACE/membership t?i thi?u b?ng code trong tmp_path; kh?ng nh?ng ZIP/base64 ho?c chuy?n b?n d? li?u c? v?o tests. Gi? topology, expected actions, golden Q-table, semantics, replay, BFS, rollback v? upload assertions.

CLI, RL metrics, readiness, intake, API risk job, UI exporter, package v? golden tests d?ng generator. Ki?m tra checksum KAP v?n so ??ng byte/hash c?a d? li?u ?? x?a v?i archive ???c x?c minh. Kh?ng th?m skip/deselection; workspace profile hi?n c?n 15 module l?ch s? + 1 case ph? thu?c A1 b?n ngo?i, ?t h?n tr??c cleanup. Ch?ng ???c ki?m ch?ng ? regression ngo?i repository.

`verify_stealth_tradeoff.py` y?u c?u dataset/risk config do ng??i g?i cung c?p, kh?ng c?n ???ng d?n fixture m?c ??nh. `run_legacy_regression.py --generated-fixtures` d?ng test setup m?i, x?a fixture t?ng h?p kh?i workspace regression tr??c khi ch?y, gi? d? li?u/golden A1 l?ch s? b?n ngo?i.

Tham chi?u c?n l?i c? ch? ??ch:
- Stage/source_type `ToyGraph` trong loader/readiness/pipeline/API/frontend adapter: t??ng th?ch contract v? d? li?u test sinh t?m, kh?ng ??ng k? dataset.
- Nh?n legacy trong `scripts/export_ui_results.py`; discovery v?n d?a registry th?c t?.
- `scripts/package_a1.py`: ch? ?? public-demo c? ch? nh?n export synthetic do caller cung c?p; workspace hi?n t?i kh?ng cung c?p fixture ??. Kh?ng d?ng ch? ?? n?y ?? demo A3/upload.
- `tests/synthetic_inputs.py`, c?c assertion/golden v? `frontend/src/test/fixtures.ts`: code t?o d? li?u test, kh?ng ph?i dataset l?u s?n.
- T?i li?u/checksum l?ch s? v? archive receipts: gi? nguy?n b?ng ch?ng; c?c h??ng d?n c? ???ng d?n ?? x?a ???c g?n ch? th?ch l?ch s?. README/index hi?n h?nh ?? c?p nh?t.
- Danh s?ch tham chi?u source/config/scripts/tests/UI/docs: [references_remaining.txt](../outputs/cleanup_fixtures/20261019T024616950419Z/references_remaining.txt). Kh?ng c? ??ng k? synthetic trong configs/datasets ho?c static UI.

## Ki?m th? th?c t?

| L?nh | K?t qu? |
|---|---|
| `python -m pytest tests/test_fixture_cleanup.py -q` tr??c s?a | 1 failed, 1 passed: t?i hi?n fixture c?n l?u s?n |
| Focused RL/intake/artifact/phase tests | 33 passed sau s?a setup export |
| `python -m pytest -q --basetemp C:/Users/NguyenNhan/Desktop/R4/current_workspace_temp` | **376 passed, 1 deselected**, 32.61s |
| `python scripts/run_legacy_regression.py --output-dir C:/Users/NguyenNhan/Desktop/R5 --generated-fixtures` | **443 passed**, 63.15s |
| `npm.cmd run typecheck` | exit 0 |
| `npm.cmd run lint` | exit 0 |
| `npm.cmd run test` | **74 passed**, 11 files |
| `npm.cmd run build` | exit 0 |

L?n regression R4 ban ??u: 4 failed/439 passed (3 l?i t?o manifest l?p trong helper, 1 checksum ??c ???ng d?n v?a x?a); ?? s?a setup, gi? assertion v? ch?y l?i to?n b? ? R5 th?nh c?ng. C?c k?t qu? workspace v? historical c? ph?n tr?ng nhau, kh?ng c?ng th?nh s? test ??c l?p.

Log t?i [th? m?c b?ng ch?ng](../outputs/cleanup_fixtures/20261019T024616950419Z). Danh s?ch file s?a: [changed_files.json](../outputs/cleanup_fixtures/20261019T024616950419Z/changed_files.json). Kh?ng ??i thu?t to?n ho?c d? li?u AD th?t.

## Ch?a x?a / b? ch?n

- `outputs/a3green1`: **ch?a x?a**.
- `outputs/a3red`: **ch?a x?a**.
- `outputs/p1_snapshot_20261017`: **ch?a x?a**.
- `outputs/refactor_phase01`: **ch?a x?a**.
- `outputs/t22f64`: **ch?a x?a**.
- `outputs/t50ecf`: **ch?a x?a**.
- `outputs/t6c0cb`: **ch?a x?a**.
- `outputs/tea2e1`: **ch?a x?a**.
- `outputs/tfinal1`: **ch?a x?a**.
- `outputs/tp1a`: **ch?a x?a**.
- `outputs/tp1b`: **ch?a x?a**.
- `outputs/tp1cred`: **ch?a x?a**.
- `outputs/tp1final`: **ch?a x?a**.
- `outputs/tp1full`: **ch?a x?a**.
- `outputs/tp1pred`: **ch?a x?a**.
- `outputs/tui2`: **ch?a x?a**.
- `.pytest_tmp`: **ch?a x?a**.
- `.refactor_green`: **ch?a x?a**.

?? ki?m tra l?i b?ng quy?n elevated: v?n Access denied (m?t s? th? m?c cha ??c ???c nh?ng con b? ch?n). Ch?a kh?ng ??nh c?c byte kh?ng ??c ???c ?? n?m trong archive. Chi ti?t l?i: [blocked_inspection.json](../outputs/cleanup_fixtures/20261019T024616950419Z/blocked_inspection.json).

B? duy?t t? ??ng t?ng t? ch?i l?nh g?p archive/x?a c?c output l?ch s? v?i basetemp v? ph?m vi c? th? v??t fixture cleanup. ?? thu h?p thao t?c th?nh t?m th? m?c pytest ???c ki?m k?, archive ??y ?? r?i m?i x?a; kh?ng th?c hi?n l?i x?a output l?ch s?. Mu?n x? l? 18 ???ng d?n tr?n c?n x?c ??nh quy?n Windows v? ph?m vi ???c duy?t, ??c/archive/hash ??y ?? tr??c khi x?a.

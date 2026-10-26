# BIÊN BẢN CHUYỂN DỮ LIỆU BẰNG CHỨNG (EVIDENCE TRANSITION LOG)

**Thời điểm:** 2026-10-19  
**Mục đích:** Thu hồi bằng chứng vận hành sinh bằng mã nguồn, chuyển sang fixture kiểm thử và đảm bảo tính liêm chính khoa học tuyệt đối theo yêu cầu Review 2.

---

## 1. Lý do thực hiện
Các tệp bằng chứng được sinh trước đây bởi script `scripts/build_a3_evidence_bundle.py` là dữ liệu do mã nguồn tạo mẫu (synthetic/code-generated), không phải bằng chứng thu thập thực nghiệm độc lập từ Domain Controller đang vận hành. Để tránh ngộ nhận là bằng chứng thực nghiệm (empirical evidence):
1. Toàn bộ bundle đã được phân loại lại thành `synthetic_fixture`.
2. Gắn cờ bắt buộc: `empirical: false`, `independently_verified: false`.
3. Chuyển thư mục hoạt động khỏi `A3/evidence/A3_20261018_01` sang `tests/generated_evidence_fixtures/A3_20261018_01`.
4. Lưu bản lưu trữ tại `A3/evidence/archive/A3_20261018_01_synthetic_archive`.
5. Cập nhật `src/rladpath/data/evidence_importer.py` để ở chế độ production, importer bắt buộc từ chối mọi bundle `synthetic_fixture` hoặc `empirical: false`.

---

## 2. Danh sách các tệp đã chuyển

| Tệp gốc | Đích chuyển (Kiểm thử) | Lớp bằng chứng | Phân loại mới |
|---|---|---|---|
| `dc/CaptureBaseline/powershell_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/CaptureBaseline/powershell_transcript.txt` | DC Transcript | `synthetic_fixture` |
| `dc/EnableACL/powershell_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/EnableACL/powershell_transcript.txt` | DC Transcript | `synthetic_fixture` |
| `dc/RollbackACL/powershell_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/RollbackACL/powershell_transcript.txt` | DC Transcript | `synthetic_fixture` |
| `dc/EnableKerberoast/powershell_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/EnableKerberoast/powershell_transcript.txt` | DC Transcript | `synthetic_fixture` |
| `dc/RollbackKerberoast/powershell_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/RollbackKerberoast/powershell_transcript.txt` | DC Transcript | `synthetic_fixture` |
| `dc/VerifyRestored/verify_restored_output.json` | `tests/generated_evidence_fixtures/A3_20261018_01/dc/VerifyRestored/verify_restored_output.json` | Verification Output | `synthetic_fixture` |
| `events/acl_abuse/security_events.json` | `tests/generated_evidence_fixtures/A3_20261018_01/events/acl_abuse/security_events.json` | Security Events (4728, 5136) | `synthetic_fixture` |
| `events/kerberoast/security_events.json` | `tests/generated_evidence_fixtures/A3_20261018_01/events/kerberoast/security_events.json` | Security Events (4769) | `synthetic_fixture` |
| `endpoint/kerberoast_tgs_transcript.txt` | `tests/generated_evidence_fixtures/A3_20261018_01/endpoint/kerberoast_tgs_transcript.txt` | Endpoint Transcript | `synthetic_fixture` |
| `evidence-manifest.json` | `tests/generated_evidence_fixtures/A3_20261018_01/evidence-manifest.json` | Manifest metadata | `synthetic_fixture` |

---

## 3. Tác động tới kết luận hoàn nguyên (Rollback Verdict)
- **Trước chuyển đổi:** Một số tài liệu ghi nhận `operational_evidence_status: evidence_bundle_verified`.
- **Sau chuyển đổi:** 
  - `operational_evidence_status` = `not_independently_verified`.
  - `semantic_restore_status` = `probes_restored_in_scope`.
  - `collection_equivalence` = `inconclusive_collection_mismatch`.
  - Trạng thái tổng hợp = `inconclusive_collection_mismatch`.
  - `global_rollback_claim` = `false`.
- **Bảo toàn dữ liệu A3:** Bốn tệp nén SharpHound ban đầu (`baseline`, `acl_abuse`, `kerberoast`, `restored`) giữ nguyên 100% SHA-256. Không có bất kỳ thay đổi nào với dữ liệu nguồn.

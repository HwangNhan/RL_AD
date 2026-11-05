# Báo cáo sửa README

**Lý do:** dòng đầu "current A3 workspace" và đoạn mô tả khiến người đọc hiểu A3 là sản phẩm hiện hành, trong khi A3 đã retire khỏi sản phẩm đang dùng.

**Phạm vi:** chỉ sửa hai chỗ dưới đây. Trước khi sửa đã kiểm tra: không có test nào phụ thuộc vào nội dung `README.md` gốc.

## Chỗ 1: phần mở đầu

**Cũ:**
```
# RL-ADPath – current A3 workspace

The active registry contains four independent A3 SharpHound snapshots: baseline,
ACL abuse, Kerberoast and restored, plus standalone snapshots admitted by upload.
Original A3 ZIP/JSON bytes are unchanged.
Integrity verification is separate from collection/ground-truth review, which
remains pending. No modeled action executes against AD.
```

**Mới:**
```
# RL-ADPath – research prototype

RL-ADPath is a research prototype for analysing attack paths and ranking choke points
on simulated Active Directory graphs. It is not a production system, and no modeled
action executes against AD.

- **Final method:** goal-aware filtered Q-learning, frozen configuration C5.
- **Main baselines:** traditional static fewest-hop Dijkstra and traditional topology-only Greedy.
- **Main pages:** `/grounded` (one-task analysis of an uploaded ZIP) and `/rl-final-results` (locked holdout evidence).
- **Status:** `READY_WITH_KNOWN_LIMITATIONS`. The final UAT used ADSynth data; there has been no UAT on real SharpHound data outside A3.
- **A3:** historical evidence only, not part of the current demo. Original A3 ZIP/JSON bytes are unchanged.
- **Start here:** `outputs/review3/final_submission_v1/FINAL_HANDOFF.md`.
```

## Chỗ 2: tách phần legacy

Sau câu "Ctrl+C stops the processes owned by the launcher." thêm:

```
Demo steps: `outputs/review3/rl_final_integration_v1/release_uat_v1/DEMO_RUNBOOK.md`.

## Legacy A3 and V2.2 workflows (historical)

Everything below documents earlier stages and is kept for reference.
```

## Xác nhận

- **Không đổi hướng dẫn legacy:** mọi lệnh và đoạn văn từ "Saved A3 results come from…" trở xuống giữ nguyên từng ký tự, chỉ nằm dưới tiêu đề mới. Các đoạn đó vẫn nhắc A3 và "current" theo nghĩa lịch sử; tiêu đề mới làm rõ phạm vi.
- **Mục "Open the application":** giữ nguyên các lệnh; URL trong đó vẫn là `/overview`.
- **Không sửa source hay test.**
- **Khác biệt so với git không do lượt này tạo ra:** `git diff` của README còn hiện dòng 92 cũ (dòng 103 hiện tại): HEAD ghi `Chạy BFS / RL và remediation`, working copy ghi `Chạy Dijkstra / RL và remediation`. Thay đổi này có từ trước. Bằng chứng: đảo ngược đúng hai chỗ ở trên thì SHA-256 trùng khớp với `README.md` trong `integrity_before.json`. Lượt này không đụng tới và không đánh giá dòng đó.

SHA-256 của README mới: xem `FINAL_DELIVERY_MANIFEST.json`.

"""Progress stages for the auto analysis workflow, shared by the API and the worker so they cannot drift.

Two workflows exist and they do not share a head:

* `upload` starts at the ZIP bytes and has to import and build before anything can be analysed.
* `registered_dataset` reuses a dataset that is already in the registry, so it must never claim to be
  "receiving" or "validating" a ZIP; it starts by verifying the frozen configuration.

Fractions are monotonic inside each list. The API writes the first stage of the chosen list and the worker
continues from there, so a run never starts at 20% and then reports 6%.
"""
from __future__ import annotations

UPLOAD_WORKFLOW = 'upload'
REGISTERED_WORKFLOW = 'registered_dataset'

# Everything from provenance onward is identical for both workflows.
_COMMON_TAIL = (
    ('verifying_graph_provenance', 'Đóng gói và kiểm tra nguồn graph', 0.26),
    ('discovering_task', 'Tự chọn mục tiêu phân tích', 0.34),
    ('enumerating_paths', 'Liệt kê đường tấn công chính xác', 0.44),
    ('validating_choke_points', 'Kiểm chứng nút thắt bằng phản thực tế', 0.52),
    ('checking_adaptive_gate', 'Kiểm tra cơ hội thích ứng', 0.60),
    ('training', 'Huấn luyện Q-learning', 0.70),
    ('evaluating_baselines', 'Đánh giá BFS/Dijkstra/DP', 0.88),
    ('replaying', 'Replay và kiểm tra tính hợp lệ', 0.94),
    ('committing_evidence', 'Khóa bằng chứng', 0.98),
    ('completed', 'Hoàn tất', 1.0),
)

UPLOAD_STAGES = (
    ('receiving_zip', 'Nhận tệp ZIP', 0.02),
    ('validating_zip', 'Kiểm tra tệp ZIP', 0.08),
    ('importing_dataset', 'Nhập dữ liệu vào registry', 0.14),
    ('building_graph', 'Dựng graph và danh mục hành động', 0.20),
) + _COMMON_TAIL

REGISTERED_STAGES = (
    ('verifying_frozen_config', 'Kiểm tra cấu hình đã khóa', 0.04),
    ('loading_registered_graph', 'Nạp graph đã đăng ký', 0.14),
) + _COMMON_TAIL

STAGES_BY_WORKFLOW = {UPLOAD_WORKFLOW: UPLOAD_STAGES, REGISTERED_WORKFLOW: REGISTERED_STAGES}
# One label table for every stage id in either workflow.
STAGE_LABELS = {stage: label for stages in STAGES_BY_WORKFLOW.values() for stage, label, _ in stages}
UPLOAD_STAGE_FRACTION = {stage: fraction for stage, _, fraction in UPLOAD_STAGES}
REGISTERED_STAGE_FRACTION = {stage: fraction for stage, _, fraction in REGISTERED_STAGES}
FRACTIONS_BY_WORKFLOW = {UPLOAD_WORKFLOW: UPLOAD_STAGE_FRACTION, REGISTERED_WORKFLOW: REGISTERED_STAGE_FRACTION}

UPLOAD_FIRST_STAGE = UPLOAD_STAGES[0][0]
REGISTERED_FIRST_STAGE = REGISTERED_STAGES[0][0]
TERMINAL_STAGE = 'completed'
# Stages that only make sense when a ZIP was actually received in this run.
UPLOAD_ONLY_STAGES = frozenset({'receiving_zip', 'validating_zip', 'importing_dataset'})


def workflow_of(request):
    """Which stage list a worker request belongs to. Defaults to upload for older records without the field."""
    value = (request or {}).get('workflow')
    return value if value in STAGES_BY_WORKFLOW else UPLOAD_WORKFLOW


def stage_fraction(workflow, stage):
    return FRACTIONS_BY_WORKFLOW.get(workflow, UPLOAD_STAGE_FRACTION).get(stage)


def stage_label(stage):
    return STAGE_LABELS.get(stage, stage)

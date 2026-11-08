"""SHA-256 snapshot for rl_goal_a_model_completion_v1 (audit only). Same protected set as capstone_finalization_integrity.

    python scripts/r3_probes/rl_goal_a_model_integrity.py before|after
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capstone_finalization_integrity as cap  # noqa: E402

cap.OUT = cap.ROOT / 'outputs/review3/rl_goal_a_model_completion_v1'

if __name__ == '__main__':
    cap.main()

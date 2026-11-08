"""SHA-256 snapshot for rl_goal_a_action_model_v3_final. Same protected set as capstone_finalization_integrity
plus the v2 audit folder. Reads only, apart from writing its own JSON.

    python scripts/r3_probes/rl_goal_a_v3_integrity.py before|after
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capstone_finalization_integrity as cap  # noqa: E402

cap.OUT = cap.ROOT / 'outputs/review3/rl_goal_a_action_model_v3_final'
cap.FOLDERS = [*cap.FOLDERS, 'outputs/review3/rl_goal_a_model_completion_v1']
cap.FILES = [*cap.FILES, 'datasets/ad_r3.jsonl', 'datasets/ad_r3_params.json', 'datasets/README.md', 'datasets/PROVENANCE.md',
             'datasets/scripts/make_hard_params.py', 'datasets/scripts/measure_paths.py', 'src/rladpath/actions/action_model.py',
             'src/rladpath/actions/scaled_catalog.py', 'src/rladpath/env/attack_path_env.py', 'src/rladpath/graph/capability_graph.py',
             'src/rladpath/data/neo4j_jsonl.py', 'src/rladpath/domain/state.py']

if __name__ == '__main__':
    cap.main()

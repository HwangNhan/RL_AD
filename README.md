# RL_AD

Gymnasium environment for synthetic Active Directory attack-path research,
with progress-aware action masking and MaskablePPO training. Techniques are
abstract graph transitions, never operations against live machines.

## Setup and run

```bash
python -m pip install -r requirements.txt
python -m unittest -v
python ad_attack_env.py
python train_maskable_ppo.py --dataset datasets/ad_graph_scored.json --output-dir runs/scored_progress
```

## Files

- `ad_attack_env.py`: JSON loader, state transitions, action masks and rewards.
- `train_maskable_ppo.py`: training, model export, evaluation and reward plot.
- `test_ad_attack_env.py`: environment regression tests.
- `datasets/`: synthetic graphs and scoring inputs; see its README for assumptions.

Actions require source access, privilege, credentials, an active edge, and a new
controlled node, higher privilege or new credential. Detection ends the episode
with -100. Surviving steps receive `-1 - 10*detection_prob + 2*exploitability_score`;
success receives +100. Timeout without target capture adds -200. Exploitability
shapes reward; it does not independently sample exploit success.

The large SharpHound-style sample is not directly supported by the RL loader.
The scored graph uses a small synthetic topology with CSV-derived scores and
documented assumptions. One evaluation episode is not evidence of optimality.

Generated models, plots, logs, run outputs and Python caches are excluded from
Git; the training command recreates them. Retrain after changing graph/action
ordering or environment rules.

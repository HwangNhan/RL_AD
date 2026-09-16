"""Train a masked policy and export reproducible evaluation artifacts.

One deterministic-policy episode is a sample, not proof of global optimality.
SOC detection remains stochastic. Default fixture preserves the old baseline;
use --dataset datasets/ad_graph_scored.json to exercise CSV-derived risk scores.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import shutil
from pathlib import Path
from typing import Any

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parent / ".mplconfig"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from gymnasium.utils.env_checker import check_env
from sb3_contrib import MaskablePPO
from sb3_contrib.common.wrappers import ActionMasker
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import DummyVecEnv, VecEnvWrapper

from ad_attack_env import ADAttackEnv, DEFAULT_GRAPH_PATH, load_graph_from_json

ROOT = Path(__file__).resolve().parent


class DeadlineVecEnv(VecEnvWrapper):
    """Keep raw Gymnasium truncation but disable SB3 deadline bootstrapping.

    The -200 deadline is a finite-task failure, not a continuing value target.
    SB3 checks TimeLimit.truncated to add gamma*V(terminal_observation).
    """

    def reset(self):
        return self.venv.reset()

    def step_wait(self):
        obs, rewards, dones, infos = self.venv.step_wait()
        for info in infos:
            if info.get("TimeLimit.truncated", False):
                info["deadline_truncated"] = True
                info["TimeLimit.truncated"] = False
        return obs, rewards, dones, infos


def summarize(values: list[float], seed: int = 2026) -> dict:
    """Mean, sample SD and percentile-bootstrap 95% CI over independent units.

    For the multi-seed report each unit is one training seed's evaluation mean.
    Three seeds give limited uncertainty resolution; this is not a guarantee.
    """
    array = np.asarray(values, dtype=float)
    if array.size == 0:
        raise ValueError("Cannot summarize empty observations")
    samples = np.random.default_rng(seed).choice(array, size=(10000, len(array))).mean(axis=1)
    return {"mean": float(array.mean()), "std": float(array.std(ddof=1)) if len(array)>1 else None,
            "ci95": np.quantile(samples, [0.025, 0.975]).tolist() if len(array)>1 else None,
            "n": len(array), "method": "percentile bootstrap of independent unit means"}


def multi_seed(args) -> None:
    """Run independent training processes and aggregate seed-level metrics."""
    reports = []
    for seed in args.seeds:
        folder = args.output_dir / f"seed_{seed}"
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--dataset", str(args.dataset.resolve()),
                        "--seed", str(seed), "--timesteps", str(args.timesteps),
                        "--eval-episodes", str(args.eval_episodes), "--output-dir", str(folder)], check=True)
        reports.append(json.loads((folder / "artifacts/evaluation.json").read_text()))
    artifacts = args.output_dir / "artifacts"
    models = args.output_dir / "models"
    artifacts.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    summary = {"seeds": args.seeds, "metrics": {key: summarize([r['metrics'][key] for r in reports])
               for key in ['win_rate', 'mean_reward', 'mean_episode_length']},
               "per_seed": [{"seed": r['seed'], **r['metrics']} for r in reports],
               "representative_model_seed": args.seeds[0],
               "note": "First seed is representative, not selected using evaluation performance. CI is across training seeds; few seeds limit inference."}
    first = args.output_dir / f"seed_{args.seeds[0]}"
    shutil.copyfile(first / 'models/maskable_ppo_ad_agent.zip', models / 'maskable_ppo_ad_agent.zip')
    shutil.copyfile(first / 'artifacts/evaluation.json', artifacts / 'evaluation.json')
    fig, ax = plt.subplots(figsize=(10, 5))
    paths = []
    learning_curves = []
    for seed in args.seeds:
        folder = args.output_dir / f"seed_{seed}" / 'artifacts'
        with (folder/'training_episodes.csv').open() as handle:
            rows = list(csv.DictReader(handle))
            returns = np.array([float(r['reward']) for r in rows])
            timesteps = np.array([int(r['timesteps']) for r in rows])
        window = min(50, len(returns))
        smoothed = np.convolve(returns, np.ones(window)/window, mode='valid')
        times = timesteps[window-1:]
        learning_curves.append((times, smoothed))
        ax.plot(times, smoothed, alpha=.4, label=f'seed {seed}')
        paths.append({"training_seed": seed, "evaluation_episodes": json.loads((folder/'optimal_attack_paths.json').read_text())})
    grid = np.linspace(max(t[0] for t, _ in learning_curves), min(t[-1] for t, _ in learning_curves), 100)
    values = np.array([np.interp(grid, times, curve) for times, curve in learning_curves])
    indices = np.random.default_rng(2026).integers(0, len(args.seeds), size=(10000, len(args.seeds)))
    bounds = np.quantile(values[indices].mean(axis=1), [.025, .975], axis=0)
    ax.plot(grid, values.mean(axis=0), color='black', label='Seed mean')
    ax.fill_between(grid, bounds[0], bounds[1], color='gray', alpha=.25, label='Pointwise 95% seed bootstrap CI')
    ax.set(xlabel='Training timesteps', ylabel='Moving average reward', title='Independent training seeds')
    ax.legend(); fig.tight_layout(); fig.savefig(artifacts/'training_convergence.png'); plt.close(fig)
    (artifacts/'optimal_attack_paths.json').write_text(json.dumps(paths, indent=2))
    (artifacts/'multi_seed_summary.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


def mask_fn(env: Any) -> np.ndarray:
    """Expose the underlying environment mask through ActionMasker."""
    return env.unwrapped.action_masks()


class EpisodeRewards(BaseCallback):
    """Capture actual completed-episode returns from Monitor info."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[dict[str, Any]] = []

    def _on_step(self) -> bool:
        for info in self.locals["infos"]:
            if "episode" in info:
                episode = info["episode"]
                self.rows.append({"episode": len(self.rows) + 1,
                                  "timesteps": self.num_timesteps,
                                  "reward": episode["r"], "length": episode["l"],
                                  "success": info.get("is_success", False),
                                  "detected": info.get("intercepted_by_soc", False)})
        return True


def evaluate_episode(dataset: Path, seed: int, model: MaskablePPO | None = None) -> dict[str, Any]:
    """Evaluate a masked random or deterministic learned policy on a fresh env."""
    env = ActionMasker(ADAttackEnv(load_graph_from_json(str(dataset))), mask_fn)
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    terminated = truncated = False
    total = 0.0
    path = []
    try:
        while not (terminated or truncated):
            masks = mask_fn(env)
            if model is None:
                action = int(rng.choice(np.flatnonzero(masks)))
            else:
                prediction, _ = model.predict(obs, action_masks=masks, deterministic=True)
                action = int(np.asarray(prediction).item())
            if not masks[action]:
                raise AssertionError("Policy selected a masked action")
            selected = env.unwrapped.action_manager.actions[action]
            obs, reward, terminated, truncated, info = env.step(action)
            total += reward
            path.append({"step": len(path) + 1, "action": action,
                         "technique": selected.technique_name, "mitre_id": selected.mitre_id,
                         "target": selected.target_node,
                         "resulting_node": env.unwrapped.state.current_node,
                         "reward": reward, "cumulative_reward": total})
        return {"steps": len(path), "reward": total, "success": info["is_success"],
                "detected": info["intercepted_by_soc"], "terminated": terminated,
                "truncated": truncated, "path": path}
    finally:
        env.close()


def main() -> None:
    """Train, save/reload the policy, plot returns and report a masked rollout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_GRAPH_PATH)
    parser.add_argument("--timesteps", type=int, default=30000)
    parser.add_argument("--seed", type=int, default=None, help="Explicit single-seed run")
    parser.add_argument("--seeds", type=int, nargs='+', default=[42, 123, 999])
    parser.add_argument("--eval-episodes", type=int, default=1000)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.timesteps <= 0 or args.eval_episodes <= 0:
        parser.error("--timesteps and --eval-episodes must be positive")
    if args.seed is None:
        if len(args.seeds)<3 or len(set(args.seeds)) != len(args.seeds):
            parser.error("Provide at least three distinct training seeds")
        multi_seed(args)
        return
    torch.set_num_threads(1)
    artifacts = args.output_dir / "artifacts"
    models = args.output_dir / "models"
    artifacts.mkdir(parents=True, exist_ok=True)
    models.mkdir(parents=True, exist_ok=True)
    manager = load_graph_from_json(str(args.dataset))
    raw_env = ADAttackEnv(manager)
    check_env(raw_env, skip_render_check=True)
    env = DeadlineVecEnv(DummyVecEnv([lambda: ActionMasker(Monitor(raw_env), mask_fn)]))
    callback = EpisodeRewards()
    params = dict(learning_rate=3e-4, gamma=0.99, n_steps=2048,
                  batch_size=64, ent_coef=0.01)
    model = MaskablePPO("MultiInputPolicy", env, **params,
                        seed=args.seed, device="cpu", verbose=1)
    try:
        model.learn(total_timesteps=args.timesteps, callback=callback)
        model_path = models / "maskable_ppo_ad_agent.zip"
        model.save(str(model_path))
        trained_steps = model.num_timesteps
    finally:
        env.close()
    if not callback.rows:
        raise RuntimeError("No completed training episodes to plot")
    with (artifacts / "training_episodes.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(callback.rows[0]))
        writer.writeheader()
        writer.writerows(callback.rows)
    rewards = np.array([row["reward"] for row in callback.rows])
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(np.arange(1, len(rewards) + 1), rewards, alpha=0.25, label="Episode return")
    window = min(50, len(rewards))
    ax.plot(np.arange(window, len(rewards) + 1),
            np.convolve(rewards, np.ones(window) / window, mode="valid"),
            label=f"{window}-episode moving average")
    ax.set(xlabel="Completed episode", ylabel="Undiscounted reward",
           title=f"MaskablePPO training returns - {args.dataset.name}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(artifacts / "training_convergence.png", dpi=160)
    plt.close(fig)
    model = MaskablePPO.load(str(model_path), device="cpu")
    random_result = evaluate_episode(args.dataset, args.seed)
    result = evaluate_episode(args.dataset, args.seed, model)
    # Distinct evaluation seed blocks, disjoint from the training seed.
    episodes = [dict(evaluation_seed=100000 + args.seed*10000+i,
                     **evaluate_episode(args.dataset, 100000 + args.seed*10000+i, model))
                for i in range(args.eval_episodes)]
    metrics = {"win_rate": float(np.mean([e['success'] for e in episodes])),
               "mean_reward": float(np.mean([e['reward'] for e in episodes])),
               "mean_episode_length": float(np.mean([e['steps'] for e in episodes]))}
    (artifacts/'optimal_attack_paths.json').write_text(json.dumps(episodes, indent=2))
    report = {"dataset": str(args.dataset.resolve()),
              "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
              "seed": args.seed, "requested_timesteps": args.timesteps,
              "actual_timesteps": trained_steps, "hyperparameters": params,
              "historical_random_steps": 20, "random_current": random_result,
              "learned_policy": result,
              "metrics": metrics, "evaluation_episodes": args.eval_episodes,
              "environment_sha256": hashlib.sha256((ROOT/'ad_attack_env.py').read_bytes()).hexdigest(),
              "training_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "note": "One rollout is not proof of optimality. Historical baseline used old rewards."}
    (artifacts / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nHistorical random baseline: 20 steps (old synthetic demo)")
    print(f"Current random baseline: {random_result['steps']} steps; reward={random_result['reward']:.2f}; success={random_result['success']}")
    print("Learned policy: step | technique | MITRE ID | attempted target | reward | cumulative")
    for row in result["path"]:
        print(f"{row['step']:2} | {row['technique']} | {row['mitre_id']} | {row['target']} | "
              f"{row['reward']:+.2f} | {row['cumulative_reward']:+.2f}")
    print(f"Total={result['reward']:+.2f}; Success={result['success']}; Detected={result['detected']}; Truncated={result['truncated']}")
    print(f"Saved {model_path}; artifacts in {artifacts}")


if __name__ == "__main__":
    main()

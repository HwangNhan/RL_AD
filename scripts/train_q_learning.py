#!/usr/bin/env python3
"""Script to train Q-Learning agent on the toy graph and compare baselines."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import networkx as nx

from src.ad_attack_env import ADPathEnv
from src.graph_builder import load_graph, calculate_path_metrics
from src.q_learning import QLearningAgent, train_q_learning, evaluate_greedy_policy


def get_file_sha256(filepath: Path) -> str:
    """Calculate SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def evaluate_random_agent(env: ADPathEnv, episodes: int, seed: int) -> dict[str, Any]:
    """Run random agent to get baseline success rate."""
    rng = np.random.default_rng(seed)
    successes = 0
    total_reward = 0.0
    for episode in range(episodes):
        obs, info = env.reset(seed=seed + episode)
        done = False
        while not done:
            valid_actions = info["valid_actions"]
            if not valid_actions:
                break
            action = int(rng.choice(valid_actions))
            obs, reward, terminated, truncated, info = env.step(action)
            total_reward += reward
            done = terminated or truncated
        if info["termination_reason"] == "target_reached":
            successes += 1
            
    return {
        "episodes": episodes,
        "successes": successes,
        "success_rate": successes / episodes,
        "mean_reward": total_reward / episodes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tabular Q-Learning agent.")
    parser.add_argument("--episodes", type=int, default=2000, help="Number of training episodes")
    parser.add_argument("--alpha", type=float, default=0.1, help="Learning rate")
    parser.add_argument("--gamma", type=float, default=0.95, help="Discount factor")
    parser.add_argument("--epsilon", type=float, default=1.0, help="Initial epsilon")
    parser.add_argument("--epsilon-min", type=float, default=0.05, help="Minimum epsilon")
    parser.add_argument("--epsilon-decay", type=float, default=0.995, help="Epsilon decay rate")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--max-steps", type=int, default=10, help="Max steps per episode")
    parser.add_argument("--output-dir", type=str, default="runs/q_learning/toy", help="Output directory")
    
    args = parser.parse_args()
    
    dataset_path = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"
    rel_dataset_path = "datasets/toy/toy_ad_graph.json"
    dataset_sha256 = get_file_sha256(dataset_path)
    
    # Ensure output directory exists
    out_dir = ROOT_DIR / args.output_dir / f"seed_{args.seed}"
    out_dir.mkdir(parents=True, exist_ok=True)
    
    print("Loading graph...")
    graph = load_graph(dataset_path)
    env = ADPathEnv(graph, max_steps=args.max_steps)
    
    agent = QLearningAgent(
        action_space_size=env.action_space.n,
        alpha=args.alpha,
        gamma=args.gamma,
        epsilon=args.epsilon,
        epsilon_min=args.epsilon_min,
        epsilon_decay=args.epsilon_decay,
        seed=args.seed
    )
    
    print("\n--- Training configuration ---")
    print(f"Episodes: {args.episodes}")
    print(f"Alpha: {args.alpha}, Gamma: {args.gamma}")
    print(f"Epsilon: {args.epsilon} -> {args.epsilon_min} (decay={args.epsilon_decay})")
    print(f"Seed: {args.seed}")
    
    start_time = time.time()
    metrics_path = out_dir / "training_metrics.csv"
    agent, history = train_q_learning(env, agent, args.episodes, metrics_path=metrics_path)
    train_time_ms = int((time.time() - start_time) * 1000)
    
    print(f"\nTraining time: {train_time_ms} ms")
    print(f"Final epsilon: {agent.epsilon:.4f}")
    
    # Calculate stats
    successes = sum(1 for h in history if h["success"])
    print(f"Overall success rate: {successes/args.episodes:.2%}")
    
    last_100 = history[-100:] if len(history) >= 100 else history
    last_100_success = sum(1 for h in last_100 if h["success"])
    last_100_reward = sum(h["total_reward"] for h in last_100) / len(last_100)
    print(f"Success rate over last 100 episodes: {last_100_success/len(last_100):.2%}")
    print(f"Mean reward over last 100 episodes: {last_100_reward:.2f}")
    
    print("\n--- Greedy evaluation result ---")
    greedy_res = evaluate_greedy_policy(env, agent, seed=args.seed)
    if greedy_res["success"]:
        print("Status: SUCCESS")
    else:
        print("Status: FAILED (Training may not have converged)")
        
    print(f"Learned path: {' -> '.join(greedy_res['path'])}")
    print(f"Steps: {greedy_res['steps']}, Reward: {greedy_res['total_reward']}")
    print(f"Cost: {greedy_res['total_cost']}, Risk: {greedy_res['total_risk']}")
    
    print("\n--- Baselines ---")
    # Random
    random_res = evaluate_random_agent(env, episodes=1000, seed=args.seed)
    print(f"Random Agent (1000 episodes): {random_res['success_rate']:.2%} success")
    
    # BFS
    bfs_path = nx.shortest_path(graph, "U_NHAN", "G_DOMAIN_ADMINS")
    bfs_metrics = calculate_path_metrics(graph, bfs_path)
    print(f"\nBFS path: {' -> '.join(bfs_path)}")
    print(f"Steps: {bfs_metrics['steps']}, Cost: {bfs_metrics['total_cost']}, Risk: {bfs_metrics['total_risk']}")
    
    # Dijkstra
    djk_path = nx.dijkstra_path(graph, "U_NHAN", "G_DOMAIN_ADMINS", weight="cost")
    djk_metrics = calculate_path_metrics(graph, djk_path)
    print(f"\nDijkstra path: {' -> '.join(djk_path)}")
    print(f"Steps: {djk_metrics['steps']}, Cost: {djk_metrics['total_cost']}, Risk: {djk_metrics['total_risk']}")
    
    # Save config
    config = {
        "dataset_path": rel_dataset_path,
        "dataset_sha256": dataset_sha256,
        "episodes": args.episodes,
        "alpha": args.alpha,
        "gamma": args.gamma,
        "initial_epsilon": args.epsilon,
        "epsilon_minimum": args.epsilon_min,
        "epsilon_decay": args.epsilon_decay,
        "seed": args.seed,
        "max_steps": args.max_steps,
        "training_time_milliseconds": train_time_ms
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        
    # Save Q-table
    agent.save(
        out_dir / "q_table.json", 
        env.index_to_node, 
        env.action_to_edge,
        dataset_path=rel_dataset_path,
        dataset_sha256=dataset_sha256
    )
    
    # Save evaluation results
    eval_data = {
        "q_learning": greedy_res,
        "random": random_res,
        "bfs": {
            "success": True,
            "path": bfs_path,
            "steps": bfs_metrics["steps"],
            "total_reward": None,
            "total_cost": bfs_metrics["total_cost"],
            "total_risk": bfs_metrics["total_risk"]
        },
        "dijkstra": {
            "success": True,
            "path": djk_path,
            "steps": djk_metrics["steps"],
            "total_reward": None,
            "total_cost": djk_metrics["total_cost"],
            "total_risk": djk_metrics["total_risk"]
        }
    }
    with open(out_dir / "evaluation.json", "w", encoding="utf-8") as f:
        json.dump(eval_data, f, indent=2)
        
    print(f"\nArtifacts saved to {out_dir}")


if __name__ == "__main__":
    main()

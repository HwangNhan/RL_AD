#!/usr/bin/env python3
"""Run a random agent on the ADPathEnv.

This script tests the Gymnasium environment by selecting random valid actions
for a specified number of episodes.
"""

import argparse
import sys
from pathlib import Path

import numpy as np

# Allow running from repo root
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.ad_attack_env import ADPathEnv
from src.graph_builder import load_graph

DATASET_PATH = ROOT_DIR / "datasets" / "toy" / "toy_ad_graph.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a random agent on ADPathEnv.")
    parser.add_argument("--episodes", type=int, default=10, help="Number of episodes to run.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    args = parser.parse_args()

    if args.episodes <= 0:
        parser.error("--episodes must be a positive integer")

    print(f"Loading graph from {DATASET_PATH}...")
    graph = load_graph(DATASET_PATH)

    env = ADPathEnv(graph=graph)
    
    # Initialize RNG
    rng = np.random.default_rng(args.seed)

    successful_episodes = 0
    total_steps = 0
    total_reward = 0.0

    print(f"\nRunning {args.episodes} episodes with random valid actions...\n")

    for episode in range(1, args.episodes + 1):
        episode_seed = (
            args.seed + episode
            if args.seed is not None
            else None
        )
        obs, info = env.reset(seed=episode_seed)
        done = False
        episode_reward = 0.0

        while not done:
            valid_actions = info["valid_actions"]
            if not valid_actions:
                # Should not happen unless start node is a dead end
                break
                
            # Randomly select a valid action
            action = rng.choice(valid_actions)
            
            obs, reward, terminated, truncated, info = env.step(int(action))
            episode_reward += reward
            done = terminated or truncated

        success = info["termination_reason"] == "target_reached"
        if success:
            successful_episodes += 1
            
        total_steps += info["step_count"]
        total_reward += episode_reward

        print(f"Episode {episode:03d}:")
        print(f"  Success : {success}")
        print(f"  Path    : {' -> '.join(info['path'])}")
        print(f"  Steps   : {info['step_count']}")
        print(f"  Reward  : {episode_reward}")
        print(f"  Cost    : {info['total_cost']}")
        print(f"  Risk    : {info['total_risk']}")
        print(f"  Reason  : {info['termination_reason']}\n")

    print("-" * 40)
    print("Summary:")
    print(f"  Total episodes : {args.episodes}")
    print(f"  Successes      : {successful_episodes}")
    print(f"  Success rate   : {(successful_episodes / args.episodes) * 100:.1f}%")
    print(f"  Mean steps     : {total_steps / args.episodes:.2f}")
    print(f"  Mean reward    : {total_reward / args.episodes:.2f}")


if __name__ == "__main__":
    main()

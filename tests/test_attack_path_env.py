import os
import sys

repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(repo_root, 'src'))

from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv

def test_attack_path_env():
    print("=== Testing AttackPathEnv on V3 (Local Admin) ===")
    dataset_dir = os.path.join(repo_root, "datasets", "A1", "V3_LOCAL_ADMIN", "json")
    G = build_multigraph(load_dataset(dataset_dir))
    actions = build_action_candidates(G)
    
    # Entry: LAB.PTH01
    entry_node = "S-1-5-21-1466586123-1960960237-480500863-1133"
    # Target: WIN01
    target_node = "S-1-5-21-1466586123-1960960237-480500863-1103"
    
    env = AttackPathEnv(G, actions, entry_node=entry_node, target_node=target_node, max_steps=10)
    
    # 1. Reset State
    state, info = env.reset()
    assert entry_node in state, "Entry node is in initial state"
    assert len(state) == 1, "Initial state only contains entry node"
    
    # 2. Privilege Propagation (MemberOf)
    # LAB.PTH01 is a member of GG_RLAD_WIN01_ADMINS (S-...-1128)
    eff_privs = env.get_effective_privileges()
    group_admin_win01 = "S-1-5-21-1466586123-1960960237-480500863-1128"
    assert group_admin_win01 in eff_privs, "Effective privileges automatically includes inherited MemberOf group"
    
    # 3. Available Actions (Preconditions)
    avail = env.get_available_actions()
    assert len(avail) > 0, "Available actions populated based on effective privileges"
    
    # Find the correct action ID that targets WIN01 from the group
    valid_action_id = None
    for a_id in avail:
        if actions[a_id]['target'] == target_node and actions[a_id]['source'] == group_admin_win01:
            valid_action_id = a_id
            break
    assert valid_action_id is not None, "Valid AdminTo action found in available actions"
    
    # 4. Invalid Action Rejection
    # Create a fake action ID
    invalid_action_id = "fake_action_123"
    state_before = set(env.controlled_nodes)
    next_state, reward, term, trunc, info = env.step(invalid_action_id)
    assert set(next_state) == state_before, "State unchanged after invalid action"
    assert reward == env.INVALID_ACTION_PENALTY, "Invalid action penalty applied"
    assert not term, "Invalid action does not terminate episode"
    assert info.get("invalid_action"), "Info dict flags invalid action"
    
    # 5. Valid Action & Transition
    next_state, reward, term, trunc, info = env.step(valid_action_id)
    assert target_node in next_state, "Target node added to state after valid action"
    assert reward == env.GOAL_REWARD, "Goal reward applied on reaching target"
    assert term, "Episode terminates when target is reached"
    assert info.get("reached_target"), "Info dict flags reached_target"
    
    # 6. Dead End / Max Steps 
    env.reset()
    env.max_steps = 1
    dummy_action = None
    for a_id in env.get_available_actions():
        if actions[a_id]['target'] != target_node:
            dummy_action = a_id
            break
            
    if dummy_action:
        _, reward, term, trunc, info = env.step(dummy_action)
        assert trunc, "Episode truncates after max_steps reached"
        assert reward == env.STEP_PENALTY, "Step penalty applied for normal valid action"

if __name__ == "__main__":
    test_attack_path_env()

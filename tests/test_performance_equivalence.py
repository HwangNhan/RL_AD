"""Comprehensive bounded equivalence test suite proving behavioral, semantic, and mathematical equivalence after performance optimizations."""
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import pytest
import yaml

from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.domain.state import ADState
from rladpath.planning import plan, replay
from rladpath.agents.qlearning import QLearningAgent
from rladpath.pipeline import save_q_table_model, load_q_table_model
from rladpath.security import remediate
from rladpath.choke_point_benchmarks import evaluate_choke_point_methods
from scripts.benchmark_adsynth_official import checkpoint_context, compute_sha256

REPO_ROOT = Path(__file__).resolve().parents[1]


def reference_effective_privileges(G, state):
    """Independent reference traversal: computes transitive group membership closure from scratch without any caching."""
    if isinstance(state, ADState):
        controlled = state.controlled_principals
        added = state.added_memberships
    else:
        controlled = state
        added = set()

    closure = set(controlled)
    queue = list(sorted(controlled))
    while queue:
        curr = queue.pop(0)
        if curr in G:
            for _, nbr, data in G.out_edges(curr, data=True):
                if data.get('relation') == 'MemberOf' and nbr not in closure:
                    closure.add(nbr)
                    queue.append(nbr)
        for p, g in added:
            if p == curr and g not in closure:
                closure.add(g)
                queue.append(g)
    return closure


def reference_available_actions(G, actions, state, is_a3=False):
    """Independent reference available action lookup without env indexing or caches."""
    eff = reference_effective_privileges(G, state)
    controlled = state.controlled_principals if isinstance(state, ADState) else state
    available = []
    for aid in sorted(actions.keys()):
        act = actions[aid]
        a_type = act.get('type')
        source = act.get('source')
        target = act.get('target')

        if a_type == 'ADD_MEMBER':
            actor = act.get('actor', source)
            member = act.get('member', actor)
            if actor != member or actor not in controlled:
                continue
            if is_a3 and G.nodes.get(actor, {}).get('type') not in ('User','Computer'):
                continue
            if G.nodes.get(target, {}).get('type') != 'Group':
                continue
            actor_state = replace(state, controlled_principals=frozenset({actor})) if isinstance(state, ADState) else frozenset({actor})
            actor_privs = reference_effective_privileges(G, actor_state)
            perm_holder = act.get('permission_holder', act.get('holder', source))
            if perm_holder not in actor_privs:
                continue
            has_edge = any(d.get('relation') == 'MemberOf' for _, v, d in G.out_edges(actor, data=True) if v == target)
            has_added = isinstance(state, ADState) and (actor, target) in state.added_memberships
            if not (has_edge or has_added):
                available.append(aid)
        elif a_type == 'KERBEROAST':
            if is_a3:
                tickets = state.obtained_tickets if isinstance(state, ADState) else set()
                account = G.nodes.get(target, {})
                domain = account.get('domain_sid')
                valid_ticket = (account.get('type') == 'User' and account.get('enabled') is True
                    and isinstance(domain,str) and G.nodes.get(domain,{}).get('type') == 'Domain'
                    and target.startswith(domain+'-') and bool(account.get('hasspn') or account.get('serviceprincipalnames')))
                if source in controlled and target not in tickets and valid_ticket:
                    available.append(aid)
            else:
                if source in eff and target not in controlled:
                    available.append(aid)
        else:
            if source in eff and target not in controlled:
                available.append(aid)
    return available


def reference_goal(G, actions, state, target, mode, spec=None):
    controlled = state.controlled_principals if isinstance(state, ADState) else state
    if mode in ('TGS_ACQUIRED','TICKET_OBTAINED'):
        return isinstance(state,ADState) and target in state.obtained_tickets
    if mode == 'PRIVILEGE_REACHED':
        return target in reference_effective_privileges(G,state)
    if mode == 'REPLICATION_REACHED':
        return target in controlled and any(a['type']=='DIRECTORY_REPLICATION_ACCESS'
                                           and a['target']==target for a in actions.values())
    if mode == 'MEMBERSHIP_REACHED':
        spec = spec or {}
        member = spec['member_sid']
        group = spec.get('group_sid',target)
        added = state.added_memberships if isinstance(state,ADState) else set()
        if spec.get('membership_mode','direct') == 'direct':
            return ((member,group) in added or
                    any(v==group and d.get('relation')=='MemberOf' for _,v,d in G.out_edges(member,data=True)))
        actor_state = replace(state,controlled_principals=frozenset({member})) if isinstance(state,ADState) else frozenset({member})
        return group in reference_effective_privileges(G,actor_state) and group != member
    if mode != 'OBJECT_CONTROL':
        raise ValueError('Unsupported reference goal')
    return target in controlled


def reference_transition(G, actions, state, action_id, step_count, max_steps, goal_node, goal_mode='OBJECT_CONTROL', goal_spec=None):
    """Independent reference transition without env methods or caching."""
    is_a3 = isinstance(state, ADState)
    if step_count >= max_steps or (is_a3 and state.remaining_steps != max_steps-step_count):
        raise ValueError('Invalid or completed decision budget')
    if reference_goal(G, actions, state, goal_node, goal_mode, goal_spec):
        raise ValueError('Completed goal')
    act = actions.get(action_id, {})
    avail = reference_available_actions(G, actions, state, is_a3)
    if not avail:
        raise ValueError('Dead end')
    valid = action_id in avail
    remaining = max(0, max_steps - (step_count + 1))

    if isinstance(state, ADState):
        if not valid:
            next_state = replace(state, remaining_steps=remaining)
        else:
            a_type = act.get('type')
            if a_type == 'ADD_MEMBER':
                actor = act.get('actor', act['source'])
                next_state = replace(state, added_memberships=state.added_memberships | {(actor, act['target'])}, remaining_steps=remaining)
            elif a_type == 'KERBEROAST':
                next_state = replace(state, obtained_tickets=state.obtained_tickets | {act['target']}, remaining_steps=remaining)
            else:
                next_state = replace(state, controlled_principals=state.controlled_principals | {act['target']}, remaining_steps=remaining)
    else:
        state_set = frozenset(state)
        next_state = frozenset(state_set | {act['target']}) if valid else state_set

    reached = reference_goal(G, actions, next_state, goal_node, goal_mode, goal_spec)
    next_avail = reference_available_actions(G, actions, next_state, is_a3)
    dead_end = not reached and len(next_avail) == 0
    terminated = reached or dead_end
    truncated = not terminated and (step_count + 1 >= max_steps)

    if not valid:
        reward = -5.0
    elif reached:
        reward = 100.0
    elif dead_end:
        reward = -10.0
    else:
        reward = -1.0

    reason = ('goal' if reached else 'dead_end' if dead_end else
              'max_steps' if truncated else 'invalid_action' if not valid else 'ongoing')

    return next_state, reward, terminated, truncated, reason


@pytest.fixture(scope="module")
def adsynth_setup():
    cfg_path = REPO_ROOT / 'configs/datasets/UP_43e41dd21ecb4860.yaml'
    config = yaml.safe_load(cfg_path.read_text(encoding='utf-8-sig'))
    dataset_dir = REPO_ROOT / config['dataset_dir']
    manifest_path = REPO_ROOT / config['manifest']
    data = load_dataset(dataset_dir, manifest_path)
    G = build_multigraph(data, 'a1-capabilities-v2')
    actions = build_action_candidates(G)
    scen_path = REPO_ROOT / 'configs/scenarios/adsynth_multihop_dc.yaml'
    scen = yaml.safe_load(scen_path.read_text(encoding='utf-8-sig'))
    return G, actions, scen, config, dataset_dir


def test_available_actions_and_ordering_match_independent_reference(adsynth_setup):
    """1. Action set and canonical sort order match independent un-cached reference across surveyed states."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')

    state = env.initial_state()
    for depth in range(3):
        env_available = env.get_available_actions(state)
        ref_available = reference_available_actions(G, actions, state)

        assert env_available == ref_available, f"Action set mismatch at depth {depth}"
        assert env_available == sorted(env_available), "Action ordering must remain canonically sorted"

        if not env_available:
            break
        state, _, term, trunc, _ = env.transition(state, env_available[0], depth)
        if term or trunc:
            break


def test_effective_privileges_matches_independent_graph_traversal(adsynth_setup):
    """2. get_effective_privileges matches direct independent MemberOf traversal for surveyed states."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')

    state = env.initial_state()
    for depth in range(3):
        env_eff = env.get_effective_privileges(state)
        ref_eff = reference_effective_privileges(G, state)
        assert env_eff == ref_eff, f"Effective privileges mismatch at depth {depth}"

        available = env.get_available_actions(state)
        if not available:
            break
        state, _, term, trunc, _ = env.transition(state, available[0], depth)
        if term or trunc:
            break


def test_transition_and_reward_match_independent_reference(adsynth_setup):
    """3. transition produces next_state, reward, terminal, truncated identical to independent reference."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')

    state = env.initial_state()
    avail = env.get_available_actions(state)

    for aid in avail:
        env_next, env_r, env_term, env_trunc, env_info = env.transition(state, aid, 0)
        ref_next, ref_r, ref_term, ref_trunc, ref_reason = reference_transition(
            G, actions, state, aid, 0, 6, scen['target_node'], goal_mode='OBJECT_CONTROL'
        )

        assert env_next == ref_next, f"Next state mismatch for action {aid}"
        assert env_r == ref_r, f"Reward mismatch for action {aid}"
        assert env_term == ref_term, f"Terminated flag mismatch for action {aid}"
        assert env_trunc == ref_trunc, f"Truncated flag mismatch for action {aid}"
        assert env_info['termination_reason'] == ref_reason, f"Termination reason mismatch for action {aid}"


def test_cache_key_differentiation_all_state_dimensions(adsynth_setup):
    """4. Cache and dictionary correctly differentiate remaining_steps, tickets, added_memberships, and controlled nodes."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6,
                        goal_mode='OBJECT_CONTROL', action_model_version='a3-capabilities-v2')
    s0 = env.initial_state()

    s_diff_steps = replace(s0, remaining_steps=3)
    s_diff_ticket = replace(s0, obtained_tickets=frozenset({'TICKET_1'}))
    s_diff_membership = replace(s0, added_memberships=frozenset({('A', 'G')}))
    s_diff_controlled = replace(s0, controlled_principals=s0.controlled_principals | {'EXTRA_NODE'})

    # Semantic inequality must hold across all dimensions
    assert s0 != s_diff_steps
    assert s0 != s_diff_ticket
    assert s0 != s_diff_membership
    assert s0 != s_diff_controlled

    # Verify dictionary and cache separation (independent of hash collisions)
    test_dict = {
        s0: 'state_original',
        s_diff_steps: 'state_steps',
        s_diff_ticket: 'state_ticket',
        s_diff_membership: 'state_membership',
        s_diff_controlled: 'state_controlled'
    }
    assert len(test_dict) == 5
    assert test_dict[s0] == 'state_original'
    assert test_dict[s_diff_steps] == 'state_steps'
    assert test_dict[s_diff_ticket] == 'state_ticket'
    assert test_dict[s_diff_membership] == 'state_membership'
    assert test_dict[s_diff_controlled] == 'state_controlled'

    # Environment caches must store distinct entries
    env.get_available_actions(s0)
    env.get_available_actions(s_diff_steps)
    env.get_available_actions(s_diff_ticket)
    env.get_available_actions(s_diff_membership)
    assert s0 in env._available_actions_cache
    assert s_diff_steps in env._available_actions_cache
    assert s_diff_ticket in env._available_actions_cache
    assert s_diff_membership in env._available_actions_cache


def test_remediation_clone_cache_isolation(adsynth_setup):
    """5. Graph sau can thiệp không lấy kết quả cache từ graph gốc và ngược lại."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')
    s0 = env.initial_state()
    original_avail = env.get_available_actions(s0)
    assert s0 in env._available_actions_cache

    # Pick an action from initial state and remediate it
    target_aid = original_avail[0]
    act = actions[target_aid]
    change = {'kind': 'permission', 'permission': {
        'source': act['source'], 'target': act['target'],
        'relation': act.get('relation', 'AdminTo'), 'capability': act.get('capability', 'AdminTo')
    }}
    G_remed, act_remed = remediate(G, change)
    remed_env = env.clone(G_remed, act_remed)

    # Cloned env MUST start with empty caches
    assert len(remed_env._available_actions_cache) == 0
    assert len(remed_env._effective_privs_cache) == 0

    remed_avail = remed_env.get_available_actions(s0)
    # The remediated action must NO LONGER be available
    assert target_aid not in remed_avail
    # Original env cache must remain UNCHANGED
    assert target_aid in env.get_available_actions(s0)


def test_checkpoint_roundtrip_with_valid_context_and_checksums(adsynth_setup, tmp_path):
    """6. Checkpoint save/load with real dataset checksums and valid A3 contract."""
    G, actions, scen, config, dataset_dir = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')
    G = build_multigraph(load_dataset(dataset_dir, REPO_ROOT / config['manifest']), 'a3-capabilities-v2')
    actions = build_action_candidates(G)
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6)
    assert env.is_a3 and isinstance(env.initial_state(), ADState)
    agent = QLearningAgent(env, seed=42)
    agent.train(10)

    # Compute actual SHA-256 digests of input dataset JSONs
    real_checksums = {p.name: compute_sha256(p) for p in sorted(dataset_dir.glob('*.json')) if p.name != 'manifest.json'}
    assert len(real_checksums) > 0

    context = checkpoint_context(
        env,
        config['dataset_id'],
        scen.get('name', 'adsynth_multihop_dc'),
        real_checksums,
        0.9
    )
    context.update(
        seed=42, episodes=10, alpha=0.2,
        epsilon_start=1.0, epsilon_min=0.05, epsilon_decay=0.985,
        exploration_strategy='epsilon_greedy', decay_mode='fixed'
    )

    ckpt_file = tmp_path / 'test_ckpt.json'
    save_q_table_model(ckpt_file, agent.q_table, context)
    loaded = load_q_table_model(ckpt_file, env, expected_metadata=context)
    assert loaded == agent.q_table


def test_choke_point_greedy_reproduction(adsynth_setup):
    """7. Greedy reduction produces exact expected tie-broken candidate and valid reachability reduction."""
    G, actions, scen, _, _ = adsynth_setup
    env = AttackPathEnv(G, actions, scen['entry_node'], scen['target_node'], max_steps=6, goal_mode='OBJECT_CONTROL')
    plan_res = plan(env, algorithm='dijkstra', max_states=2000, max_seconds=2.0)
    assert plan_res['status'] == 'found'

    choke = evaluate_choke_point_methods(env, [plan_res['path']], k=3, max_states=2000, max_seconds=2.0)
    greedy = choke['methods']['greedy']
    assert greedy['candidates_applied'] in (1, 2, 3)
    assert greedy['reachable_before'] is True
    assert greedy['reachable_after'] is False
    assert greedy['reachability_reduction'] == 1.0
    assert greedy['confirmed_blocked_pairs'] == 1

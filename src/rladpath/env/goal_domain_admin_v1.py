"""Goal A of proposal_alignment_final_v1: the agent controls an ACCOUNT that holds Domain Admin privilege, in the model.

    DOMAIN_ADMIN_PRIVILEGE holds in AD state s for target group T  <=>
        there is a principal p in s.controlled_principals with
          * node type of p in ACCOUNT_TYPES (User, Computer): an account, not a group, OU, GPO or domain object, and
          * T in the membership closure of p: MemberOf edges of the graph followed transitively, plus the memberships added in
            this episode (s.added_memberships), with cycles visited once (`AttackPathEnv.get_actor_effective_privileges`).
    T must be a Group whose SID ends in -512 (the Domain Admins RID); the domain is the one in T's SID. Any other target is
    refused (`unsupported`) so the name is never used to grant anything.

What it is not:
  * B (OBJECT_CONTROL, `AttackPathEnv.is_goal` default branch): T itself is a controlled principal. Controlling the group object
    does not make any account a member.
  * C, control of a Domain Controller: not required and not tested.
  * a ticket (KERBEROAST adds to obtained_tickets only) or a failed / detected action (the AD state does not change).

The transition, the legal actions, the reward and the probabilities are the registered ones: this module only changes the
goal predicate. It does not edit any locked file: `DomainAdminAttackPathEnv` subclasses `AttackPathEnv` and only overrides
`is_goal` and `clone`; `DomainAdminGroundedEnv` subclasses `GroundedEnv` and only swaps its base environment.

Simulator conventions kept from the registered model (not AD facts, see GOAL_A_SPEC.md):
  * a membership added by ADD_MEMBER counts at once; real Windows puts group SIDs in the access token at logon, so a new
    membership needs a new logon / ticket before it is usable;
  * controlling a group object lets the agent act with that group's rights in later steps (registered B semantics).
"""
from __future__ import annotations

from collections import deque

from rladpath.domain.state import ADState
from rladpath.env.attack_path_env import AttackPathEnv
from rladpath.env.grounded_transition_v2 import GroundedEnv

GOAL_MODE = 'DOMAIN_ADMIN_PRIVILEGE'
SEMANTICS_VERSION = 'goal-domain-admin-v1'
ACCOUNT_TYPES = frozenset({'User', 'Computer'})
DOMAIN_ADMINS_RID = '512'
MEANING = ('Đạt quyền Domain Admin trong mô hình: tác tử kiểm soát một tài khoản (User hoặc Computer) là thành viên trực tiếp, lồng nhau '
           'hoặc vừa được thêm của nhóm Domain Admins đích (so theo SID). Điều khiển đối tượng nhóm không tính; điều khiển Domain Controller không bắt buộc.')


def check_target(graph, target):
    """None when `target` can be the Domain Admins group of goal A, otherwise the reason it is unsupported."""
    data = graph.nodes.get(target)
    if data is None:
        return 'target_not_in_graph'
    if data.get('type') != 'Group':
        return 'target_not_a_group'
    if str(target).rsplit('-', 1)[-1] != DOMAIN_ADMINS_RID:
        return 'target_is_not_domain_admins_rid_512'
    return None


def _member_index(graph):
    index = {}
    for u, v, data in graph.edges(data=True):
        if data.get('relation') == 'MemberOf':
            index.setdefault(u, []).append(v)
    return index


def static_admin_accounts(graph, target):
    """Accounts whose graph membership closure (no added membership) contains `target`."""
    reverse = {}
    for u, targets in _member_index(graph).items():
        for v in targets:
            reverse.setdefault(v, []).append(u)
    seen, queue = {target}, deque([target])
    while queue:
        g = queue.popleft()
        for u in reverse.get(g, ()):
            if u not in seen:
                seen.add(u)
                queue.append(u)
    return frozenset(p for p in seen if graph.nodes[p].get('type') in ACCOUNT_TYPES)


def admin_accounts(base_env, ad_state, target):
    """Controlled accounts that hold `target` in their membership closure, sorted. The slow, obviously correct form."""
    return sorted(p for p in ad_state.controlled_principals
                  if base_env.G.nodes.get(p, {}).get('type') in ACCOUNT_TYPES and target in base_env.get_actor_effective_privileges(p, ad_state))


class DomainAdminAttackPathEnv(AttackPathEnv):
    GOAL_MODES = AttackPathEnv.GOAL_MODES | {GOAL_MODE}

    def __init__(self, G, actions_dict, entry_node=None, target_node=None, max_steps=100, goal_mode=GOAL_MODE, goal_spec=None,
                 action_model_version=None, reward_config=None):
        if goal_mode != GOAL_MODE:
            raise ValueError(f'DomainAdminAttackPathEnv only serves {GOAL_MODE}')
        reason = check_target(G, target_node)
        if reason:
            raise ValueError(f'{GOAL_MODE} unsupported: {reason}')
        super().__init__(G, actions_dict, entry_node, target_node, max_steps, 'OBJECT_CONTROL', None, action_model_version, reward_config)
        self.goal_mode = GOAL_MODE
        self.goal_spec = {'goal_mode': GOAL_MODE, 'target': target_node, 'account_types': sorted(ACCOUNT_TYPES), 'semantics_version': SEMANTICS_VERSION}
        self._static_admins = static_admin_accounts(G, target_node)

    def is_goal(self, state=None):
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)
        if not isinstance(state, ADState):
            raise TypeError(f'{GOAL_MODE} needs ADState semantics')
        if not state.added_memberships:
            # Same answer as admin_accounts(...) when nothing was added: the closure is the graph's own (tested).
            return not self._static_admins.isdisjoint(state.controlled_principals)
        return bool(admin_accounts(self, state, self.target_node))

    def clone(self, graph=None, actions_dict=None):
        return DomainAdminAttackPathEnv(self.G if graph is None else graph, self.actions_dict if actions_dict is None else actions_dict,
                                        entry_node=self.entry_node, target_node=self.target_node, max_steps=self.max_steps,
                                        action_model_version=self.action_model_version, reward_config=self.reward_config)


class DomainAdminGroundedEnv(GroundedEnv):
    """The registered grounded MDP with goal A. Outcomes, rewards, masking and probabilities are GroundedEnv's own."""

    def __init__(self, graph, actions, entry, target, horizon, manifest, goal_mode=GOAL_MODE):
        if goal_mode != GOAL_MODE:
            raise ValueError(f'DomainAdminGroundedEnv only serves {GOAL_MODE}')
        reason = check_target(graph, target)
        if reason:
            raise ValueError(f'{GOAL_MODE} unsupported: {reason}')
        super().__init__(graph, actions, entry, target, horizon, manifest, 'OBJECT_CONTROL')
        self.base_env = DomainAdminAttackPathEnv(graph, actions, entry, target, horizon, action_model_version='a3-capabilities-v2')
        self.goal_mode = GOAL_MODE


def make_env(graph, actions, entry, target, horizon, manifest, goal_mode):
    """GroundedEnv for every registered goal mode, DomainAdminGroundedEnv for goal A."""
    cls = DomainAdminGroundedEnv if goal_mode == GOAL_MODE else GroundedEnv
    return cls(graph, actions, entry, target, horizon, manifest, goal_mode)


def remove_edges(env, graph, actions, removed, manifest):
    """choke_ranking_v1.remove_edges for any goal: same graph, manifest, endpoints, horizon and goal, removed actions deleted."""
    kept = {a: v for a, v in actions.items() if a not in set(removed)}
    return make_env(graph, kept, env.entry_node, env.target_node, env.max_steps, manifest, env.goal_mode)


def with_horizon(env, graph, actions, manifest, horizon):
    return make_env(graph, actions, env.entry_node, env.target_node, int(horizon), manifest, env.goal_mode)


def object_control(ad_state, target):
    return target in ad_state.controlled_principals


def describe(base_env, ad_state, target):
    """Goal A and goal B of one AD state, for reports and fixtures."""
    accounts = admin_accounts(base_env, ad_state, target)
    return {'goal_a_domain_admin_privilege': bool(accounts), 'admin_accounts': accounts, 'goal_b_object_control': object_control(ad_state, target)}

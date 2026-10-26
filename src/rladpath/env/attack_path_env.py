from collections import deque
from rladpath.rewards import reward_contract, validate_sensitivity, validate_r2_config
from rladpath.domain.state import ADState
from rladpath.domain.capabilities import supports_self_add, ticket_target
from rladpath.scenarios import resolve_and_validate_goal_spec


class AttackPathEnv:
    """R1 finite-horizon task with an additive direct-control state.

    Budget exhaustion ends the task return (custom API flag: truncated).
    With one fixed entry and valid actions only, elapsed steps = len(state)-1.
    Invalid actions consume budget without growing state; callers of the pure
    transition must therefore supply their actual elapsed step count.
    """
    GOAL_REWARD = 100.0
    STEP_PENALTY = -1.0
    DEAD_END_PENALTY = -10.0
    INVALID_ACTION_PENALTY = -5.0

    GOAL_MODES = {'OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED',
                  'TGS_ACQUIRED', 'TICKET_OBTAINED', 'MEMBERSHIP_REACHED'}

    def __init__(self, G, actions_dict, entry_node=None, target_node=None, max_steps=100,
                 goal_mode='OBJECT_CONTROL', goal_spec=None, action_model_version=None, reward_config=None):
        if max_steps < 1:
            raise ValueError('max_steps must be positive')
        self.G = G
        self.actions_dict = actions_dict
        self.action_ids = sorted(actions_dict)
        self.entry_node = entry_node
        self.target_node = target_node
        self.max_steps = max_steps
        if not isinstance(goal_mode, str) or goal_mode not in self.GOAL_MODES:
            raise ValueError(f'Unsupported goal mode: {goal_mode}')
        self.goal_mode = goal_mode
        self.goal_spec = resolve_and_validate_goal_spec(
            {'goal_mode': goal_mode, 'goal_spec': goal_spec if goal_spec is not None else {}},
            G, entry_node, target_node)
        if goal_mode == 'REPLICATION_REACHED' and G.nodes.get(target_node, {}).get('type') != 'Domain':
            raise ValueError('REPLICATION_REACHED requires a Domain target')
        version = action_model_version or G.graph.get('action_model_version', 'a1-capabilities-v2')
        if version == 'a3-domain-auth-v1':
            raise ValueError("Action model 'a3-domain-auth-v1' is deprecated and unsupported; upgrade to 'a3-capabilities-v2'")
        if version not in ('a1-capabilities-v2', 'a3-capabilities-v2'):
            raise ValueError(f'Unsupported action model version: {version}')
        self.action_model_version = version
        if reward_config is not None:
            if isinstance(reward_config, dict) and reward_config.get('profile') == 'R2_MULTI_OBJECTIVE_V1':
                self.reward_config = validate_r2_config(reward_config)
                self.STEP_PENALTY = self.reward_config['step']
                self.GOAL_REWARD = self.reward_config['goal']
                self.INVALID_ACTION_PENALTY = self.reward_config['invalid_action']
                self.DEAD_END_PENALTY = self.reward_config['dead_end']
            else:
                self.reward_config = validate_sensitivity(reward_config)
                if not self.is_a3:
                    raise ValueError('Reward sensitivity requires A3 state semantics')
                self.STEP_PENALTY = self.reward_config['step']
        else:
            self.reward_config = None
        self.directly_controlled_nodes = set()
        self.current_state = None
        self.step_count = 0
        self.history = []
        self._actions_by_source = {}
        for aid in self.action_ids:
            act = self.actions_dict[aid]
            src = act.get('actor', act.get('source')) if act.get('type') == 'ADD_MEMBER' else act.get('source')
            if src not in self._actions_by_source:
                self._actions_by_source[src] = []
            self._actions_by_source[src].append(aid)

        # Bounded instance-scoped pure caches (never shared across graph clones)
        self._effective_privs_cache = {}
        self._available_actions_cache = {}

    def clone(self, graph=None, actions_dict=None):
        """Clone environment instance, preserving goal_spec, horizon, endpoints and version."""
        G = self.G if graph is None else graph
        actions = self.actions_dict if actions_dict is None else actions_dict
        return AttackPathEnv(
            G,
            actions,
            entry_node=self.entry_node,
            target_node=self.target_node,
            max_steps=self.max_steps,
            goal_mode=self.goal_mode,
            goal_spec=self.goal_spec,
            action_model_version=self.action_model_version,
            reward_config=self.reward_config,
        )

    @property
    def is_a3(self) -> bool:
        return self.action_model_version == 'a3-capabilities-v2'

    def _validate_state_type(self, state):
        if self.is_a3:
            if not isinstance(state, ADState):
                raise TypeError(f"A3 environment requires ADState, got {type(state).__name__}")
        else:
            if isinstance(state, ADState):
                raise TypeError("A1 environment requires frozenset/set, got ADState")

    @property
    def controlled_nodes(self):
        """Compatibility alias; membership closure never mutates direct control."""
        return self.directly_controlled_nodes

    @controlled_nodes.setter
    def controlled_nodes(self, value):
        self.directly_controlled_nodes = set(value)

    def initial_state(self):
        """Returns the canonical initial state for the configured action model."""
        if self.is_a3:
            return ADState(
                controlled_principals=frozenset({self.entry_node}) if self.entry_node is not None else frozenset(),
                added_memberships=frozenset(),
                obtained_tickets=frozenset(),
                remaining_steps=self.max_steps
            )
        return frozenset({self.entry_node}) if self.entry_node is not None else frozenset()

    def is_member(self, member_sid: str, group_sid: str, state=None, mode: str = 'direct') -> bool:
        """Determines if member_sid is a direct or effective member of group_sid in given state."""
        if mode not in ('direct', 'effective'):
            raise ValueError(f'Unsupported membership_mode: {mode}')
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)

        # 1. Direct edge in G
        has_direct_graph = self.G.has_edge(member_sid, group_sid) and (
            self.G.get_edge_data(member_sid, group_sid, {}).get('relation') == 'MemberOf'
            if not self.G.is_multigraph()
            else any(d.get('relation') == 'MemberOf' for d in self.G.get_edge_data(member_sid, group_sid).values())
        )

        # 2. Direct added_memberships
        added = state.added_memberships if isinstance(state, ADState) else set()
        has_direct_added = (member_sid, group_sid) in added

        if has_direct_graph or has_direct_added:
            return True

        if mode == 'direct':
            return False

        # 3. Transitive closure starting ONLY from member_sid
        visited = {member_sid}
        queue = deque([member_sid])
        while queue:
            curr = queue.popleft()
            if curr in self.G:
                for _, neighbor, data in self.G.out_edges(curr, data=True):
                    if data.get('relation') == 'MemberOf' and neighbor not in visited:
                        if neighbor == group_sid:
                            return True
                        visited.add(neighbor)
                        queue.append(neighbor)
            for u, g in added:
                if u == curr and g not in visited:
                    if g == group_sid:
                        return True
                    visited.add(g)
                    queue.append(g)
        return False

    def is_goal(self, state=None):
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)
        if self.goal_mode in ('TGS_ACQUIRED', 'TICKET_OBTAINED'):
            if isinstance(state, ADState):
                return self.target_node is not None and self.target_node in state.obtained_tickets
            return False
        if self.goal_mode == 'MEMBERSHIP_REACHED':
            member_sid = self.goal_spec.get('member_sid', self.entry_node)
            group_sid = self.goal_spec.get('group_sid', self.target_node)
            mode = self.goal_spec.get('membership_mode', 'direct')
            return self.is_member(member_sid, group_sid, state=state, mode=mode)
        if self.goal_mode == 'PRIVILEGE_REACHED':
            privileges = self.get_effective_privileges(state)
            return self.target_node is not None and self.target_node in privileges
        if self.goal_mode == 'REPLICATION_REACHED':
            controlled = state.controlled_principals if isinstance(state, ADState) else state
            return self.target_node in controlled and any(a['type'] == 'DIRECTORY_REPLICATION_ACCESS'
                                                          and a['target'] == self.target_node for a in self.actions_dict.values())
        controlled = state.controlled_principals if isinstance(state, ADState) else state
        return self.target_node is not None and self.target_node in controlled

    def get_tabular_state(self):
        if self.is_a3:
            return self.current_state if self.current_state is not None else self.initial_state()
        return frozenset(self.controlled_nodes)

    def reset(self, entry_node=None, target_node=None):
        self._effective_privs_cache.clear()
        self._available_actions_cache.clear()
        if entry_node is not None:
            self.entry_node = entry_node
        if target_node is not None:
            self.target_node = target_node
        self.step_count = 0
        self.history = []
        if self.is_a3:
            self.current_state = self.initial_state()
            self.controlled_nodes = set(self.current_state.controlled_principals)
            state = self.current_state
        else:
            self.controlled_nodes = {self.entry_node} if self.entry_node is not None else set()
            state = self.get_tabular_state()
        reached = self.is_goal(state)
        available = self.get_available_actions(state)
        return state, {'entry_node': self.entry_node, 'target_node': self.target_node,
                       'available_action_count': len(available), 'reached_target': reached,
                       'dead_end': not reached and not available, 'goal_mode': self.goal_mode}

    def get_effective_privileges(self, state=None):
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)

        # Instance-scoped cache
        cached = self._effective_privs_cache.get(state)
        if cached is not None:
            return set(cached)

        if isinstance(state, ADState):
            effective = set(state.controlled_principals)
            added_memberships = state.added_memberships
        else:
            effective = set(self.controlled_nodes if state is None else state)
            added_memberships = set()

        queue = deque(sorted(effective))
        while queue:
            node = queue.popleft()
            if node in self.G:
                for _, neighbor, data in self.G.out_edges(node, data=True):
                    if data.get('relation') == 'MemberOf' and neighbor not in effective:
                        effective.add(neighbor)
                        queue.append(neighbor)
            for p, g in added_memberships:
                if p == node and g not in effective:
                    effective.add(g)
                    queue.append(g)

        if len(self._effective_privs_cache) < 10000:
            self._effective_privs_cache[state] = frozenset(effective)
        return set(effective)

    def get_actor_effective_privileges(self, actor: str, state=None) -> set[str]:
        """Compute transitive group membership closure strictly for a specific actor.
        
        Traverses MemberOf edges starting strictly from actor in self.G, plus any
        (actor, g) pairs in state.added_memberships (and subsequent group-to-group memberships).
        """
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)
        added_memberships = state.added_memberships if isinstance(state, ADState) else set()

        effective = {actor}
        queue = deque([actor])
        while queue:
            curr = queue.popleft()
            if curr in self.G:
                for _, neighbor, data in self.G.out_edges(curr, data=True):
                    if data.get('relation') == 'MemberOf' and neighbor not in effective:
                        effective.add(neighbor)
                        queue.append(neighbor)
            for p, g in added_memberships:
                if p == curr and g not in effective:
                    effective.add(g)
                    queue.append(g)
        return effective

    def get_available_actions(self, state=None):
        state = self.get_tabular_state() if state is None else state
        self._validate_state_type(state)

        # Instance-scoped bounded cache for exact state
        cached = self._available_actions_cache.get(state)
        if cached is not None:
            return list(cached)

        effective = self.get_effective_privileges(state)
        controlled = state.controlled_principals if isinstance(state, ADState) else state
        obtained_tickets = state.obtained_tickets if isinstance(state, ADState) else set()
        added_memberships = state.added_memberships if isinstance(state, ADState) else set()

        available = []
        candidate_aids = []
        for p in effective:
            if p in self._actions_by_source:
                candidate_aids.extend(self._actions_by_source[p])
        candidate_aids.sort()
        for aid in candidate_aids:
            act = self.actions_dict[aid]
            a_type = act.get('type')
            source = act.get('source')
            target = act.get('target')

            if a_type == 'ADD_MEMBER':
                actor = act.get('actor', source)
                member = act.get('member', actor)
                if actor != member:
                    continue
                if self.is_a3 and not supports_self_add(self.G, actor):
                    continue
                if actor not in controlled:
                    continue
                if self.G.nodes.get(target, {}).get('type') != 'Group':
                    continue
                perm_holder = act.get('permission_holder', source)
                actor_privs = self.get_actor_effective_privileges(actor, state=state)
                if perm_holder not in actor_privs:
                    continue
                if not self.is_member(actor, target, state=state, mode='direct'):
                    available.append(aid)
            elif a_type == 'KERBEROAST':
                if self.is_a3:
                    if source in controlled and target not in obtained_tickets and ticket_target(self.G, target):
                        available.append(aid)
                else:
                    if source in effective and target not in controlled:
                        available.append(aid)
            else:
                if source in effective and target not in controlled:
                    available.append(aid)

        if len(self._available_actions_cache) < 10000:
            self._available_actions_cache[state] = tuple(available)

        return available

    def with_reward(self, config):
        return AttackPathEnv(self.G,self.actions_dict,self.entry_node,self.target_node,self.max_steps,
                             self.goal_mode,self.goal_spec,self.action_model_version,reward_config=config)

    def reward_breakdown(self, valid_action, reached_target, dead_end, action=None):
        contract = reward_contract(self)
        if contract['profile'] == 'R2_MULTI_OBJECTIVE_V1':
            params = contract['weights']
            if not valid_action:
                invalid_comp = params['invalid_action']
                return {
                    'base_component': 0.0,
                    'goal_component': 0.0,
                    'invalid_dead_end_component': invalid_comp,
                    'step_component': 0.0,
                    'action_cost_component': 0.0,
                    'risk_proxy_component': 0.0,
                    'invalid_component': invalid_comp,
                    'dead_end_component': 0.0,
                    'total': invalid_comp,
                    'profile': contract['profile'],
                    'version': contract['version'],
                    'parameter_status': contract['parameter_status'],
                    'source': contract['parameter_source']
                }

            goal_comp = params['goal'] if reached_target else 0.0
            dead_end_comp = params['dead_end'] if dead_end else 0.0
            step_comp = params['step']

            act_dict = action or {}
            act_type = act_dict.get('type') or act_dict.get('capability') or ''

            action_cost_comp = 0.0
            if params['action_cost_enabled']:
                weight = params['action_weights'].get(act_type, params['action_weights'].get('default', 1.0))
                action_cost_comp = -float(weight)

            risk_proxy_comp = 0.0
            if params['detection_proxy_enabled']:
                upper_type = str(act_type).upper()
                if any(k in upper_type for k in ('KERBEROAST', 'HASSPN', 'ADD_MEMBER', 'ADDMEMBER', 'WRITEDACL')):
                    risk_proxy_comp = float(params['detection_proxy_penalty'])

            total = goal_comp + step_comp + action_cost_comp + risk_proxy_comp + dead_end_comp
            base_comp = step_comp + action_cost_comp + risk_proxy_comp

            return {
                'base_component': base_comp,
                'goal_component': goal_comp,
                'invalid_dead_end_component': dead_end_comp,
                'step_component': step_comp,
                'action_cost_component': action_cost_comp,
                'risk_proxy_component': risk_proxy_comp,
                'invalid_component': 0.0,
                'dead_end_component': dead_end_comp,
                'total': total,
                'profile': contract['profile'],
                'version': contract['version'],
                'parameter_status': contract['parameter_status'],
                'source': contract['parameter_source']
            }

        base = goal = penalty = 0.0
        if not valid_action:
            penalty = self.INVALID_ACTION_PENALTY
        elif reached_target:
            goal = self.GOAL_REWARD
        elif dead_end:
            penalty = self.DEAD_END_PENALTY
        else:
            base = self.STEP_PENALTY
        return {
            'base_component': base,
            'goal_component': goal,
            'invalid_dead_end_component': penalty,
            'total': base + goal + penalty,
            'profile': contract['profile'],
            'version': contract['version'],
            'parameter_status': contract['parameter_status'],
            'source': contract['parameter_source']
        }

    def compute_reward(self, terminated, truncated, valid_action, dead_end, reached_target, action=None):
        if self.reward_config and self.reward_config.get('profile') == 'R2_MULTI_OBJECTIVE_V1':
            return self.reward_breakdown(valid_action, reached_target, dead_end, action)['total']
        if not valid_action:
            return self.INVALID_ACTION_PENALTY
        if reached_target:
            return self.GOAL_REWARD
        if dead_end:
            return self.DEAD_END_PENALTY
        return self.STEP_PENALTY

    def transition(self, state, action_id, step_count):
        """Pure transition: no mutation of environment, history, or step count."""
        self._validate_state_type(state)
        if isinstance(state, ADState):
            if state.remaining_steps <= 0:
                raise ValueError('Cannot step a completed episode; reset first')
            expected_remaining = max(0, self.max_steps - step_count)
            if state.remaining_steps != expected_remaining:
                raise ValueError(
                    f"State remaining_steps ({state.remaining_steps}) does not match "
                    f"step_count ({step_count}) for max_steps={self.max_steps}"
                )
        else:
            if step_count >= self.max_steps:
                raise ValueError('Cannot step a completed episode; reset first')

        if self.is_goal(state):
            raise ValueError('Cannot step a completed episode; reset first')
        available = self.get_available_actions(state)
        if not available:
            raise ValueError('Cannot step a completed episode; reset first')

        action = self.actions_dict.get(action_id, {})
        valid = action_id in available
        remaining = max(0, self.max_steps - (step_count + 1))

        if isinstance(state, ADState):
            if not valid:
                next_state = ADState(
                    controlled_principals=state.controlled_principals,
                    added_memberships=state.added_memberships,
                    obtained_tickets=state.obtained_tickets,
                    remaining_steps=remaining
                )
            else:
                a_type = action.get('type')
                if a_type == 'ADD_MEMBER':
                    actor = action.get('actor', action['source'])
                    next_state = ADState(
                        controlled_principals=state.controlled_principals,
                        added_memberships=state.added_memberships | {(actor, action['target'])},
                        obtained_tickets=state.obtained_tickets,
                        remaining_steps=remaining
                    )
                elif a_type == 'KERBEROAST':
                    next_state = ADState(
                        controlled_principals=state.controlled_principals,
                        added_memberships=state.added_memberships,
                        obtained_tickets=state.obtained_tickets | {action['target']},
                        remaining_steps=remaining
                    )
                else:
                    next_state = ADState(
                        controlled_principals=state.controlled_principals | {action['target']},
                        added_memberships=state.added_memberships,
                        obtained_tickets=state.obtained_tickets,
                        remaining_steps=remaining
                    )
        else:
            state = frozenset(state)
            next_state = frozenset(state | {action['target']}) if valid else state

        reached = self.is_goal(next_state)
        available_count = len(self.get_available_actions(next_state))
        dead_end = not reached and available_count == 0
        terminated = reached or dead_end
        truncated = not terminated and step_count + 1 >= self.max_steps
        reason = ('goal' if reached else 'dead_end' if dead_end else
                  'max_steps' if truncated else 'invalid_action' if not valid else 'ongoing')
        reward = self.compute_reward(terminated, truncated, valid, dead_end, reached, action)
        breakdown = self.reward_breakdown(valid, reached, dead_end, action)
        info = {'action_id': action_id, 'action_type': action.get('type'),
                'source_node': action.get('source'), 'target_node': action.get('target'),
                'capability': action.get('capability'), 'valid_action': valid,
                'invalid_action': not valid, 'reached_target': reached, 'dead_end': dead_end,
                'terminated': terminated, 'truncated': truncated, 'termination_reason': reason,
                'step_count': step_count + 1, 'available_action_count': available_count,
                'reward': reward,
                'reward_breakdown': {**breakdown, 'terminal': terminated, 'truncated': truncated}}
        return next_state, reward, terminated, truncated, info

    def step(self, action_id):
        result = self.transition(self.get_tabular_state(), action_id, self.step_count)
        state, _, _, _, info = result
        if isinstance(state, ADState):
            self.current_state = state
            self.controlled_nodes = set(state.controlled_principals)
        else:
            self.controlled_nodes = set(state)
        self.step_count = info['step_count']
        self.history.append(dict(info))
        return result

"""Action model a3-capabilities-v3-goal-a: state, lazy actions, successor, goal A predicate, and the grounded MDP.

Specification (locked before this code): outputs/review3/rl_goal_a_action_model_v3_final/ACTION_MODEL_V3_SPEC.md and
GOAL_A_PREDICATE_SPEC.yaml. Every relation is a state-transition label of a research simulator on a synthetic graph.

State (V3State): accounts (controlled User/Computer accounts, never a Group), admin_hosts (local admin), members_added,
granted (objects on which the attacker granted itself GenericAll), owned (objects whose owner the attacker set), remaining_steps.
E(s) = accounts plus the membership closure of each account (static MemberOf + members_added). A right (holder, right, target)
is usable when holder is in E(s); a granted object gives the virtual holder ATTACKER_GRANT GenericAll on it.

Actions are generated per state from indexes (holder -> rights), never as a users x groups product. An action keeps the v2
identity (id and fields) when it is the same relation instance as a v2 action, so its manifest probabilities are bit-identical.

Transition, reward and probabilities are grounded_transition_v2's: V3GroundedEnv only replaces the AD-state part.
Nothing here reads a probability for a decision, a reward table, a Q value, a DP value or a baseline.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field, replace
import re

from rladpath.actions.action_model import get_stable_action_id
from rladpath.env import grounded_transition_v2 as gt2
from rladpath.env.grounded_transition_v2 import EdgeProbabilities, GroundedEnv, GroundedState, check_edge
from .adapter import build_v3_manifest, v3_edge_key, validate_no_stop

MODEL_VERSION = 'a3-capabilities-v3-goal-a'
GOAL_MODE = 'DOMAIN_ADMIN_PRIVILEGE_V3'
SEMANTICS_VERSION = 'goal-a-v3'
STOP_ACTION_ID = '__GOAL_A_V3_VOLUNTARY_STOP__'
DOMAIN_SID = re.compile(r'^S-1-5-21-\d+-\d+-\d+$')
ACCOUNT_SID = re.compile(r'^S-1-5-21-\d+-\d+-\d+-\d+$')
GRANT_HOLDER = 'ATTACKER_GRANT'
OWNER_HOLDER = 'ATTACKER_OWNER'
GROUP_WRITE = ('AddMember', 'GenericAll', 'GenericWrite')        # write the member attribute (B7, B1, B2)
USER_TAKEOVER = ('GenericAll', 'ForceChangePassword', 'AllExtendedRights')   # B1, B8, B9
LAPS_READ = ('ReadLAPSPassword', 'AllExtendedRights', 'GenericAll')          # B10, B9, B1, only when haslaps
OBJECT_TYPES = ('User', 'Group', 'Computer')


@dataclass(frozen=True)
class V3State:
    accounts: frozenset = field(default_factory=frozenset)
    admin_hosts: frozenset = field(default_factory=frozenset)
    members_added: frozenset = field(default_factory=frozenset)
    granted: frozenset = field(default_factory=frozenset)
    owned: frozenset = field(default_factory=frozenset)
    remaining_steps: int = 0

    # Read-only views under the v2 names, so shared code that keys an AD state (cache keys, baselines) keys it uniquely.
    @property
    def controlled_principals(self):
        return self.accounts | {f'admin:{c}' for c in self.admin_hosts} | {f'grant:{o}' for o in self.granted} | {f'owner:{o}' for o in self.owned}

    @property
    def added_memberships(self):
        return self.members_added

    @property
    def obtained_tickets(self):
        return frozenset()

    def key(self):
        return (self.accounts, self.admin_hosts, self.members_added, self.granted, self.owned)

    def canonical_sort_key(self):
        return (self.remaining_steps, tuple(sorted(self.accounts)), tuple(sorted(self.admin_hosts)), tuple(sorted(self.members_added)),
                tuple(sorted(self.granted)), tuple(sorted(self.owned)))


def target_problem(facts, target):
    """None when `target` can be the Domain Admins group of goal A v3, else the reason (GOAL_A_PREDICATE_SPEC.yaml target.refuse)."""
    if target not in facts.types:
        return 'not_in_graph'
    if facts.types[target] != 'Group':
        return 'not_a_group'
    if not isinstance(target, str) or not ACCOUNT_SID.match(target):
        return 'sid_format_invalid'
    domain, rid = target.rsplit('-', 1)
    if rid != '512':
        return 'rid_not_512'
    if not DOMAIN_SID.match(domain) or facts.domain_sid.get(target) != domain:
        return 'domain_sid_mismatch'
    return None


def entry_problem(facts, entry):
    if facts.types.get(entry) not in ('User', 'Computer'):
        return 'entry_not_an_account'
    if facts.enabled.get(entry) is not True:
        return 'entry_disabled'
    return None


def relevance(facts, target):
    """Goal-relevance slice of v3 (SPEC_AMENDMENT_2), the counterpart of v2's choke_point_ground_truth.dependency_slice.

    Backward fixpoint over the effects an action can produce, from goal A: an account in the target's closure, or a membership in a
    group whose static closure holds the target. Returns (needed accounts, needed groups, needed hosts). An action whose effect is
    none of these can never be on a successful path to the goal (its effect is never read by any action or by the goal), so leaving
    it out changes no reachable goal sequence and no optimal value. Topology only: no probability, reward, Q or DP is read."""
    types, enabled = facts.types, facts.enabled
    rev_member = defaultdict(set)
    for m, gs in facts.member_of.items():
        for g in gs:
            rev_member[g].add(m)
    by_target = defaultdict(list)
    for holder, right, obj in facts.rights:
        by_target[obj].append((holder, right))
    admins_of = defaultdict(set)
    for holder, computer in facts.admin_to:
        admins_of[computer].add(holder)
    session_hosts = defaultdict(set)
    for computer, user in facts.sessions:
        session_hosts[user].add(computer)

    def below(group):
        """Principals whose static closure holds `group` (members, transitively)."""
        seen, queue = {group}, deque([group])
        while queue:
            for m in rev_member[queue.popleft()]:
                if m not in seen:
                    seen.add(m)
                    queue.append(m)
        return seen

    NA, NG, NH = set(), set(), set()
    work = deque()

    def need_effective(h):
        if types.get(h) == 'Group':
            for p in below(h):
                if types.get(p) == 'Group':
                    work.append(('G', p))
                elif types.get(p) in ('User', 'Computer'):
                    work.append(('A', p))
        elif types.get(h) in ('User', 'Computer'):
            work.append(('A', h))

    need_effective(target)
    while work:
        kind, x = work.popleft()
        if kind == 'A':
            if x in NA:
                continue
            NA.add(x)
            for holder, right in by_target[x]:
                if right in USER_TAKEOVER + ('AddKeyCredentialLink', 'WriteDacl', 'Owns', 'WriteOwner'):
                    need_effective(holder)
            for host in session_hosts[x]:
                work.append(('H', host))
            if types.get(x) == 'Computer':
                work.append(('H', x))          # HOST_IDENTITY
        elif kind == 'G':
            if x in NG:
                continue
            NG.add(x)
            for holder, right in by_target[x]:
                if right in GROUP_WRITE + ('AddSelf', 'WriteDacl', 'Owns', 'WriteOwner'):
                    need_effective(holder)
        else:
            if x in NH:
                continue
            NH.add(x)
            for holder in admins_of[x]:
                need_effective(holder)
            if facts.haslaps.get(x):
                for holder, right in by_target[x]:
                    if right in LAPS_READ + ('WriteDacl', 'Owns', 'WriteOwner'):
                        need_effective(holder)
    return frozenset(NA), frozenset(NG), frozenset(NH)


class V3Base:
    """AD-state semantics of v3 (the counterpart of AttackPathEnv for grounded_transition_v2)."""
    goal_mode = GOAL_MODE

    def __init__(self, facts, entry, target, max_steps, removed=frozenset(), sliced=True):
        problem = target_problem(facts, target)
        if problem:
            raise ValueError(f'{GOAL_MODE} unsupported target: {problem}')
        problem = entry_problem(facts, entry)
        if problem:
            raise ValueError(f'{GOAL_MODE} unsupported entry: {problem}')
        self.facts, self.entry_node, self.target_node, self.max_steps = facts, entry, target, int(max_steps)
        self.removed = frozenset(removed)
        self.sliced = sliced
        if sliced:
            NA, NG, NH = relevance(facts, target)
            effect_ok = lambda right, obj: (obj in NG if facts.types.get(obj) == 'Group' else  # noqa: E731
                                            obj in NA or obj in NH)
        else:
            NA = NG = NH = None
            effect_ok = lambda right, obj: True  # noqa: E731
        self.needed = (NA, NG, NH)
        self.rights_by_holder = defaultdict(list)
        for holder, right, obj in facts.rights:
            if effect_ok(right, obj):
                self.rights_by_holder[holder].append((right, obj))
        self.admin_by_holder = defaultdict(list)
        for holder, computer in facts.admin_to:
            if not sliced or computer in NH:
                self.admin_by_holder[holder].append(computer)
        self.sessions_by_host = defaultdict(list)
        for computer, user in facts.sessions:
            if not sliced or user in NA:
                self.sessions_by_host[computer].append(user)
        self.static_direct = {(m, g) for m, gs in facts.member_of.items() for g in gs}
        self.actions_dict = {}          # every action generated so far: id -> fields (identity registry)
        self._avail = {}
        self._closure = {}

    # ---- membership and goal
    def closure(self, principal, members_added):
        key = (principal, members_added)
        hit = self._closure.get(key)
        if hit is not None:
            return hit
        added = defaultdict(list)
        for m, g in members_added:
            added[m].append(g)
        seen, queue = {principal}, deque([principal])
        while queue:
            p = queue.popleft()
            for g in (*self.facts.member_of.get(p, ()), *added.get(p, ())):
                if g not in seen:
                    seen.add(g)
                    queue.append(g)
        out = frozenset(seen)
        if len(self._closure) < 500_000:
            self._closure[key] = out
        return out

    def effective(self, s):
        out = set()
        for a in s.accounts:
            out |= self.closure(a, s.members_added)
        return out

    def goal_accounts(self, s):
        f = self.facts
        domain = self.target_node.rsplit('-', 1)[0]

        def in_domain(principal):
            return (isinstance(principal, str) and ACCOUNT_SID.fullmatch(principal)
                    and principal.rsplit('-', 1)[0] == domain)

        def target_reachable(account):
            seen, queue = {account}, deque([account])
            added = defaultdict(list)
            for member, group in s.members_added:
                added[member].append(group)
            while queue:
                principal = queue.popleft()
                for group in (*f.member_of.get(principal, ()), *added.get(principal, ())):
                    if f.types.get(group) != 'Group' or not in_domain(group):
                        continue
                    if group == self.target_node:
                        return True
                    if group not in seen:
                        seen.add(group)
                        queue.append(group)
            return False

        return sorted(a for a in s.accounts if f.types.get(a) == 'User' and f.enabled.get(a) is True
                      and in_domain(a) and target_reachable(a))

    def is_goal(self, s):
        return bool(self.goal_accounts(s))

    def initial_state(self):
        return V3State(accounts=frozenset({self.entry_node}), remaining_steps=self.max_steps)

    # ---- actions
    def _register(self, aid, fields):
        prev = self.actions_dict.get(aid)
        if prev is None:
            self.actions_dict[aid] = fields
        elif prev != fields:
            raise AssertionError(f'one id, two actions: {aid}')
        return aid

    def _act(self, source, target, kind, capability, extra=None, **more):
        aid = get_stable_action_id(source, target, kind, capability, extra=extra)
        return self._register(aid, {'id': aid, 'type': kind, 'source': source, 'target': target, 'capability': capability, **more})

    def _add_member(self, member, group, capability, holder):
        types = self.facts.types
        if capability == 'AddMember' and types.get(holder) == 'Group':          # v2 identity (scaled_catalog._reachable_add_member)
            return self._act(member, group, 'ADD_MEMBER', 'AddMember', extra=f'via:{holder}', actor=member, member=member, permission_holder=holder,
                             permission_mode='via_group_membership')
        if capability == 'AddMember' and holder == member:                      # v2 identity (action_model direct self-add)
            return self._act(member, group, 'ADD_MEMBER', 'AddMember', actor=member, member=member, permission_holder=member, permission_mode='direct')
        mode = 'via_group_membership' if types.get(holder) == 'Group' else ('attacker_grant' if holder == GRANT_HOLDER else 'direct')
        return self._act(member, group, 'ADD_MEMBER', capability, extra=f'via:{holder}', actor=member, member=member, permission_holder=holder, permission_mode=mode)

    def _generate(self, s):
        f = self.facts
        out = []
        accounts = s.accounts
        usable_members = sorted(a for a in accounts if f.enabled.get(a) is True and f.types.get(a) in ('User', 'Computer'))

        def use(holder, right, obj):
            kind = f.types.get(obj)
            if kind == 'Group' and right in GROUP_WRITE + ('AddSelf',):
                for m in usable_members:
                    if (m, obj) in self.static_direct or (m, obj) in s.members_added:
                        continue
                    if right == 'AddSelf' and holder != m and holder not in self.closure(m, s.members_added):
                        continue
                    out.append(self._add_member(m, obj, right, holder))
            elif kind == 'User' and right in USER_TAKEOVER:
                if f.enabled.get(obj) is True and obj not in accounts:
                    out.append(self._act(holder, obj, 'CONTROL_OBJECT', right))
            elif kind == 'Computer' and right in LAPS_READ:
                if f.haslaps.get(obj) and obj not in s.admin_hosts:
                    out.append(self._act(holder, obj, 'CONTROL_OBJECT', right))
            if right == 'AddKeyCredentialLink' and kind in ('User', 'Computer') and f.enabled.get(obj) is True and obj not in accounts:
                out.append(self._act(holder, obj, 'KEY_CREDENTIAL_ACCESS', right))
            if right in ('WriteDacl', 'Owns') and kind in OBJECT_TYPES and obj not in s.granted:
                out.append(self._act(holder, obj, 'GRANT_RIGHT', right))
            if right == 'WriteOwner' and kind in OBJECT_TYPES and obj not in s.owned and obj not in s.granted:
                out.append(self._act(holder, obj, 'TAKE_OWNERSHIP', right))

        for holder in sorted(self.effective(s)):
            for right, obj in self.rights_by_holder.get(holder, ()):
                use(holder, right, obj)
            for computer in self.admin_by_holder.get(holder, ()):
                if computer not in s.admin_hosts:
                    out.append(self._act(holder, computer, 'ADMIN_ACCESS', 'AdminTo'))
        for obj in sorted(s.granted):
            use(GRANT_HOLDER, 'GenericAll', obj)
        for obj in sorted(s.owned - s.granted):
            out.append(self._act(OWNER_HOLDER, obj, 'GRANT_RIGHT', 'OwnerRights'))
        for host in sorted(s.admin_hosts):
            if f.enabled.get(host) is True and host not in accounts and (not self.sliced or host in self.needed[0]):
                out.append(self._act(host, host, 'HOST_IDENTITY', 'LocalSystem'))
            for user in self.sessions_by_host.get(host, ()):
                if f.types.get(user) == 'User' and f.enabled.get(user) is True and user not in accounts:
                    out.append(self._act(host, user, 'SESSION_CREDENTIAL_ACCESS', 'HasSession'))
        return sorted(set(out) - self.removed)

    def get_available_actions(self, s):
        k = s.key()
        hit = self._avail.get(k)
        if hit is None:
            hit = tuple(self._generate(s))
            if len(self._avail) < 400_000:
                self._avail[k] = hit
        return list(hit)

    def successor(self, s, aid):
        a = self.actions_dict[aid]
        kind, obj = a['type'], a['target']
        rem = max(0, s.remaining_steps - 1)
        if kind == 'ADD_MEMBER':
            return replace(s, members_added=s.members_added | {(a['member'], obj)}, remaining_steps=rem)
        if kind in ('ADMIN_ACCESS',) or (kind == 'CONTROL_OBJECT' and self.facts.types.get(obj) == 'Computer'):
            return replace(s, admin_hosts=s.admin_hosts | {obj}, remaining_steps=rem)
        if kind in ('CONTROL_OBJECT', 'KEY_CREDENTIAL_ACCESS', 'SESSION_CREDENTIAL_ACCESS', 'HOST_IDENTITY'):
            return replace(s, accounts=s.accounts | {obj}, remaining_steps=rem)
        if kind == 'GRANT_RIGHT':
            return replace(s, granted=s.granted | {obj}, remaining_steps=rem)
        if kind == 'TAKE_OWNERSHIP':
            return replace(s, owned=s.owned | {obj}, remaining_steps=rem)
        raise ValueError(f'unknown action type {kind}')

    def transition(self, s, aid, elapsed=None):
        """Success successor, in the tuple shape of AttackPathEnv.transition (used by goal_filter): (next_state, ...)."""
        nxt = self.successor(s, aid)
        return nxt, None, self.is_goal(nxt), nxt.remaining_steps <= 0, {}


class SpaceExplosion(RuntimeError):
    """ACTION_MODEL_V3_SPACE_EXPLOSION: a locked state / action limit was exceeded (ACTION_MODEL_V3_SPEC.md section 7)."""


MAX_UNIVERSE_STATES = 2_000_000
MAX_UNIVERSE_ACTIONS = 200_000


def universe(base, horizon, max_states=MAX_UNIVERSE_STATES, max_actions=MAX_UNIVERSE_ACTIONS):
    """All actions legal in some non-terminal AD state reachable in fewer than `horizon` successful steps, and the number of AD states.
    Raises SpaceExplosion past the locked limits. No probability is read."""
    start = base.initial_state()
    seen, frontier, acts = {start.key()}, [start], set()
    for depth in range(horizon):
        nxt = []
        for s in frontier:
            if base.is_goal(s):
                continue
            for aid in base.get_available_actions(s):
                acts.add(aid)
                if depth == horizon - 1:
                    continue                      # last step: its successor is terminal (horizon), no action is taken there
                t = base.successor(s, aid)
                if t.key() not in seen:
                    seen.add(t.key())
                    nxt.append(t)
            if len(seen) > max_states or len(acts) > max_actions:
                raise SpaceExplosion(f'universe over the limit: {len(seen)} states, {len(acts)} actions')
        frontier = nxt
    return {a: base.actions_dict[a] for a in sorted(acts)}, len(seen)


def d_star(base, cap, max_states=MAX_UNIVERSE_STATES):
    """Fewest successful steps to goal A (BFS over AD states, legal actions only), or None within `cap`. Returns (d, states).
    Raises SpaceExplosion past `max_states` (the search is then inconclusive, never read as 'no path')."""
    start = base.initial_state()
    if base.is_goal(start):
        return 0, 1
    seen, frontier = {start.key()}, [start]
    for d in range(1, cap + 1):
        nxt = []
        for s in frontier:
            for aid in base.get_available_actions(s):
                t = base.successor(s, aid)
                if base.is_goal(t):
                    return d, len(seen)
                if d < cap and t.key() not in seen:
                    seen.add(t.key())
                    nxt.append(t)
            if len(seen) > max_states:
                raise SpaceExplosion(f'd* search over the limit at depth {d}: {len(seen)} states')
        frontier = nxt
    return None, len(seen)


class V3GroundedEnv(GroundedEnv):
    """grounded_transition_v2's MDP with the v3 AD state. Outcomes, rewards, masking and probabilities are GroundedEnv's own."""

    def __init__(self, facts, entry, target, horizon, manifest, actions, removed=frozenset(), sliced=True):
        validate_no_stop(actions)
        validate_no_stop(manifest['manifest']['edges'])
        for action_id in removed:
            from .adapter import require_real_action_id
            require_real_action_id(action_id)
        self.base_env = V3Base(facts, entry, target, horizon, removed=removed, sliced=sliced)
        self.base_env.actions_dict.update(actions)
        self.actions_dict = {a: v for a, v in actions.items() if a not in self.base_env.removed}
        self.max_steps = int(horizon)
        self.entry_node, self.target_node, self.goal_mode = entry, target, GOAL_MODE
        self.facts, self.manifest = facts, manifest
        self.manifest_sha256 = manifest['sha256']
        edges = manifest['manifest']['edges']
        self._params = {}
        for aid, action in self.actions_dict.items():
            e = edges.get(aid)
            if e is None:
                raise ValueError(f'action {aid} has no manifest entry')
            if e['edge_key'] != v3_edge_key(aid, action):
                raise ValueError(f'manifest edge identity mismatch for {aid}')
            check_edge(e['pf'], e['pd'], e['ps'])
            self._params[aid] = EdgeProbabilities(e['ps'], e['pf'], e['pd'], e['edge_key'])
        self._available = {}

    def initial_state(self):
        return GroundedState(ad_state=self.base_env.initial_state())

    def available(self, ad):
        k = ad.key()
        hit = self._available.get(k)
        if hit is None:
            hit = tuple(sorted(self.base_env.get_available_actions(ad)))
            missing = [a for a in hit if a not in self._params]
            if missing:
                raise AssertionError(f'{len(missing)} legal actions are outside the task universe')
            if len(self._available) < 400_000:
                self._available[k] = hit
        return hit

    @staticmethod
    def is_stop_action(action_id):
        return action_id == STOP_ACTION_ID

    def can_stop(self, state):
        return not state.detected and state.ad_state.remaining_steps > 0 and not self.is_goal(state)

    def real_legal_actions(self, state):
        if state.detected or state.ad_state.remaining_steps <= 0 or self.is_goal(state):
            return []
        return [a for a in self.available(state.ad_state) if a not in state.failed_actions]

    def legal_actions(self, state):
        actions = self.real_legal_actions(state)
        if self.can_stop(state):
            actions.append(STOP_ACTION_ID)
        return actions

    def get_action_params(self, action_id):
        if self.is_stop_action(action_id):
            raise ValueError('STOP is not an edge and has no probabilities')
        return super().get_action_params(action_id)

    def outcome_distribution(self, state, action_id):
        if self.is_stop_action(action_id):
            raise ValueError('STOP has no probability distribution')
        return super().outcome_distribution(state, action_id)

    def sampled_transition(self, state, action_id, rng):
        if self.is_stop_action(action_id):
            if not self.can_stop(state):
                raise ValueError('STOP is not available in this state')
            return state, 0.0, True, {'outcome': 'voluntary_stop', 'is_goal': False, 'success': False,
                                      'detected': False, 'terminal_reason': 'voluntary_stop'}
        return super().sampled_transition(state, action_id, rng)

    def next_state(self, state, action_id, kind):
        ad = state.ad_state
        if kind == 'success':
            return GroundedState(self.base_env.successor(ad, action_id), state.failed_actions)
        moved = replace(ad, remaining_steps=max(0, ad.remaining_steps - 1))
        if kind == 'failure':
            return GroundedState(moved, state.failed_actions | {action_id})
        if kind == 'detected':
            return GroundedState(moved, state.failed_actions, detected=True)
        raise ValueError(kind)


def build_task(facts, entry, target, manifest_seed, cap=8, scope=None):
    """d*, H = d* + 1, the task universe and its manifest. Returns a dict; no probability is read before the manifest is built."""
    probe = V3Base(facts, entry, target, cap)
    if probe.is_goal(probe.initial_state()):
        return {'status': 'goal_at_start', 'd_star': 0}
    try:
        d, searched = d_star(probe, cap)
    except SpaceExplosion as error:
        return {'status': 'space_explosion_d_star', 'd_star': None, 'reason': str(error)}
    if d is None:
        return {'status': f'no_path_within_{cap}', 'd_star': None, 'searched_states': searched}
    horizon = d + 1
    base = V3Base(facts, entry, target, horizon)
    try:
        acts, states = universe(base, horizon)
    except SpaceExplosion as error:
        return {'status': 'space_explosion_universe', 'd_star': d, 'horizon': horizon, 'reason': str(error)}
    manifest = build_v3_manifest(acts, manifest_seed, scope={'model': MODEL_VERSION, **(scope or {})})
    return {'status': 'valid', 'd_star': d, 'horizon': horizon, 'actions': acts, 'universe_states': states, 'manifest': manifest}


def make_env(facts, entry, target, task, removed=frozenset()):
    return V3GroundedEnv(facts, entry, target, task['horizon'], task['manifest'], task['actions'], removed=removed)


def remove_edges(env, removed):
    """Counterfactual copy: same facts, manifest, endpoints, horizon and goal; the removed actions are never legal."""
    if STOP_ACTION_ID in removed:
        raise ValueError('STOP is not a remediation edge')
    return V3GroundedEnv(env.facts, env.entry_node, env.target_node, env.max_steps, env.manifest, env.actions_dict,
                         removed=frozenset(removed) | env.base_env.removed, sliced=env.base_env.sliced)

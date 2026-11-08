"""GPO capability transitions composed with the existing v3 AD state model.

This model is simulation-only and is not yet integrated with upload or training.
"""
from collections import defaultdict, deque
from dataclasses import dataclass, field, replace

from rladpath.env.goal_a_v3.model import V3Base, V3State, GRANT_HOLDER, OWNER_HOLDER

MODEL_VERSION = 'a3-capabilities-v4-goal-a-gpo'


@dataclass(frozen=True)
class GpoFacts:
    base: object
    contains: tuple
    # Each link is (GPO, container, explicitly_enforced[, link_enabled]).
    # Missing enforcement information is None, never inferred as True.
    links: tuple
    blocked_ous: frozenset = frozenset()
    # Populated only from verified nonempty SPN properties by a facts adapter.
    kerberoastable: tuple = ()


@dataclass(frozen=True)
class V4State(V3State):
    controlled_gpos: frozenset = field(default_factory=frozenset)
    modified_gpos: frozenset = field(default_factory=frozenset)

    @property
    def controlled_principals(self):
        # Legacy topology consumers key on this compatibility projection.
        # GPO capabilities must distinguish states without changing effective
        # AD principals, which continue to come only from `accounts`.
        return (super().controlled_principals
                | {f'v4:gpo_control:{g}' for g in self.controlled_gpos}
                | {f'v4:gpo_modify:{g}' for g in self.modified_gpos})

    def key(self):
        return super().key() + (self.controlled_gpos, self.modified_gpos)

    def canonical_sort_key(self):
        return super().canonical_sort_key() + (tuple(sorted(self.controlled_gpos)), tuple(sorted(self.modified_gpos)))


class V4Base(V3Base):
    """Full v4 AD graph; it has no certified relevance slice yet."""

    def __init__(self, gpo_facts, entry, target, max_steps, removed=frozenset()):
        super().__init__(gpo_facts.base, entry, target, max_steps, removed=removed, sliced=False)
        self.gpo_facts = gpo_facts
        self._children = defaultdict(list)
        for parent, child in gpo_facts.contains:
            self._children[parent].append(child)

    def initial_state(self):
        return V4State(accounts=frozenset({self.entry_node}), remaining_steps=self.max_steps)

    def scoped_hosts(self, gpo):
        return frozenset(self.scoped_paths(gpo))

    def scoped_paths(self, gpo):
        types = self.facts.types
        result = {}
        for link in self.gpo_facts.links:
            if len(link) not in (3, 4):
                raise ValueError('GPO links require three or four fields')
            linked_gpo, container, enforced = link[:3]
            if len(link) == 4 and link[3] is not True:
                continue
            if linked_gpo != gpo:
                continue
            seen, queue = {container}, deque([(container,(container,))])
            while queue:
                parent,path = queue.popleft()
                for child in sorted(self._children.get(parent, ())):
                    if child in seen:
                        continue
                    seen.add(child)
                    if types.get(child) == 'Computer':
                        if self.facts.enabled.get(child) is True:
                            candidate=path+(child,)
                            if child not in result or candidate<result[child]:result[child]=candidate
                    elif types.get(child) in ('OU', 'Domain'):
                        if child not in self.gpo_facts.blocked_ous or enforced is True:
                            queue.append((child,path+(child,)))
        return result

    def _generate(self, state):
        actions = set(super()._generate(state))
        facts = self.facts
        for user in sorted(self.gpo_facts.kerberoastable):
            if facts.types.get(user) == 'User' and facts.enabled.get(user) is True and user not in state.accounts:
                actions.add(self._act(self.entry_node,user,'KERBEROAST','hasspn'))
        for holder in sorted(self.effective(state)):
            for right, obj in self.rights_by_holder.get(holder, ()):
                if facts.types.get(obj) != 'GPO':
                    continue
                if right in ('GenericAll', 'GenericWrite') and obj not in state.controlled_gpos:
                    actions.add(self._act(holder,obj,'CONTROL_GPO',right))
                if right in ('WriteDacl','Owns') and obj not in state.granted:
                    actions.add(self._act(holder,obj,'GRANT_RIGHT',right))
                if right == 'WriteOwner' and obj not in state.owned and obj not in state.granted:
                    actions.add(self._act(holder,obj,'TAKE_OWNERSHIP',right))
        for obj in sorted(state.owned - state.granted):
            if facts.types.get(obj) == 'GPO':
                actions.add(self._act(OWNER_HOLDER,obj,'GRANT_RIGHT','OwnerRights'))
        for obj in sorted(state.granted):
            if facts.types.get(obj) == 'GPO' and obj not in state.controlled_gpos:
                actions.add(self._act(GRANT_HOLDER,obj,'CONTROL_GPO','GenericAll'))
        for gpo in sorted(state.controlled_gpos - state.modified_gpos):
            actions.add(self._act(gpo,gpo,'MODIFY_GPO','RestrictedGroups'))
        for gpo in sorted(state.modified_gpos):
            paths=self.scoped_paths(gpo)
            for host in sorted(set(paths) - state.admin_hosts):
                actions.add(self._act(gpo,host,'GPO_APPLY_HOST','RestrictedGroups',scope_path=list(paths[host])))
        return sorted(actions - self.removed)

    def successor(self, state, aid):
        action = self.actions_dict[aid]
        kind, obj = action['type'], action['target']
        remaining = max(0, state.remaining_steps - 1)
        if kind == 'CONTROL_GPO':
            return replace(state, controlled_gpos=state.controlled_gpos | {obj}, remaining_steps=remaining)
        if kind == 'MODIFY_GPO':
            return replace(state, modified_gpos=state.modified_gpos | {obj}, remaining_steps=remaining)
        if kind == 'GPO_APPLY_HOST':
            return replace(state, admin_hosts=state.admin_hosts | {obj}, remaining_steps=remaining)
        if kind == 'KERBEROAST':
            return replace(state, accounts=state.accounts | {obj}, remaining_steps=remaining)
        return super().successor(state, aid)

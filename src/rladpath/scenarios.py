"""Strict scenario identity and node resolution."""
ALLOWED_STATUSES = {'functional_test_only', 'biased_collection', 'negative_test', 'toy_fixture', 'experimental'}
GOAL_MODES = {'OBJECT_CONTROL', 'PRIVILEGE_REACHED', 'REPLICATION_REACHED',
              'TGS_ACQUIRED', 'TICKET_OBTAINED', 'MEMBERSHIP_REACHED'}
_UNRESOLVED = object()


def expected_actions(scenario, graph):
    """Resolve exact action specifications; retain explicitly deprecated type-only input."""
    if 'expected_actions' not in scenario:
        return [{'type': scenario['expected_action']}] if scenario.get('expected_action') else []
    specs = scenario['expected_actions']
    if not isinstance(specs, list):
        raise ValueError('expected_actions must be a list')
    result = []
    for spec in specs:
        if not isinstance(spec, dict) or any(not isinstance(spec.get(k), str) or not spec[k]
                                             for k in ('type', 'source', 'target')):
            raise ValueError('Each expected action requires type, source and target')
        if 'capability' in spec and (not isinstance(spec['capability'], str) or not spec['capability']):
            raise ValueError('Expected capability must be a nonempty string')
        result.append({**spec, 'source': resolve_node(graph, spec['source']),
                       'target': resolve_node(graph, spec['target'])})
    return result


def action_matches(action, spec):
    return all(action.get(key) == value for key, value in spec.items()
               if key in ('type', 'source', 'target', 'capability'))


def validate_returned_path(scenario, env, path):
    """Replay on the same pure transition/goal rules used by the planners and RL."""
    if env.goal_mode != scenario.get('goal_mode', 'OBJECT_CONTROL'):
        raise ValueError('Returned path goal mode differs from scenario')
    if env.target_node != resolve_node(env.G, scenario['target_node']):
        raise ValueError('Returned path target differs from scenario')
    state = env.initial_state() if hasattr(env, 'initial_state') else frozenset({env.entry_node})
    returned = []
    for depth, action_id in enumerate(path):
        state, _, terminated, truncated, info = env.transition(state, action_id, depth)
        if not info['valid_action']:
            raise ValueError('Returned path contains an unavailable action')
        if (terminated or truncated) and depth != len(path) - 1:
            raise ValueError('Returned path continues after termination')
        returned.append(env.actions_dict[action_id])
    reached = env.is_goal(state)
    if reached != scenario['expected_reachable']:
        raise ValueError('Returned path does not satisfy scenario target/goal mode')
    specs = expected_actions(scenario, env.G)
    seen = all(any(action_matches(action, spec) for action in returned) for spec in specs)
    if reached and scenario.get('require_expected_actions_on_path', True) and not seen:
        raise ValueError('Returned path is missing an exact expected action instance')
    return seen


def resolve_node(graph, value):
    if not isinstance(value, str) or not value:
        raise ValueError('Node identifier must be a nonempty string')
    if value in graph:
        return value
    matches = [node for node, data in graph.nodes(data=True) if data.get('name') == value]
    if len(matches) > 1:
        raise ValueError(f'Ambiguous node name {value}; use SID/ObjectIdentifier')
    if not matches:
        raise ValueError(f'Node not found: {value}')
    return matches[0]


def resolve_and_validate_goal_spec(scenario, graph, entry=_UNRESOLVED, target=_UNRESOLVED):
    """Resolve and validate goal specification for scenario and environment."""
    entry = resolve_node(graph, scenario['entry_node']) if entry is _UNRESOLVED else entry
    target = resolve_node(graph, scenario['target_node']) if target is _UNRESOLVED else target
    goal_mode = scenario.get('goal_mode', 'OBJECT_CONTROL')
    if not isinstance(goal_mode, str) or goal_mode not in GOAL_MODES:
        raise ValueError(f"Unsupported scenario goal_mode: {goal_mode}")

    raw_spec = scenario.get('goal_spec', {})
    if not isinstance(raw_spec, dict):
        raise ValueError('goal_spec must be an object')
    allowed = {'goal_mode', 'target'}
    if goal_mode == 'MEMBERSHIP_REACHED':
        allowed |= {'member_sid', 'group_sid', 'membership_mode'}
    elif goal_mode in ('TGS_ACQUIRED', 'TICKET_OBTAINED'):
        allowed.add('target_sid')
    if set(raw_spec) - allowed:
        raise ValueError(f'Unsupported goal_spec fields: {sorted(set(raw_spec) - allowed)}')
    if 'goal_mode' in raw_spec and raw_spec['goal_mode'] != goal_mode:
        raise ValueError('goal_spec goal_mode conflicts with scenario goal_mode')
    if 'target' in raw_spec and raw_spec['target'] != target:
        raise ValueError('goal_spec target conflicts with target_node')
    result = dict(raw_spec)
    result['goal_mode'] = goal_mode
    result['target'] = target

    if goal_mode == 'MEMBERSHIP_REACHED':
        member_sid = resolve_node(graph, raw_spec['member_sid']) if 'member_sid' in raw_spec else entry

        if 'group_sid' in raw_spec:
            group_sid = resolve_node(graph, raw_spec['group_sid'])
            if group_sid != target:
                raise ValueError(f"Scenario target_node '{target}' conflicts with goal_spec group_sid '{group_sid}'")
        else:
            group_sid = target

        if graph.nodes.get(group_sid, {}).get('type') != 'Group':
            raise ValueError(f"MEMBERSHIP_REACHED goal requires a Group target node, got {graph.nodes.get(group_sid, {}).get('type')}")

        membership_mode = raw_spec.get('membership_mode', 'direct')
        if membership_mode not in ('direct', 'effective'):
            raise ValueError(f"Unsupported membership_mode: '{membership_mode}'; expected 'direct' or 'effective'")

        result['member_sid'] = member_sid
        result['group_sid'] = group_sid
        result['membership_mode'] = membership_mode
    elif goal_mode in ('TGS_ACQUIRED', 'TICKET_OBTAINED'):
        target_sid = resolve_node(graph, raw_spec['target_sid']) if 'target_sid' in raw_spec else target
        if target_sid != target:
            raise ValueError('goal_spec target_sid conflicts with target_node')
        result['target_sid'] = target_sid
    elif goal_mode == 'REPLICATION_REACHED':
        if graph.nodes.get(target, {}).get('type') != 'Domain':
            raise ValueError('REPLICATION_REACHED scenario requires a Domain target')

    return result


def validate_scenario(scenario, dataset_id, graph, actions):
    if scenario.get('kind') == 'analysis_task':
        return validate_analysis_task(scenario, dataset_id, graph, actions)
    required = ['name', 'dataset_id', 'entry_node', 'target_node',
                'status', 'expected_reachable']
    for field in required:
        if field not in scenario:
            raise ValueError(f'Scenario missing {field}')
    if scenario['dataset_id'] != dataset_id:
        raise ValueError(f'Dataset/scenario mismatch: {dataset_id} != {scenario["dataset_id"]}')
    if scenario['status'] not in ALLOWED_STATUSES:
        raise ValueError(f'Unsupported scenario status: {scenario["status"]}')
    if type(scenario['expected_reachable']) is not bool:
        raise ValueError('expected_reachable must be a boolean')
    if not isinstance(scenario['name'], str) or not scenario['name']:
        raise ValueError('Scenario name must be a nonempty string')
    if scenario.get('goal_mode', 'OBJECT_CONTROL') not in GOAL_MODES:
        raise ValueError('Unsupported scenario goal_mode')
    if type(scenario.get('require_expected_actions_on_path', True)) is not bool:
        raise ValueError('require_expected_actions_on_path must be a boolean')
    if 'expected_actions' not in scenario:
        print('WARNING: DEPRECATED scenario expected_action is type-only; declare expected_actions and goal_mode')
    specs = expected_actions(scenario, graph)
    for spec in specs:
        if not any(action_matches(action, spec) for action in actions.values()):
            raise ValueError(f'Expected action missing from catalog: {spec}')
    if scenario['expected_reachable'] and not specs and scenario.get('require_expected_actions_on_path', True):
        raise ValueError('Positive scenario must declare expected_actions')
    entry, target = resolve_node(graph, scenario['entry_node']), resolve_node(graph, scenario['target_node'])
    resolve_and_validate_goal_spec(scenario, graph, entry, target)
    return entry, target


def validate_analysis_task(task, dataset_id, graph, actions):
    """Analysis intent has no oracle. It cannot certify a test scenario."""
    if task.get('dataset_id') != dataset_id or task.get('status') != 'analysis_unreviewed':
        raise ValueError('Invalid analysis task identity/status')
    if not isinstance(task.get('name'), str) or not task['name']:
        raise ValueError('Analysis task requires a name')
    if any(key in task for key in ('expected_reachable', 'expected_actions', 'expected_action')):
        raise ValueError('Analysis task must not declare ground truth')
    entry, target = task.get('entry_node'), task.get('target_node')
    if entry not in graph or target not in graph:
        raise ValueError('Task endpoints must be existing stable object IDs')
    if entry == target:
        raise ValueError('Analysis task entry and target must be different objects')
    if graph.nodes[entry].get('type') not in ('User', 'Computer', 'Group', 'Virtual'):
        raise ValueError('Entry must be a modeled principal')
    mode = task.get('goal_mode', 'OBJECT_CONTROL')
    spec = resolve_and_validate_goal_spec(task, graph, entry, target)
    if mode in ('OBJECT_CONTROL', 'PRIVILEGE_REACHED') and graph.nodes[target].get('type') not in ('User','Computer','Group','Domain'):
        raise ValueError('Control/privilege target must be a modeled principal')
    if mode == 'MEMBERSHIP_REACHED':
        if graph.nodes[spec['member_sid']].get('type') not in ('User','Computer','Group'):
            raise ValueError('Membership member must be a principal')
    if mode in ('TGS_ACQUIRED','TICKET_OBTAINED'):
        from rladpath.domain.capabilities import ticket_target
        if not ticket_target(graph,target):raise ValueError('Ticket goal requires an enabled domain User with SPN')
    return entry, target

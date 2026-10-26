"""A3 checkpoint compatibility contract; training provenance is deliberately separate.

NOTE: Checkpoints serialize the learned policy (Q-table) and model context strictly
for inference and evaluation (save -> load -> greedy rollout). Exact training resumption
is deliberately not supported at this stage because it would require persisting full RNG
state, visit count matrices N(s, a), current epsilon, and dynamic schedule state.
"""
import math

A3_CONTEXT_FIELDS = (
    'model_context_version', 'dataset_id', 'scenario_id', 'dataset_checksums',
    'action_catalog_version', 'state_schema_version', 'entry_node', 'target_node',
    'goal_mode', 'goal_spec', 'max_steps', 'reward_profile',
    'reward_configuration_version', 'rewards', 'gamma',
)


def environment_context(env):
    return dict(model_context_version=1, action_catalog_version=env.action_model_version,
                state_schema_version=1, entry_node=env.entry_node, target_node=env.target_node,
                goal_mode=env.goal_mode, goal_spec=env.goal_spec, max_steps=env.max_steps,
                rewards={'goal': env.GOAL_REWARD, 'step': env.STEP_PENALTY,
                         'dead_end': env.DEAD_END_PENALTY, 'invalid_action': env.INVALID_ACTION_PENALTY})


def validate_context(context):
    for field in A3_CONTEXT_FIELDS:
        if field not in context:
            raise ValueError(f'A3 model missing {field}; retrain with the current model contract')
    for field in ('model_context_version', 'state_schema_version', 'max_steps'):
        if type(context[field]) is not int or context[field] < 1:
            raise ValueError(f'Invalid A3 {field}; retrain')
    for field in ('model_context_version', 'state_schema_version'):
        if context[field] != 1:
            raise ValueError(f'Unsupported A3 {field}; retrain')
    for field in ('dataset_id','scenario_id','action_catalog_version','entry_node','target_node',
                  'goal_mode','reward_profile','reward_configuration_version'):
        if not isinstance(context[field],str) or not context[field]:
            raise ValueError(f'Invalid A3 {field}')
    for field in ('goal_spec','dataset_checksums','rewards'):
        if not isinstance(context[field],dict):
            raise ValueError(f'Invalid A3 {field}')
    if not context['dataset_checksums']:
        raise ValueError('A3 dataset_checksums must identify the input snapshot')
    goal = context['goal_spec']
    if goal.get('goal_mode') != context['goal_mode'] or goal.get('target') != context['target_node']:
        raise ValueError('Invalid A3 goal_spec: resolved goal_mode or target_node disagrees with context')
    if context['goal_mode'] == 'MEMBERSHIP_REACHED':
        if (not isinstance(goal.get('member_sid'), str) or not goal['member_sid']
                or goal.get('group_sid') != context['target_node']
                or goal.get('membership_mode') not in ('direct', 'effective')):
            raise ValueError('Invalid A3 goal_spec: resolved membership goal is required')
    if context['goal_mode'] in ('TGS_ACQUIRED', 'TICKET_OBTAINED') and goal.get('target_sid') != context['target_node']:
        raise ValueError('Invalid A3 goal_spec: target_sid conflicts with target_node')
    for name, digest in context['dataset_checksums'].items():
        if (not isinstance(name,str) or not name or not isinstance(digest,str)
                or len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest)):
            raise ValueError('Invalid A3 dataset_checksums')
    gamma = context['gamma']
    if type(gamma) not in (int,float) or not math.isfinite(gamma) or not 0 <= gamma <= 1:
        raise ValueError('Invalid A3 gamma')
    if set(context['rewards']) != {'goal','step','dead_end','invalid_action'} or any(
            type(v) not in (int,float) or not math.isfinite(v) for v in context['rewards'].values()):
        raise ValueError('Invalid A3 rewards')


def validate_model_context(saved, env, expected):
    validate_context(saved)
    if expected is None:
        raise ValueError('A3 loading requires expected dataset_checksums and gamma context from current config')
    for field, value in environment_context(env).items():
        if field in expected and expected[field] != value:
            raise ValueError(f'Expected model context conflicts with environment for {field}')
    current = {**expected, **environment_context(env)}
    validate_context(current)
    for field in A3_CONTEXT_FIELDS:
        if saved[field] != current[field]:
            raise ValueError(f'Saved model mismatch for {field}: expected {current[field]}, got {saved[field]}; retrain')
    if 'action_model_version' in saved and saved['action_model_version'] != env.action_model_version:
        raise ValueError('Saved model mismatch for action_model_version; retrain')

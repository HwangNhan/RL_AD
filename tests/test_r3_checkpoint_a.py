import math
import random
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pytest

from rladpath.actions.action_model import build_action_candidates
from rladpath.data.dataset_config import load_dataset_config
from rladpath.data.dataset_loader import load_dataset
from rladpath.domain.security_state import SecurityAwareState
from rladpath.domain.state import ADState
from rladpath.env.security_aware_env import SecurityAwareEnv
from rladpath.graph.capability_graph import build_multigraph
from rladpath.rewards import reward_contract, validate_r3_config
from rladpath.risk_profiles import (
    ActionSecurityParameters,
    canonical_action_security_type,
    get_risk_profile,
    resolve_action_security_parameters,
)


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_ALIASES = {
    'ADD_MEMBER': 'AddMember',
    'KERBEROAST': 'Kerberoast',
    'GenericAll': 'GenericAll',
    'GenericWrite': 'GenericWrite',
    'WriteDacl': 'WriteDacl',
    'WriteOwner': 'WriteOwner',
    'Owns': 'Owns',
    'AddKeyCredentialLink': 'AddKeyCredentialLink',
    'DIRECTORY_REPLICATION_ACCESS': 'GetChangesAll',
}


def _parameter(source: str, success: float = 0.5) -> ActionSecurityParameters:
    return ActionSecurityParameters(
        success_probability=success,
        detection_probability=0.25,
        effort_cost=1.0,
        alert_increment=1,
        retryable=True,
        parameter_source=source,
        parameter_status='designed_ordinal_assumption',
        calibrated=False,
        evidence_level='model_assumption',
    )


def _one_action_env(*, seed=17, action=None, params=None, risk_profile_id='balanced'):
    graph = nx.MultiDiGraph(action_model_version='a3-capabilities-v2')
    graph.add_node('ENTRY', type='User')
    graph.add_node('TARGET', type='Group')
    action = action or {
        'id': 'A1', 'type': 'CONTROL_OBJECT', 'capability': 'GenericAll',
        'source': 'ENTRY', 'target': 'TARGET',
    }
    graph.add_edge('ENTRY', 'TARGET', key='A1', relation='GenericAll')
    return SecurityAwareEnv(
        graph, {'A1': action}, 'ENTRY', 'TARGET', max_steps=2,
        action_security_params=params, risk_profile_id=risk_profile_id,
        semantics_version='security-mdp-v3', seed=seed,
    )


@pytest.mark.parametrize(('raw', 'canonical'), REQUIRED_ALIASES.items())
def test_a3_action_alias_mapping(raw, canonical):
    assert canonical_action_security_type(raw) == canonical


def test_action_specific_parameter_precedence_and_provenance():
    exact = _parameter('exact action override', 0.2)
    by_type = _parameter('type profile', 0.7)
    action = {
        'id': 'A1', 'type': 'ADD_MEMBER', 'action_type': 'WriteDacl',
        'capability': 'GenericAll', 'source': 'U', 'target': 'G',
    }
    resolved, record = resolve_action_security_parameters(
        action, action_id='A1', action_parameters={'A1': exact, 'AddMember': by_type}
    )
    assert resolved is exact
    assert record['resolution_provenance']['resolved_by'] == 'action_id'
    assert record['action_type'] == 'ADD_MEMBER'
    assert record['capability'] == 'GenericAll'
    assert record['parameter_source'] == 'exact action override'

    resolved, record = resolve_action_security_parameters(
        action, action_id='A2', action_parameters={'AddMember': by_type}
    )
    assert resolved is by_type
    assert record['resolution_provenance']['resolved_by'] == 'type'
    assert record['resolution_provenance']['canonical_type'] == 'AddMember'


def test_unknown_action_is_visible_and_refused_without_explicit_default():
    action = {'id': 'UNKNOWN', 'type': 'CUSTOM', 'source': 'U', 'target': 'T'}
    with pytest.raises(ValueError, match='No security parameter mapping'):
        resolve_action_security_parameters(action, action_id='UNKNOWN')

    _, record = resolve_action_security_parameters(
        action, action_id='UNKNOWN', allow_default=True
    )
    assert record['resolution_provenance']['fallback_used'] is True
    assert record['resolution_provenance']['resolved_by'] == 'DEFAULT'


def test_risk_profiles_are_versioned_validated_and_uncalibrated():
    for profile_id in ('balanced', 'low_risk_preference', 'strict_risk_budget'):
        profile = get_risk_profile(profile_id)
        assert profile['version'] == 'r3-risk-profile-v1'
        assert profile['parameter_status'] == 'designed_ordinal_assumption'
        assert profile['calibrated'] is False
        assert profile['probabilities_inferred_from_events'] is False
        assert math.isfinite(profile['initial_risk_budget'])
    with pytest.raises(ValueError, match='Unknown risk profile'):
        get_risk_profile('typo-profile')


def test_single_effective_reward_configuration_and_stable_fingerprint():
    first = validate_r3_config({'profile': 'R3_SECURITY_AWARE_V1', 'goal': 100, 'step': -1})
    second = validate_r3_config({'step': -1.0, 'goal': 100.0, 'profile': 'R3_SECURITY_AWARE_V1'})
    env = _one_action_env(params={'A1': _parameter('test')})
    assert first == second == env.reward_config
    assert reward_contract(env)['version'] == 'r3-security-aware-v1'
    assert reward_contract(SimpleNamespace(reward_config=first))['fingerprint'] == (
        reward_contract(SimpleNamespace(reward_config=second))['fingerprint']
    )
    assert reward_contract(env)['parameter_status'] == 'designed_ordinal_assumption'


def test_reward_decomposition_is_complete_and_sums_to_total():
    env = _one_action_env(params={'A1': _parameter('test', success=1.0)})
    _, reward, _, info = env.sampled_transition(env.initial_state(), 'A1', random.Random(4))
    breakdown = info['reward_breakdown']
    names = {
        'goal_component', 'step_component', 'effort_component',
        'detection_component', 'failure_component', 'dead_end_component',
        'budget_component',
    }
    assert names < set(breakdown)
    assert math.fsum(breakdown[name] for name in names) == reward == breakdown['total']


def test_seeded_step_is_reproducible_without_per_step_unseeded_rng():
    params = {'A1': _parameter('test', success=0.4)}
    left = _one_action_env(seed=90210, params=params)
    right = _one_action_env(seed=90210, params=params)
    left.reset(seed=90210)
    right.reset(seed=90210)
    assert left.step('A1') == right.step('A1')


def test_security_state_contains_every_declared_future_relevant_variable():
    ad = ADState(
        controlled_principals=frozenset({'U'}),
        added_memberships=frozenset({('U', 'G')}),
        obtained_tickets=frozenset({'SVC'}),
        remaining_steps=3,
    )
    state = SecurityAwareState(
        ad_state=ad, alert_level=2, remaining_risk_budget=4.5,
        failed_actions=frozenset({'A'}), observed_outcomes=frozenset({('detected', 'A')}),
    )
    encoded = state.to_canonical()
    assert set(encoded) == {
        'security_state_schema_version', 'ad_state', 'alert_level',
        'remaining_risk_budget', 'failed_actions', 'observed_outcomes',
    }
    assert SecurityAwareState.from_canonical(encoded) == state


@pytest.mark.parametrize('dataset_name', ['A3_REAL_V2_ACL_ABUSE', 'A3_REAL_V2_KERBEROAST_ENABLED'])
def test_a3_catalog_has_no_default_security_parameters(dataset_name):
    config = load_dataset_config(
        ROOT / 'configs' / 'datasets' / f'{dataset_name}.yaml', ROOT
    )
    loaded = load_dataset(ROOT / config['dataset_dir'], ROOT / config['manifest'])
    graph = build_multigraph(loaded, action_model_version=config['action_model_version'])
    actions = build_action_candidates(graph)
    env = SecurityAwareEnv(graph, actions, max_steps=1, seed=1)
    manifest = env.action_security_manifest()
    assert len(manifest['actions']) == len(actions)
    assert manifest['default_action_count'] == 0
    assert all(not row['resolution_provenance']['fallback_used'] for row in manifest['actions'])

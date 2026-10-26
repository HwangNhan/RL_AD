"""Auditable design rationale; no empirical calibration is asserted."""
from rladpath.rewards import reward_contract


def specification(env, gamma):
    config = env.reward_config
    descriptions = [
        ('goal', 'goal', 'utility', 'goal * I(goal)', 'Normalized terminal utility, not money or measured security benefit.'),
        ('step', 'step', 'utility/attempt', 'step', 'Path length preference, not elapsed wall-clock time.'),
        ('effort', 'effort_weight', 'utility/ordinal effort', '-effort_weight * effort_cost', 'Designer-assigned effort; no measured exploitation durations.'),
        ('detection', 'detection_weight', 'utility/alert unit', '-detection_weight * alert_increment * I(detected)', 'Synthetic sampled detection, not empirical SIEM detection or event frequency.'),
        ('failure', 'failure_penalty', 'utility/failed attempt', 'failure_penalty * I(not success)', 'Additional outcome aversion beyond paid effort; potential double counting is a sensitivity question.'),
        ('dead_end', 'dead_end_penalty', 'utility/terminal failure', 'dead_end_penalty * I(horizon or base actions exhausted)', 'Historical R3 applies this on horizon too; not evidence that the graph is unreachable.'),
        ('budget_exhaustion', 'budget_exhaustion_penalty', 'utility/budget crossing', 'budget_exhaustion_penalty * I(budget crosses zero)', 'Crossing penalty in addition to effort/detection already charged. Termination depends on risk profile.'),
    ]
    components = []
    for name, key, unit, formula, rationale in descriptions:
        value = config[key]
        components.append(dict(component_id=name, meaning=rationale, unit=unit,
            sign='positive' if name == 'goal' else 'negative', formula=formula,
            value_or_estimation_method=value, source_type='model_assumption',
            source_reference='src/rladpath/rewards.py:validate_r3_config; src/rladpath/env/security_aware_env.py',
            evidence_artifact=None, applicable_scope='synthetic security-aware benchmark only',
            uncertainty='No empirical estimate or confidence interval for this design parameter',
            calibration_status='model assumption', sensitivity_range=[value*.5, value*2], rationale=rationale))
    return {'contract': reward_contract(env), 'components': components, 'gamma': gamma,
        'optimization': 'discounted training return; primary evaluation is undiscounted base return',
        'shaping': 'none', 'operational_calibration': False,
        'invalid_action': 'Masked during training/evaluation; transition guard is defensive and historically uses failure + step.',
        'early_failure_caveat': 'R3 goal=100 does not guarantee preference over early failure for arbitrary horizon/effort/detection. Inspect task-specific bounds.',
        'horizon_analysis': [dict(length=n,
             r1_discounted_goal_return=100*gamma**(n-1)-sum(gamma**i for i in range(n-1)),
             r1_early_dead_end_return=-10,
             r3_no_detection_no_failure_min_effort_return=100*gamma**(n-1)+sum(gamma**i*(config['step']-config['effort_weight']*min(env.get_action_params(a).effort_cost for a in env.actions_dict)) for i in range(n)))
             for n in sorted({1, env.max_steps, 100})],
        'metric_separation': 'Candidate quality uses independent reachability validation, never training reward or sampled coverage as global truth.'}

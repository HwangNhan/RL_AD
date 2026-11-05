"""Versioned decision keys for the current constant-parameter security MDP."""


def decision_key(state, env, representation='full-v1'):
    if representation == 'full-v1':
        return state.canonical_sort_key()
    if representation == 'decision-v1':
        from rladpath.env.security_aware_env import SecurityAwareEnv
        if type(env) is not SecurityAwareEnv:
            raise ValueError('decision-v1 is audited only for SecurityAwareEnv V2')
        return (state.ad_state.canonical_sort_key(), 0, state.remaining_risk_budget,
                tuple(sorted(a for a in state.failed_actions if not env.get_action_params(a).retryable)), ())
    if representation == 'decision-v2':
        from rladpath.env.security_aware_env import SecurityAwareEnv
        if type(env) is not SecurityAwareEnv:
            raise ValueError('decision-v2 is audited only for SecurityAwareEnv V2')
        bucketed_budget = round(float(state.remaining_risk_budget), 1)
        return (state.ad_state.canonical_sort_key(), 0, bucketed_budget,
                tuple(sorted(a for a in state.failed_actions if not env.get_action_params(a).retryable)), ())
    if representation == 'decision-v3':
        if not getattr(env, 'is_v3', False):
            raise ValueError('decision-v3 is defined only for the experiment V2 environment')
        return env.decision_key(state)
    raise ValueError(f'Unknown state representation: {representation}')


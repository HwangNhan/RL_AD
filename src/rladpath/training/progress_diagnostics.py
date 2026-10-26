"""Post-training reference-path comparison; reference actions never enter learning."""
from collections import Counter
from rladpath.planning import replay


def canonical(state):
    return state.to_canonical() if hasattr(state,'to_canonical') else sorted(state)


class TrainingTrace:
    def __init__(self, agent):
        self.agent = agent
        self.rows = []

    def __call__(self, *, episode, step, state, action, next_state, available, reward, random_choice):
        q = self.agent.q_table
        # Capture pre-update values for every legal action. This is observation only.
        self.rows.append({'episode':episode,'step':step,'state':canonical(state),
                          'next_state':canonical(next_state),'action':action,'reward':reward,
                          'random_choice':random_choice,
                          'legal_q_before':{aid:q.get((state,aid),0.) for aid in available}})


def summarize_progress(env, rows, reference_path, q_table):
    reference_replay = replay(env,reference_path)
    if not reference_replay['success']:
        raise ValueError('Diagnostic reference path must replay to the goal')
    state = env.initial_state()
    steps = []
    for depth, aid in enumerate(reference_path):
        exact = [r for r in rows if r['state']==canonical(state)]
        legal = [r for r in rows if aid in r['legal_q_before']]
        selected = [r for r in legal if r['action']==aid]
        prefix_episodes = set()
        ordered_episodes = set()
        for episode in {r['episode'] for r in rows}:
            seq = [r['action'] for r in rows if r['episode']==episode]
            if seq[:depth+1] == reference_path[:depth+1]:
                prefix_episodes.add(episode)
            matched = 0
            for selected_action in seq:
                if matched <= depth and selected_action == reference_path[matched]:
                    matched += 1
            if matched > depth:
                ordered_episodes.add(episode)
        deviations = [r for r in exact if r['action']!=aid]
        steps.append({'index':depth+1,'action_id':aid,'reference_state':canonical(state),
                      'episodes_exact_prefix':len(prefix_episodes),
                      'episodes_ordered_prefix_with_detours':len(ordered_episodes),
                      'episodes_executing_action_anywhere':len({r['episode'] for r in selected}),
                      'exact_state_visits':len(exact),'exact_state_action_trials':sum(r['action']==aid for r in exact),
                      'legal_state_visits':len(legal),'action_trials_any_state':len(selected),
                      'final_q_at_reference_state':q_table.get((state,aid),0.),
                      'legal_state_choice_counts':{
                          'reference_selected':len(selected),
                          'random_other':sum(r['action']!=aid and r['random_choice'] for r in legal),
                          'greedy_other_higher_q':sum(r['action']!=aid and not r['random_choice']
                              and r['legal_q_before'][r['action']]>r['legal_q_before'][aid] for r in legal),
                          'greedy_other_tied_q':sum(r['action']!=aid and not r['random_choice']
                              and r['legal_q_before'][r['action']]==r['legal_q_before'][aid] for r in legal)},
                      'deviations':[{'episode':r['episode'],'step':r['step'],'selected':r['action'],
                                     'random_choice':r['random_choice'],'reference_q':r['legal_q_before'][aid],
                                     'selected_q':r['legal_q_before'][r['action']],
                                     'max_legal_q':max(r['legal_q_before'].values())} for r in deviations]})
        state = env.transition(state,aid,depth)[0]
    tickets = [r for r in rows if env.actions_dict[r['action']]['type']=='KERBEROAST']
    # Compare legal sets before/after each ticket using the same production environment.
    from rladpath.domain.state import ADState
    def decode(value):
        if isinstance(value,dict):
            return ADState.from_canonical(value)
        return frozenset(value)
    ticket_effects = []
    for row in tickets:
        new = set(env.get_available_actions(decode(row['next_state'])))-set(row['legal_q_before'])
        ticket_effects.append({'episode':row['episode'],'step':row['step'],'action_id':row['action'],
                               'new_legal_actions':sorted(new),'new_reference_actions':sorted(new & set(reference_path))})
    return {'reference_use':'post-training diagnostic only; never policy/Q initialization/reward input',
            'reference_replay':reference_replay,'steps':steps,
            'action_type_counts':dict(Counter(env.actions_dict[r['action']]['type'] for r in rows)),
            'ticket_steps':len(tickets),'ticket_steps_opening_any_action':sum(bool(r['new_legal_actions']) for r in ticket_effects),
            'ticket_steps_opening_reference_action':sum(bool(r['new_reference_actions']) for r in ticket_effects),
            'ticket_effects':ticket_effects,
            'limitations':['Exact prefix counts exclude paths with detours.',
                          'New legal actions do not prove eventual utility for the goal.',
                          'Q values and observed failures do not establish impossibility or a single causal explanation.']}

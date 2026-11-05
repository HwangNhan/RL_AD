"""Episode-budget pilot (configs/episode_budget_pilot_v1.yaml): refusal guards in budget_worker, and the locked decision rule
(budget_selection / decide_budget_outcome) applied to synthetic rows, exactly as test_rr_benchmark_corpus.py does for the UCB
pilot's selection rule. Also covers the adopted budget_v1 freeze (configs/reward_reference_v1_budget_v1_freeze.yaml)."""
import json

import pytest
import yaml

import overnight_rr_benchmark as ob

PLAN = {'entries': ['1026', '1039'], 'seeds': [1, 2, 3], 'budgets': {'B1': {'episodes': 100000}, 'B2': {'episodes': 200000}},
        'budget_order': ['B1', 'B2'], 'dataset': {'sha256': 'd' * 64},
        'hyper_parameters': {'alpha': 0.5, 'alpha_schedule': 'visit', 'epsilon_decay': 0.5, 'epsilon_min': 0.4,
                            'epsilon_start': 1.0, 'exploration': 'count_based', 'gamma': 1.0,
                            'reverse_episode_replay': True, 'reverse_replay_passes': 1},
        'c5_base_episodes': 50000, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': 't' * 64},
        'decision': {'close_gap_margin': 1.0, 'partial_fraction': 0.5}}


# ---- budget_worker refusal guards (no training is run; the guard fires first) -----------------------------------------------
def test_refuses_a_report_seed(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='seed'):
        ob.budget_worker('B1', '1026', 101, tmp_path)


def test_refuses_a_seed_outside_the_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='seed'):
        ob.budget_worker('B1', '1026', 9, tmp_path)


def test_refuses_an_entry_outside_the_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='entry'):
        ob.budget_worker('B1', '9999', 1, tmp_path)


def test_refuses_an_unknown_budget(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='budget'):
        ob.budget_worker('B3', '1026', 1, tmp_path)


def test_refuses_when_the_trainer_source_does_not_match_the_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))  # locked sha is 't'*64; the real file never matches
    with pytest.raises(SystemExit, match='trainer source'):
        ob.budget_worker('B1', '1026', 1, tmp_path)


def test_refuses_when_the_dataset_does_not_match_the_lock(monkeypatch, tmp_path):
    import rladpath.training.q_trainer_counted as qc
    real_sha = ob.sha(__import__('pathlib').Path(qc.__file__).read_bytes())
    plan = {**PLAN, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': real_sha},
            'dataset': {'path': 'datasets/ad_r3.jsonl', 'sha256': 'd' * 64}}  # real file, wrong declared sha256
    monkeypatch.setattr(ob, 'budget_plan', lambda: (plan, 'p' * 64))
    with pytest.raises(SystemExit, match='dataset'):
        ob.budget_worker('B1', '1026', 1, tmp_path)


def test_refuses_when_the_live_c5_config_differs_from_the_lock(monkeypatch, tmp_path):
    import rladpath.training.q_trainer_counted as qc
    real_sha = ob.sha(__import__('pathlib').Path(qc.__file__).read_bytes())
    plan = {**PLAN, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': real_sha},
            'dataset': {'path': 'datasets/ad_r3.jsonl',
                        'sha256': 'bc93fb0573651e6b1f9aad45d98e9be7cc7ea716a65d2a361d4a1be028d14aed'},
            'hyper_parameters': {**PLAN['hyper_parameters'], 'alpha': 0.9}}  # does not match the live frozen C5 config
    monkeypatch.setattr(ob, 'budget_plan', lambda: (plan, 'p' * 64))
    with pytest.raises(SystemExit, match='live C5 config'):
        ob.budget_worker('B1', '1026', 1, tmp_path)


# ---- decide_budget_outcome / budget_selection on synthetic rows --------------------------------------------------------------
def write_rows(folder, b1, b2, c5=82.5, dijkstra=90.31, dp_full=90.31, optimal=(False,) * 6, train=60.0, invariants_ok=True):
    rows = folder / 'rows'
    rows.mkdir(parents=True, exist_ok=True)
    keys = [(e, s) for e in PLAN['entries'] for s in PLAN['seeds']]
    for i, (e, s) in enumerate(keys):
        (rows / f'c5diag_{e}_s{s}.json').write_text(json.dumps({'kind': 'c5diag', 'entry': e, 'seed': s, 'return': c5,
                                                                 'training_seconds': 50.0,
                                                                 'diagnostic': {'dp_best_trials': 1, 'bottleneck_state_trials': 5000,
                                                                               'chosen_is_optimal': False}}), encoding='utf-8')
    for e in PLAN['entries']:
        (rows / f'opp_{e}.json').write_text(json.dumps({'kind': 'opp', 'entry': e, 'dp_full': dp_full,
                                                         'static_hop': {'stop': {'return': dijkstra}}}), encoding='utf-8')
    for budget, value in (('B1', b1), ('B2', b2)):
        for i, (e, s) in enumerate(keys):
            ret = value[i] if isinstance(value, list) else value
            row = {'kind': 'budget', 'budget': budget, 'entry': e, 'seed': s, 'status': 'complete', 'return': ret,
                   'dp_full': dp_full, 'train_wall_seconds': train, 'plan_sha256': 'p' * 64, 'trainer_sha256': 't' * 64,
                   'dataset_sha256': 'd' * 64, 'diagnostic': {'dp_best_trials': 20, 'bottleneck_state_trials': 20000,
                                                              'chosen_is_optimal': optimal[i]},
                   'invariants': {'q_not_above_dp_full': True, 'identity': True} if invariants_ok else
                                 {'q_not_above_dp_full': False, 'identity': True}}
            (rows / f'budget_{budget}_{e}_s{s}.json').write_text(json.dumps(row), encoding='utf-8')


def test_closes_gap_when_b2_nearly_matches_dijkstra_and_improves_monotonically(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=85.0, b2=89.5, c5=82.5, dijkstra=90.31)  # B2 gap = 0.81 <= 1.0
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_CLOSES_GAP'


def test_partial_improvement_when_gap_shrinks_by_half_but_not_below_margin(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    # C5 gap = 90.31 - 82.5 = 7.81; B2 gap <= 3.905 and > 1.0 -> partial. Pick B2 return = 87.0 -> gap 3.31
    write_rows(tmp_path, b1=84.0, b2=87.0, c5=82.5, dijkstra=90.31)
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_PARTIAL_IMPROVEMENT'


def test_insufficient_when_gap_does_not_shrink_enough(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=82.6, b2=82.7, c5=82.5, dijkstra=90.31)  # barely moves; B2 gap 7.61, way above 3.905
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_INSUFFICIENT'


def test_insufficient_when_not_monotonic_even_if_b2_gap_is_small(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=89.0, b2=85.0, c5=82.5, dijkstra=90.31)  # B2 < B1: not non-decreasing
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_INSUFFICIENT'


def test_inconclusive_when_a_run_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=85.0, b2=89.5, c5=82.5, dijkstra=90.31)
    (tmp_path / 'rows' / 'budget_B2_1039_s3.json').unlink()  # e.g. a worker killed at its timeout
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_INCONCLUSIVE'
    assert not out['budgets']['B2']['complete_ok']


def test_inconclusive_when_an_invariant_is_violated(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=85.0, b2=89.5, c5=82.5, dijkstra=90.31, invariants_ok=False)
    out = ob.budget_selection(tmp_path)
    assert out['decision'] == 'BUDGET_INCONCLUSIVE'
    assert not out['budgets']['B1']['invariants_ok']


# ---- the adopted budget_v1 freeze (deployed after the pilot) ----------------------------------------------------------------
def test_budget_v1_hp_loads_the_adopted_configuration():
    hp, episodes = ob.budget_v1_hp()
    assert episodes == 100000  # B1, not B2 - B2 measured no further gain over B1
    c5_hp, _ = ob.c5_hp()
    assert hp == c5_hp  # identical hyperparameters to C5; only the episode count differs


def test_budget_v1_freeze_references_the_real_locked_pilot_plan():
    c = yaml.safe_load(ob.BUDGET_V1_FREEZE.read_text(encoding='utf-8'))
    assert c['status'] == 'ADOPTED'
    plan_path = ob.ROOT / c['evidence']['pilot_plan']['path']
    assert ob.sha(plan_path.read_bytes()) == c['evidence']['pilot_plan']['sha256']
    assert c['trainer']['source_sha256'] == ob.sha(ob.ROOT.joinpath(
        'src/rladpath/training/q_trainer_counted.py').read_bytes())
    assert c['scope_validated'].strip() or c['scope_not_validated']  # scope limits are stated, not silently omitted


def test_budget_v1_hp_refuses_if_the_freeze_is_not_adopted(tmp_path, monkeypatch):
    bad = tmp_path / 'not_adopted.yaml'
    bad.write_text("status: DRAFT\nhyper_parameters: {}\nepisodes: 1\n", encoding='utf-8')
    monkeypatch.setattr(ob, 'BUDGET_V1_FREEZE', bad)
    with pytest.raises(SystemExit, match='ADOPTED'):
        ob.budget_v1_hp()


def test_c5_baseline_and_per_budget_stats_are_reported(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'budget_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, b1=85.0, b2=89.5, c5=82.5, dijkstra=90.31)
    out = ob.budget_selection(tmp_path)
    assert out['c5_baseline']['mean_return'] == pytest.approx(82.5)
    assert out['c5_baseline']['mean_dijkstra_gap'] == pytest.approx(90.31 - 82.5)
    assert out['budgets']['B1']['stats']['mean_return'] == pytest.approx(85.0)
    assert out['budgets']['B2']['stats']['mean_dijkstra_gap'] == pytest.approx(90.31 - 89.5)
    assert out['budgets']['B2']['stats']['optimal_at_bottleneck'] == 0

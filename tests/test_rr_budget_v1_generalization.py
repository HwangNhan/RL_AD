"""budget_v1 generalization pilot (configs/budget_v1_generalization_pilot_v1.yaml): refusal guards in gen_worker, and the
locked decision rule (gen_selection) on synthetic rows, same style as test_rr_budget_pilot.py."""
import json

import pytest

import overnight_rr_benchmark as ob

HP = {'alpha': 0.5, 'alpha_schedule': 'visit', 'epsilon_decay': 0.5, 'epsilon_min': 0.4, 'epsilon_start': 1.0,
      'exploration': 'count_based', 'gamma': 1.0, 'reverse_episode_replay': True, 'reverse_replay_passes': 1}
ENTRIES = ['1097', '1099', '1119']  # a small 3-entry stand-in for the real 13, to keep synthetic tests fast
PLAN = {'entries': ENTRIES, 'seeds': [1, 2, 3], 'dataset': {'sha256': 'd' * 64},
        'budget_v1_freeze_sha256': 'f' * 64, 'hyper_parameters': HP, 'episodes': 100000,
        'locked_files': {'src/rladpath/training/q_trainer_counted.py': 't' * 64},
        'decision': {'tie_tolerance': 1e-6, 'min_mean_gain': 1.0, 'min_win_tie_entries': 2}}


def test_refuses_a_report_seed(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='seed'):
        ob.gen_worker('1097', 101, tmp_path)


def test_refuses_a_seed_outside_the_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='seed'):
        ob.gen_worker('1097', 9, tmp_path)


def test_refuses_an_entry_outside_the_plan(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    with pytest.raises(SystemExit, match='entry'):
        ob.gen_worker('9999', 1, tmp_path)


def test_refuses_an_entry_already_covered_by_the_episode_budget_pilot(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))  # 1026 is not in PLAN['entries'] by construction
    with pytest.raises(SystemExit, match='entry'):
        ob.gen_worker('1026', 1, tmp_path)


def test_refuses_when_the_trainer_source_does_not_match_the_lock(monkeypatch, tmp_path):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))  # locked sha is 't'*64; the real file never matches
    with pytest.raises(SystemExit, match='trainer source'):
        ob.gen_worker('1097', 1, tmp_path)


def test_refuses_when_the_dataset_does_not_match_the_lock(monkeypatch, tmp_path):
    import rladpath.training.q_trainer_counted as qc
    real_sha = ob.sha(__import__('pathlib').Path(qc.__file__).read_bytes())
    plan = {**PLAN, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': real_sha},
            'dataset': {'path': 'datasets/ad_r3.jsonl', 'sha256': 'd' * 64}}  # real file, wrong declared sha256
    monkeypatch.setattr(ob, 'gen_plan', lambda: (plan, 'p' * 64))
    with pytest.raises(SystemExit, match='dataset'):
        ob.gen_worker('1097', 1, tmp_path)


def test_refuses_when_the_budget_v1_freeze_sha_does_not_match_the_lock(monkeypatch, tmp_path):
    import rladpath.training.q_trainer_counted as qc
    real_sha = ob.sha(__import__('pathlib').Path(qc.__file__).read_bytes())
    plan = {**PLAN, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': real_sha},
            'dataset': {'path': 'datasets/ad_r3.jsonl',
                        'sha256': 'bc93fb0573651e6b1f9aad45d98e9be7cc7ea716a65d2a361d4a1be028d14aed'},
            'budget_v1_freeze_sha256': '0' * 64}  # wrong: the real adopted freeze never matches this
    monkeypatch.setattr(ob, 'gen_plan', lambda: (plan, 'p' * 64))
    with pytest.raises(SystemExit, match='adopted budget_v1'):
        ob.gen_worker('1097', 1, tmp_path)


def test_refuses_when_the_live_adopted_config_differs_from_the_lock(monkeypatch, tmp_path):
    import rladpath.training.q_trainer_counted as qc
    real_sha = ob.sha(__import__('pathlib').Path(qc.__file__).read_bytes())
    real_freeze_sha = ob.sha(ob.BUDGET_V1_FREEZE.read_bytes())
    plan = {**PLAN, 'locked_files': {'src/rladpath/training/q_trainer_counted.py': real_sha},
            'dataset': {'path': 'datasets/ad_r3.jsonl',
                        'sha256': 'bc93fb0573651e6b1f9aad45d98e9be7cc7ea716a65d2a361d4a1be028d14aed'},
            'budget_v1_freeze_sha256': real_freeze_sha, 'hyper_parameters': {**HP, 'alpha': 0.9}}  # wrong hp
    monkeypatch.setattr(ob, 'gen_plan', lambda: (plan, 'p' * 64))
    with pytest.raises(SystemExit, match='live budget_v1 config'):
        ob.gen_worker('1097', 1, tmp_path)


# ---- gen_selection decision logic on synthetic rows ---------------------------------------------------------------------------
def write_rows(folder, gen_returns, c5=82.5, dijkstra=90.0, dp_full=92.0, invariants_ok=True):
    """gen_returns: {entry: mean_return_over_seeds} - the same value used for all 3 seeds of that entry, for simplicity."""
    rows = folder / 'rows'
    rows.mkdir(parents=True, exist_ok=True)
    for e in ENTRIES:
        for s in PLAN['seeds']:
            (rows / f'c5diag_{e}_s{s}.json').write_text(json.dumps({'kind': 'c5diag', 'entry': e, 'seed': s, 'return': c5}),
                                                        encoding='utf-8')
        (rows / f'opp_{e}.json').write_text(json.dumps({'kind': 'opp', 'entry': e, 'dp_full': dp_full,
                                                         'static_hop': {'stop': {'return': dijkstra}}}), encoding='utf-8')
        for s in PLAN['seeds']:
            row = {'kind': 'gen', 'entry': e, 'seed': s, 'status': 'complete', 'return': gen_returns[e],
                   'plan_sha256': 'p' * 64, 'trainer_sha256': 't' * 64, 'dataset_sha256': 'd' * 64,
                   'budget_v1_freeze_sha256': 'f' * 64,
                   'invariants': {'q_not_above_dp_full': True, 'identity': True} if invariants_ok else
                                 {'q_not_above_dp_full': False, 'identity': True}}
            (rows / f'gen_{e}_s{s}.json').write_text(json.dumps(row), encoding='utf-8')


def test_generalizes_when_gain_and_win_tie_count_both_clear_the_bar(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    # gain vs C5 (82.5): all >= 1.0; wins/ties dijkstra (90.0): all 3 entries >= 90.0, min_win_tie_entries=2 -> satisfied
    write_rows(tmp_path, {'1097': 90.0, '1099': 91.0, '1119': 90.5}, c5=82.5, dijkstra=90.0)
    out = ob.gen_selection(tmp_path)
    assert out['decision'] == 'GENERALIZES'
    assert out['entries_win_or_tie_dijkstra'] == '3/3'


def test_partial_generalization_when_gain_clears_but_too_few_entries_win_tie(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    # gain vs C5 clears 1.0 everywhere, but only 1/3 entries reach Dijkstra's 90.0 (min_win_tie_entries=2)
    write_rows(tmp_path, {'1097': 90.0, '1099': 84.0, '1119': 84.0}, c5=82.5, dijkstra=90.0)
    out = ob.gen_selection(tmp_path)
    assert out['decision'] == 'PARTIAL_GENERALIZATION'
    assert out['entries_win_or_tie_dijkstra'] == '1/3'


def test_does_not_generalize_when_mean_gain_is_below_the_bar(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, {'1097': 82.7, '1099': 83.0, '1119': 82.6}, c5=82.5, dijkstra=90.0)  # tiny gain, < 1.0 mean
    out = ob.gen_selection(tmp_path)
    assert out['decision'] == 'DOES_NOT_GENERALIZE'


def test_inconclusive_when_a_run_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, {'1097': 90.0, '1099': 91.0, '1119': 90.5}, c5=82.5, dijkstra=90.0)
    (tmp_path / 'rows' / 'gen_1119_s3.json').unlink()
    out = ob.gen_selection(tmp_path)
    assert out['decision'] == 'INCONCLUSIVE'
    assert not out['complete_ok']


def test_inconclusive_when_an_invariant_is_violated(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, {'1097': 90.0, '1099': 91.0, '1119': 90.5}, c5=82.5, dijkstra=90.0, invariants_ok=False)
    out = ob.gen_selection(tmp_path)
    assert out['decision'] == 'INCONCLUSIVE'
    assert not out['invariants_ok']


def test_tie_tolerance_counts_an_exact_tie_as_winning(tmp_path, monkeypatch):
    monkeypatch.setattr(ob, 'gen_plan', lambda: (PLAN, 'p' * 64))
    write_rows(tmp_path, {'1097': 90.0, '1099': 90.0, '1119': 84.0}, c5=82.5, dijkstra=90.0)  # 2 exact ties, 1 clear loss
    out = ob.gen_selection(tmp_path)
    assert out['per_entry']['1097']['wins_or_ties_dijkstra'] is True
    assert out['per_entry']['1119']['wins_or_ties_dijkstra'] is False
    assert out['entries_win_or_tie_dijkstra'] == '2/3'

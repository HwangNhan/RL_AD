"""Topology-only resource probe for V4: state/action counts, time, RAM across fixed horizons H=3..8.

Uses only the existing public V4 API (facts/slice/mdp) and v3.universe. No training, no horizon change,
no attack-semantics authoring. Per-probe guards: stop at >3 GiB peak RSS or >30 min wall. Read-only on data.

usage: python -I scripts/r3_probes/v4_resource_probe.py <dataset.jsonl> <meta.json> <out_csv> <out_json>
"""
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
import psutil
from rladpath.env.goal_a_v3.model import universe, SpaceExplosion
from rladpath.env.goal_a_v4.facts import facts_from_adsynth
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness

RAM_GUARD = 3 * 1024 ** 3
WALL_GUARD = 30 * 60
MAX_STATES = 2_000_000


def peak_rss():
    m = psutil.Process().memory_info()
    return getattr(m, 'peak_wset', m.rss)


def main(dataset, meta_path, out_csv, out_json):
    facts, _ = facts_from_adsynth(dataset)
    meta = json.loads(Path(meta_path).read_text(encoding='utf-8'))
    target = meta['target']
    reps = [('acl', meta['acl_entries'][0]), ('kerberos', meta['kerberos_entries'][0]),
            ('gpo', meta['gpo_entries'][0]), ('mixed', meta['mixed_entries'][0])]
    rows = []
    # d* reference per entry (bounded search, cap 8) — topology only
    dstar = {}
    for cat, entry in reps:
        t = time.monotonic()
        try:
            witness, states = shortest_witness(build_goal_slice(facts, entry, target, 8)[0], 8)
            replay_ok = bool(witness) and replay_full_witness(facts, entry, target, 8, witness) is not False if witness else False
            dstar[entry] = {'d_star': (len(witness) if witness else None), 'planner_states': states,
                            'witness_len': (len(witness) if witness else 0), 'full_replay': bool(witness),
                            'dstar_seconds': time.monotonic() - t}
        except SpaceExplosion as e:
            dstar[entry] = {'d_star': None, 'error': 'SpaceExplosion', 'detail': str(e), 'dstar_seconds': time.monotonic() - t}
    for cat, entry in reps:
        for H in range(3, 9):
            t = time.monotonic()
            status, n_states, n_actions = 'ok', None, None
            try:
                env, _ = build_goal_slice(facts, entry, target, H)
                actions, n_states = universe(env, H, max_states=MAX_STATES)
                n_actions = len(actions)
            except SpaceExplosion as e:
                status = 'space_explosion'
            except Exception as e:  # noqa: BLE001
                status = f'error:{type(e).__name__}'
            elapsed = time.monotonic() - t
            pk = peak_rss()
            if pk > RAM_GUARD:
                status += '+ram_guard'
            if elapsed > WALL_GUARD:
                status += '+wall_guard'
            row = {'category': cat, 'entry': entry, 'H': H, 'status': status,
                   'universe_states': n_states, 'universe_actions': n_actions,
                   'elapsed_seconds': round(elapsed, 3), 'peak_rss_bytes': pk,
                   'd_star': dstar[entry].get('d_star')}
            rows.append(row)
            print(json.dumps(row), flush=True)
            if pk > RAM_GUARD or elapsed > WALL_GUARD:
                print('GUARD TRIPPED, stopping probe', flush=True)
                break
    with open(out_csv, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    Path(out_json).write_text(json.dumps({'dataset': dataset, 'target': target, 'ram_guard_bytes': RAM_GUARD,
        'wall_guard_seconds': WALL_GUARD, 'max_states': MAX_STATES, 'dstar': dstar, 'rows': rows}, indent=1) + '\n',
        encoding='utf-8')
    print('probe written', out_csv, out_json)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])

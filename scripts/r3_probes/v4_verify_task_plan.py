"""Independent re-validation of the V4 task plan against the ACTIVE dataset. Read-only, topology only.

For each task: rebuild sliced base on the active V2 dataset, apply the task's profile, recompute the shortest
witness, confirm full-model replay, confirm witness action types satisfy the profile, and confirm GPO tasks carry
CONTROL_GPO -> MODIFY_GPO -> GPO_APPLY_HOST. Does not read Q/DP/baseline/probabilities.

usage: python -I scripts/r3_probes/v4_verify_task_plan.py <dataset.jsonl> <plan.json> <out.json>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from rladpath.env.goal_a_v4.facts import facts_from_adsynth
from rladpath.env.goal_a_v4.mdp import shortest_witness
from rladpath.env.goal_a_v4.slice import build_goal_slice, replay_full_witness
from rladpath.env.goal_a_v4 import task_profiles as tp

GPO_SEQ = ('CONTROL_GPO', 'MODIFY_GPO', 'GPO_APPLY_HOST')
PROFILE_OBJ = {'ACL_PROFILE': tp.ACL_PROFILE, 'KERBEROS_PROFILE': tp.KERBEROS_PROFILE,
               'GPO_PROFILE': tp.GPO_PROFILE, 'MIXED_PROFILE': tp.MIXED_PROFILE, 'FULL_PROFILE': tp.FULL_PROFILE}


def contains_in_order(types, seq):
    it = iter(types)
    return all(any(t == s for t in it) for s in seq)


def main(dataset, plan_path, out):
    facts, _ = facts_from_adsynth(dataset)
    plan = json.loads(Path(plan_path).read_text(encoding='utf-8'))
    target = plan['tasks'][0]['target']
    results = []
    n_replay = n_profile_ok = n_gpo_ok = n_match_len = 0
    gpo_total = 0
    for t in plan['tasks']:
        entry, profname = t['entry'], t['profile']
        profile = PROFILE_OBJ[profname]
        base, _ = build_goal_slice(facts, entry, target, t['horizon'])
        base = tp.apply_profile(base, profile)
        witness, states = shortest_witness(base, t['horizon'])
        rec = {'entry': entry, 'profile': profname, 'plan_witness_len': len(t['witness']),
               'recomputed_witness_len': (len(witness) if witness else 0)}
        if witness:
            actions = [base.actions_dict[a] for a in witness]
            types = [a['type'] for a in actions]
            rec['recomputed_types'] = types
            prof_ok = tp.validate_witness(profile, actions, entry=entry, target=target)
            rec['profile_ok'] = bool(prof_ok)
            n_profile_ok += bool(prof_ok)
            try:
                replay_full_witness(facts, entry, target, t['horizon'], witness)
                rec['full_replay'] = True
                n_replay += 1
            except Exception as e:  # noqa: BLE001
                rec['full_replay'] = False
                rec['replay_error'] = f'{type(e).__name__}: {e}'
            if len(witness) == len(t['witness']):
                n_match_len += 1
            rec['len_matches_plan'] = len(witness) == len(t['witness'])
            if profname == 'GPO_PROFILE':
                gpo_total += 1
                g = contains_in_order(types, GPO_SEQ)
                rec['gpo_sequence_present'] = g
                n_gpo_ok += g
        else:
            rec['profile_ok'] = rec['full_replay'] = False
        results.append(rec)
    summary = {'dataset': dataset, 'task_count': len(plan['tasks']),
               'full_replay_ok': n_replay, 'profile_ok': n_profile_ok,
               'witness_len_matches_plan': n_match_len,
               'gpo_tasks': gpo_total, 'gpo_sequence_ok': n_gpo_ok,
               'all_41_replay': n_replay == len(plan['tasks']),
               'all_41_profile_ok': n_profile_ok == len(plan['tasks']),
               'all_gpo_have_sequence': n_gpo_ok == gpo_total == 10,
               'all_len_match': n_match_len == len(plan['tasks'])}
    Path(out).write_text(json.dumps({'summary': summary, 'tasks': results}, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3])

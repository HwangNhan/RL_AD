"""Per-task counts versus unique edges for the verified chokes and minimal cut sets of the 41 registered tasks
(from the 2026-11-14 recomputation in choke/). Writes CHOKE_UNIQUE.json."""
import csv, glob, json, os, collections
H = os.path.dirname(os.path.abspath(__file__))
C = [r for r in csv.DictReader(open(os.path.join(H, 'choke', 'VERIFIED_CHOKES.csv'), encoding='utf8')) if r['scope'].startswith('ADSYNTH')]
cs = []
for f in sorted(glob.glob(os.path.join(H, 'choke', 'task_results', 'task_*.json'))):
    if f.endswith('sha256.json'):
        continue
    v = json.load(open(f, encoding='utf8'))['verification']
    cs += [(os.path.basename(f), tuple(sorted(c['edgeKeys'])), c['fullModelCheck'], c.get('proofMethod')) for c in v['verifiedMinimalCutSets']]
by_edge = collections.Counter(r['edge_key'] for r in C)
out = {'chokes_task_level': len(C), 'tasks_with_choke': len({r['scope'] for r in C}), 'chokes_unique_edges': len(by_edge),
       'choke_unique_edges_by_type': dict(collections.Counter({r['edge_key']: r['action_type'] for r in C}.values())),
       'choke_proof_methods': dict(collections.Counter(r['proof_method'] for r in C)),
       'cut_sets_task_level': len(cs), 'tasks_with_cut_set': len({a for a, *_ in cs}), 'cut_sets_unique': len({b for _, b, *_ in cs}),
       'edges_in_cut_sets_unique': len({e for _, b, *_ in cs for e in b}),
       'cut_set_proofs': dict(collections.Counter(f'{c}|{m}' for *_, c, m in cs)),
       'most_shared_choke_edge_task_count': max(by_edge.values())}
json.dump(out, open(os.path.join(H, 'CHOKE_UNIQUE.json'), 'w', encoding='utf8'), indent=1)
print(json.dumps(out, indent=1))

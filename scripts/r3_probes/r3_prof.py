import sys, cProfile, pstats, tempfile, time
from pathlib import Path
sys.path.insert(0, 'src'); sys.path.insert(0, 'scripts')
import r3_assumed_breach as rb
from rladpath.actions import scaled_catalog
from rladpath.data import neo4j_jsonl
from rladpath.experiment_v2 import scoped_universe, candidate_analysis
from rladpath.evaluation import choke_point_ground_truth as gt
from rladpath.graph.capability_graph import build_multigraph
src = 'outputs/review3/sweep/n0_p20_s10_g5.jsonl'
data, report = neo4j_jsonl.convert(src, inherit_ou_aces=True)
g = build_multigraph(data, action_model_version='a3-capabilities-v2')
scaled_catalog.add_extended_edges(g, report['extended_aces'])
acts = scaled_catalog.build(g, extended=True, prune_add_member=True)
rb.TASK['dataset_id'] = 'prof'
src_set = scoped_universe.action_sources(acts)
ent = sorted(n for n, d in g.nodes(data=True) if d.get('type') == 'User' and d.get('enabled') is True and scoped_universe.membership_aware_entry(g, acts, n, sources=src_set)['eligible'])[:30]
u = scoped_universe.build(g, acts, ent)
pair = u.pair_at(int(u.structural_index(10).order[0]))
a = candidate_analysis.CandidateAnalysis(g, acts, pair, Path(tempfile.mkdtemp()), task=rb.TASK, catalog='prof',
        counterfactual=lambda env, i: scaled_catalog.counterfactual(env, gt._change(i), extended=True, prune_add_member=True))
out = a.summary()
while a.stage() == 'reachability' and not out['terminal']:
    out = a.run_slice(20000, 30)
print('reached routes stage', out.get('reachable'))
from rladpath.env import membership_index as mi; ctx = mi.fast_membership(); ctx.__enter__()
pr = cProfile.Profile(); pr.enable(); t = time.perf_counter()
while time.perf_counter() - t < 45 and not out['terminal']:
    out = a.run_slice(20000, 15)
pr.disable()
print('states', out.get('cumulative_states'), 'stage', a.stage())
pstats.Stats(pr).sort_stats('cumulative').print_stats(25)

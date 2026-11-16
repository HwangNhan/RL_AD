"""Report figures fig01-fig11 (draw.io). Run: python make_figures.py  -> figures/*.drawio + figures/FIGURES.json
Every number in a figure comes from a verified source named in SOURCES below; conceptual figures carry no numbers."""
import json
from pathlib import Path

from figkit import Figure

OUT = Path(__file__).with_name('figures')
OUT.mkdir(exist_ok=True)
D, U, R, L = (0.5, 1), (0.5, 0), (1, 0.5), (0, 0.5)
FIGS, META = [], {}


def register(fig, caption, section, sources):
    FIGS.append(fig)
    META[fig.name] = {'caption': caption, 'section': section, 'sources': sources}


# ============================================================ fig01 end-to-end workflow (main text)
f = Figure('fig01_end_to_end_research_workflow', 1000, 450)
f.io('zip', 20, 40, 150, 52, 'SharpHound ZIP', 'Demo upload', 'data')
f.io('ads', 20, 110, 150, 52, 'ADSynth V2 graph', 'research dataset', 'data')
f.box('val', 210, 45, 160, 115, '1. Validation', 'size and type limits\nSHA-256 dataset digest', 'data')
f.box('fact', 410, 45, 160, 115, '2. AD Fact Model', 'principals, ACEs,\nmemberships, sessions,\nSPNs, GPO links', 'data')
f.box('ov', 610, 45, 160, 115, '3. Pair Survey / Overview', 'entry → Domain Admins\nstructural verification\ncoverage, planner v2', 'data')
f.box('mdp', 810, 45, 170, 115, '4. Finite-Horizon MDP', 'state (x, F, δ), H = 8\naction mask, STOP\nreward −1 / +100 / −50', 'rl')
f.box('pol', 810, 215, 170, 115, '5. Policy Analysis', 'Q-learning (C5 / T2)\nDijkstra, Greedy\nexact DP', 'rl')
f.box('ev', 610, 215, 160, 115, '6. Exact Evaluation', 'V(s₀), P(goal),\nP(detected), E[actions]\nevery policy ≤ DP', 'eval')
f.box('chk', 410, 215, 160, 115, '7. Choke Verification', 'single-edge tests\nminimal two-edge cuts\nremediation sets', 'choke')
f.box('res', 210, 215, 160, 115, 'Results and Export', 'result record + digest\nweb views\nJSON / CSV / Markdown', 'result')
f.db('store', 20, 235, 150, 75, 'Result store', '', 'store')
f.edge('zip', 'val', exit=R, entry=(0, 0.3)); f.edge('ads', 'val', exit=R, entry=(0, 0.75))
f.edge('val', 'fact', exit=R, entry=L); f.edge('fact', 'ov', exit=R, entry=L); f.edge('ov', 'mdp', exit=R, entry=L)
f.edge('mdp', 'pol', exit=D, entry=U); f.edge('pol', 'ev', exit=L, entry=R); f.edge('ev', 'chk', exit=L, entry=R)
f.edge('chk', 'res', exit=L, entry=R); f.edge('res', 'store', exit=L, entry=R)
f.text('n1', 210, 345, 770, 34, 'The same environment, probability manifest, reward and horizon are used by every method of a comparison.', size=10, italic=True)
f.legend(20, 395, ['data', 'rl', 'eval', 'choke', 'result', 'store'], per_row=3, cell_w=320)
register(f, 'End-to-end workflow of RL-ADPath, from an AD snapshot to verified choke points and exported results.', '§3.2.3',
         ['report/output_v3/CHAPTER_3_DRAFT.md §3.2–3.10 (component list)'])

# ============================================================ fig02 logical architecture
f = Figure('fig02_logical_system_architecture', 1000, 575)
layers = [('Presentation', 'result', ['Data & Analysis', 'Results', 'History', 'Research Results', 'Model Development\nHistory', 'Reports']),
          ('API and\norchestration', 'store', ['Upload and\ndataset API', 'Survey and\noverview API', 'Plan and\nqueue API', 'Analysis job API',
                                               'Research API', 'Supervisor and\nresource gate']),
          ('Analysis\nservices', 'data', ['Dataset intake', 'AD fact\nextraction', 'Pair survey', 'Structural\nverifier', 'Overview and\nplanner v2',
                                          'Task graph\nand export']),
          ('Scientific\nengine', 'rl', ['MDP environment', 'Q-learning\n(C5 / T2)', 'Baselines\n(Dijkstra, Greedy)', 'Exact DP', 'Exact policy\nevaluator',
                                        'Choke-point\nverifier']),
          ('Storage and\nevidence', 'store', ['Dataset store\n(SHA-256)', 'Structural\npair store', 'Job store and\nresult cache', 'Plan runs and\nprovenance',
                                              'Evidence and\nintegrity lock', 'Exports'])]
for i, (name, kind, comps) in enumerate(layers):
    y = 15 + i * 100
    f.box(f'lay{i}', 20, y, 120, 84, name, kind=kind, tsize=12)
    for j, c in enumerate(comps):
        k = 'eval' if (i == 3 and j in (2, 4)) else ('choke' if (i == 3 and j == 5) else kind)
        f.box(f'c{i}_{j}', 160 + j * 138, y + 10, 128, 64, c, kind=k if kind != 'store' or i == 4 else 'white', tsize=11, bold=False)
    if i:
        f.edge(f'lay{i - 1}', f'lay{i}', exit=D, entry=U)
f.legend(160, 520, ['result', 'data', 'rl', 'eval', 'choke', 'store'], per_row=3, cell_w=270)
register(f, 'Logical architecture of RL-ADPath in five layers.', '§3.2.2',
         ['src/rladpath/api/*.py module list (code freeze c0dd693)', 'frontend/src/components/layout/Layout.tsx (navigation)'])

# ============================================================ fig03 AD graph to MDP mapping
f = Figure('fig03_ad_graph_to_mdp_mapping', 1000, 520)
f.group('g_ad', 20, 20, 430, 420, 'AD snapshot (illustrative example)', 'data')
f.box('n_e', 50, 70, 110, 50, 'entry user', kind='data', tsize=11)
f.box('n_a', 290, 70, 110, 50, 'user A', kind='data', tsize=11)
f.box('n_g', 290, 180, 110, 50, 'group G', kind='white', tsize=11)
f.box('n_w', 290, 290, 110, 50, 'host W', kind='data', tsize=11)
f.box('n_s', 50, 290, 110, 50, 'user S', kind='data', tsize=11)
f.box('n_da', 50, 180, 110, 50, 'Domain Admins', kind='result', tsize=11)
f.edge('n_e', 'n_a', 'GenericAll', exit=R, entry=L, width=1.6)
f.edge('n_a', 'n_g', 'MemberOf', exit=D, entry=U, dashed=True)
f.edge('n_g', 'n_w', 'AdminTo', exit=D, entry=U, width=1.6)
f.edge('n_w', 'n_s', 'HasSession', exit=L, entry=R, width=1.6)
f.edge('n_s', 'n_da', 'MemberOf', exit=U, entry=D, dashed=True)
f.text('k1', 40, 360, 390, 22, 'solid edge = action relation → becomes an RL action', size=10, align='left')
f.text('k2', 40, 384, 390, 22, 'dashed edge = supporting relation (MemberOf) → precondition only', size=10, align='left')
f.text('k3', 40, 408, 390, 22, 'goal: the attacker controls a member of Domain Admins', size=10, align='left')
f.group('g_mdp', 520, 20, 460, 420, 'Finite-horizon MDP  M = (S, A, P, R, H)', 'rl')
f.box('m_s', 540, 58, 190, 112, 'State s = (x, F, δ)', 'x: privileges gained,\nsteps left\nF: failed actions\nδ: detected or not', 'rl')
f.box('m_a', 745, 58, 225, 112, 'Actions A(s)', 'CONTROL_OBJECT (entry → A)\nADMIN_ACCESS (G → W)\nSESSION_CREDENTIAL_ACCESS\nSTOP', 'rl')
f.box('m_p', 540, 185, 200, 105, 'Transition P', 'success p_s = 1 − p_f − p_d\nfailure p_f (action in F)\ndetection p_d (episode ends)', 'rl')
f.box('m_r', 760, 185, 200, 105, 'Reward R (C5)', '−1 per action\n+100 goal\n−50 detection', 'rl')
f.box('m_h', 540, 305, 200, 80, 'Horizon H = 8', 'at most 8 actions', 'rl')
f.box('m_m', 760, 305, 200, 80, 'Action mask', 'only actions whose\npreconditions hold', 'rl')
f.edge('g_ad', 'g_mdp', 'mapping', exit=R, entry=L, width=2, color='#9673a6')
f.text('n3', 20, 455, 960, 40, 'p_f and p_d are simulation coefficients drawn per edge from U(0, 0.2); they are not technique probabilities '
       'published by MITRE ATT&CK.', size=10, italic=True)
register(f, 'Mapping of an AD snapshot to the finite-horizon MDP (illustrative graph; names are placeholders).', '§3.5',
         ['report/output_v3/CHAPTER_3_DRAFT.md Table 2 (action types), §3.5 (state, transition), §3.6 (reward C5)'])

# ============================================================ fig04 Q-learning training loop
f = Figure('fig04_q_learning_training_loop', 1000, 560)
f.box('init', 20, 30, 190, 70, 'Initialise', 'Q = 0, visit counts n = 0\nε = 1.0', 'rl')
f.box('ep', 260, 30, 190, 70, 'Start episode', 'initial state s₀', 'rl')
f.box('cand', 500, 30, 220, 70, 'Candidate actions', 'legal, goal-filtered actions\nplus STOP', 'rl')
f.box('pick', 770, 30, 210, 70, 'Choose action', 'prob. ε: least-tried action\notherwise: highest Q', 'rl')
f.box('env', 770, 150, 210, 80, 'Environment step', 'success / failure / detection\nreward r, next state s′', 'eval')
f.box('upd', 500, 150, 220, 80, 'Online update', 'Q(κ,a) ← Q + α(y − Q)\nα = c / √n(κ,a)', 'rl')
f.diamond('end', 545, 270, 130, 90, 'episode\nended?', kind='store')
f.box('rev', 500, 400, 220, 80, 'Reverse replay', 'update the episode steps\nin reverse order', 'rl')
f.box('eps', 260, 400, 190, 80, 'Decay exploration', 'ε ← max(0.4, ε · decay)', 'rl')
f.diamond('more', 290, 260, 130, 90, 'more\nepisodes?', kind='store')
f.box('inf', 20, 260, 190, 90, 'Greedy inference', 'action = argmax Q\nunseen state: fallback\n(smallest legal id)', 'result')
f.edge('init', 'ep', exit=R, entry=L); f.edge('ep', 'cand', exit=R, entry=L); f.edge('cand', 'pick', exit=R, entry=L)
f.edge('pick', 'env', exit=D, entry=U); f.edge('env', 'upd', exit=L, entry=R); f.edge('upd', 'end', exit=D, entry=U)
f.edge('end', 'cand', 'no', exit=L, entry=(0.1, 1), points=[(480, 315), (480, 125), (522, 125)])
f.edge('end', 'rev', 'yes', exit=D, entry=U); f.edge('rev', 'eps', exit=L, entry=R)
f.edge('eps', 'more', exit=U, entry=D); f.edge('more', 'ep', 'yes', exit=U, entry=D)
f.edge('more', 'inf', 'no', exit=L, entry=R)
f.text('n4', 20, 500, 960, 40, 'Terminal conditions: goal, detection, STOP, dead end, horizon exhausted. '
       'c = 0.5 for C5 (50,000 episodes); T2 uses c = 0.5 then 0.1 (Figure 5).', size=10, italic=True)
register(f, 'Training loop of tabular Q-learning with count-based exploration and reverse replay.', '§3.7.1',
         ['src/rladpath/training/q_trainer_counted.py (exploration, online + reverse replay)',
          'configs/grounded_v2_c5_freeze.yaml (ε 1.0 → 0.4, α = 0.5, visit schedule)'])

# ============================================================ fig05 C5 and T2 training contracts
f = Figure('fig05_c5_t2_training_contracts', 1000, 470)
f.text('ax0', 170, 20, 100, 20, 'episode 1', size=10)
f.text('ax1', 395, 20, 90, 20, '50,000', size=10, bold=True)
f.text('ax2', 900, 20, 80, 20, '200,000', size=10)
f.box('c5l', 20, 60, 150, 80, 'C5 Frozen', 'registered study', 'rl')
f.box('c5b', 180, 60, 260, 70, 'α = 0.5 / √n', 'episodes 1–50,000', 'rl')
f.box('t2l', 20, 170, 150, 80, 'T2 Staged', 'post-hoc\nengineering release', 'rl')
f.box('t2a', 180, 170, 260, 70, 'Phase 1: α = 0.5 / √n', 'episodes 1–50,000 (same as C5)', 'rl')
f.box('t2b', 460, 170, 520, 70, 'Phase 2: α = 0.1 / √n', 'episodes 50,001–200,000; no reset of Q-table, counters, ε or RNG', 'rl')
f.diamond('gate', 330, 265, 220, 110, 'gate at 50,000:\nT2 Q digest = locked\nC5 Q digest?', kind='store')
f.box('gres', 560, 280, 420, 80, 'Gate result on the 615 registered identities',
      'Q digest equal 615 / 615 · baselines equal 615 / 615\nno run with T2 above DP', 'result')
f.edge('t2a', 'gate', exit=D, entry=U); f.edge('gate', 'gres', 'passed', exit=R, entry=L)
f.edge('t2a', 't2b', exit=R, entry=L)
f.text('n5', 20, 390, 960, 50, 'Both contracts use the same reward (C5 Frozen: −1 / +100 / −50), H = 8 and evaluator. T2 has four times the '
       'training budget of C5, so the effect of the schedule is not separated from the effect of the budget.', size=10, italic=True)
register(f, 'Training contracts of C5 and T2 and the episode-50,000 reproduction gate.', '§3.7.8',
         ['src/rladpath/api/grounded_v4_q_policy.py training_contract()',
          'report/RL_ADPath_Evidence_Package_v3/.../v4_t2_registered_tasks_20261114/SUMMARY.json gate (SHA 6491b04d…)',
          'outputs/review3/rl_goal_a_v4_t2_engineering_release_v1/RELEASE_DECISION.json (no reset; SHA baa8c10b…)'])

# ============================================================ fig06 experimental evidence design
f = Figure('fig06_experimental_evidence_design', 1000, 430)
f.text('src', 20, 15, 960, 26, 'Source of every task: the single synthetic ADSynth V2 graph (research) or controlled lab collections (Demo)', size=11, bold=True)
cols = [('l1', 'Original C5 study', 'Registered / main', '41 tasks × 3 manifests\n× 5 seeds = 615 runs\nfrozen C5 configuration', 'result'),
        ('l2', 'Paired T2 evaluation', 'Supplementary post-hoc', 'same 615 identities\nplan fixed before the run\nnot an external holdout', 'result'),
        ('l3', 'Policy development', 'Non-confirmatory', 'K rounds, K4, T2 design\n21 development tasks\n49 same-graph OOS tasks', 'store'),
        ('l4', 'Engineering Demo', 'Illustration only', 'Demo1, Demo2, Demo3\nlab SharpHound collections\nno population claim', 'data')]
for i, (cid, title, status, body, kind) in enumerate(cols):
    x = 20 + i * 245
    f.box(cid, x, 60, 225, 110, title, body, kind)
    f.box(cid + 's', x + 30, 200, 165, 40, status, kind='white', tsize=11, bold=False)
    f.edge(cid, cid + 's', exit=D, entry=U)
f.box('claims', 20, 290, 960, 70, 'Claims allowed', 'Main conclusions: C5 study (within the model). T2: supplementary, post-hoc, schedule and budget not separated. '
      'Development and OOS: selection and description only. Demo: shows that the implementation works; never population evidence.', 'store')
f.text('n6', 20, 380, 960, 40, 'Statistical unit in every layer: the task. Runs are repeated measurements of a task, not independent AD environments.',
       size=10, italic=True)
register(f, 'The four evidence layers of the study and the claims each layer supports.', '§3.1',
         ['report/output_v3/CHAPTER_3_DRAFT.md §3.1 and Table (development 21 tasks × 5 seeds; OOS 49 tasks × 3 seeds)',
          'report/output_v3/CHAPTER_4_DRAFT.md line 50'])

# ============================================================ fig07 automatic overview and planner v2
f = Figure('fig07_automatic_overview_planner_v2', 1000, 560)
steps = [('p1', 'Pair enumeration', 'enabled User / Computer\n× Domain Admins, same domain'),
         ('p2', 'Survey', 'witness within H = 8'),
         ('p3', 'Structural verification', 'witness edges + bypass\nwitnesses, full-model proof'),
         ('p4', 'Scoped overview', 'coverage, scope labels,\naffected pairs per choke')]
for i, (cid, t, b) in enumerate(steps):
    f.box(cid, 20 + i * 245, 30, 220, 80, t, b, 'data')
    if i:
        f.edge(steps[i - 1][0], cid, exit=R, entry=L)
f.box('st', 20, 150, 220, 90, 'Pair status', 'goal already satisfied · no path\ninconclusive · verified', 'store')
f.edge('p2', 'st', exit=D, entry=(0.75, 0))
f.group('pl', 270, 150, 710, 190, 'Structural planner v2 (goal-a-v4-structural-planner-v2)', 'choke')
f.box('r1', 290, 188, 210, 92, 'Primary choke representative', 'first by the ranking below', 'choke')
f.box('r2', 520, 188, 210, 92, 'Additional choke representatives', 'greedy cover of remediation\ngroups, at most 3 in total', 'choke')
f.box('r3', 750, 188, 210, 92, 'Bypass control representative', 'verified, no single-edge choke\n(at most one)', 'data')
f.text('rk', 290, 288, 670, 46, 'Ranking: newly represented remediation groups → distinct affected pairs → technique types → branch points → '
       'representative routes → bypass routes → d* > 1 → smaller resource estimate → SHA-256 tie-break. '
       'Never reads Q, return, P(goal), DP or names.', size=10, align='left')
f.edge('p4', 'pl', exit=D, entry=(0.85, 0))
f.box('gate', 270, 380, 220, 88, 'Resource gate', '≤ 2,000 states · ≤ 200 actions\n≤ 20 s · ≤ 512 MiB', 'store')
f.box('ref', 20, 380, 200, 88, 'Refused (HTTP 409)', 'no job is created', 'white')
f.box('q', 540, 380, 210, 88, 'Deep-analysis queue', 'immutable plan snapshot\none pair at a time, cancel / resume', 'rl')
f.box('job', 790, 380, 190, 88, 'Per-pair deep analysis', 'T2, four methods, exact\nevaluation, choke verification', 'eval')
f.edge('pl', 'gate', exit=(0.16, 1), entry=U); f.edge('gate', 'ref', 'exceeds', exit=L, entry=R)
f.edge('gate', 'q', 'passes', exit=R, entry=L); f.edge('q', 'job', exit=R, entry=L)
f.note('warn', 20, 490, 960, 50, 'Dataset-wide structural claims come from the overview; each deep-analysis result applies to one entry → target pair.', 'choke')
register(f, 'Automatic analysis: dataset overview, structural planner v2 and the deep-analysis queue.', '§3.9',
         ['src/rladpath/api/grounded_v4_overview.py, grounded_v4_representative_planner.py, grounded_v4_plan_api.py (freeze c0dd693)'])

# ============================================================ fig08 exact choke verification
f = Figure('fig08_exact_choke_verification', 1000, 580)
f.box('e1', 360, 20, 280, 60, 'Block one eligible action edge', 'fresh copy of the original model', 'choke')
f.diamond('d1', 410, 110, 180, 100, 'target reachable\nwithin H = 8?')
f.box('pf', 700, 120, 270, 80, 'Full-model proof', 'monotone closure or exact BFS\non the unsliced model', 'choke')
f.box('vc', 700, 240, 270, 60, 'Verified single-edge choke', kind='choke')
f.box('inc', 700, 320, 270, 60, 'Inconclusive', 'budget reached: never a choke', 'white')
f.box('bw', 20, 120, 270, 80, 'Bypass witness', 'a route that avoids the edge', 'data')
f.diamond('d2', 65, 230, 180, 100, 'ΔV or ΔP(goal)\n> 0?')
f.box('hi', 20, 345, 125, 55, 'High-impact edge', kind='eval', tsize=11)
f.box('ne', 165, 345, 125, 55, 'No effect', kind='white', tsize=11)
f.box('e2', 360, 335, 280, 65, 'Block a second edge', 'taken from the bypass witness', 'choke')
f.diamond('d3', 410, 410, 180, 80, 'target reachable\nwithin H = 8?')
f.diamond('d4', 700, 410, 190, 80, 'each edge alone\nineffective?')
f.box('cut', 700, 522, 270, 48, 'Minimal two-edge cut set', kind='choke')
f.box('nc', 360, 522, 280, 48, 'Not a cut set: try the next edge', kind='white', tsize=11, bold=False)
f.edge('e1', 'd1', exit=D, entry=U)
f.edge('d1', 'pf', 'no', exit=R, entry=L); f.edge('pf', 'vc', 'proven', exit=D, entry=U); f.edge('pf', 'inc', 'budget\nreached', exit=R, entry=R, points=[(990, 160), (990, 350)], dashed=True)
f.edge('d1', 'bw', 'yes', exit=L, entry=R); f.edge('bw', 'd2', exit=D, entry=U)
f.edge('d2', 'hi', 'yes', exit=(0.25, 0.85), entry=U); f.edge('d2', 'ne', 'no', exit=(0.75, 0.85), entry=U)
f.edge('bw', 'e2', 'no single-edge\nchoke', exit=(1, 0.85), entry=L, points=[(330, 188), (330, 367)])
f.edge('e2', 'd3', exit=D, entry=U); f.edge('d3', 'd4', 'no', exit=R, entry=L); f.edge('d4', 'cut', 'yes', exit=D, entry=U)
f.edge('d3', 'nc', 'yes', exit=D, entry=U)
f.text('n8', 20, 420, 330, 140, 'Minimal means no proper subset cuts; it is not necessarily a minimum cut. '
       'Cut sets of three or more edges are not searched. A verdict holds for one pair, within the model, H and profile.',
       size=10, italic=True, align='left')
register(f, 'Exact choke verification by single-edge and two-edge counterfactuals with full-model proofs.', '§3.10',
         ['src/rladpath/api/goal_a_v4_verified_choke.py, grounded_v4_structural.py (freeze c0dd693)'])

# ============================================================ fig09 hotspot versus choke
f = Figure('fig09_hotspot_vs_choke', 1000, 460)
f.group('ga', 20, 20, 460, 330, 'Policy hotspot with a bypass', 'eval')
f.box('a_e', 40, 160, 90, 44, 'entry', kind='data', tsize=11)
f.box('a_x', 200, 80, 90, 44, 'X', kind='data', tsize=11)
f.box('a_y', 200, 240, 90, 44, 'Y', kind='data', tsize=11)
f.box('a_t', 370, 160, 90, 44, 'target', kind='result', tsize=11)
f.edge('a_e', 'a_x', 'used often', exit=(0.5, 0), entry=L, color='#d79b00', width=3)
f.edge('a_x', 'a_t', exit=R, entry=(0.5, 0), color='#d79b00', width=3)
f.edge('a_e', 'a_y', exit=D, entry=L); f.edge('a_y', 'a_t', 'bypass', exit=R, entry=D)
f.text('ta', 40, 300, 420, 40, 'Blocking entry → X lowers the value but the target stays reachable: high occupancy, not a choke.', size=10, align='left')
f.group('gb', 520, 20, 460, 330, 'Verified choke on every route', 'choke')
f.box('b_e', 540, 160, 90, 44, 'entry', kind='data', tsize=11)
f.box('b_x', 680, 80, 90, 44, 'X', kind='data', tsize=11)
f.box('b_y', 680, 240, 90, 44, 'Y', kind='data', tsize=11)
f.box('b_c', 770, 160, 60, 44, 'C', kind='data', tsize=11)
f.box('b_t', 900, 160, 70, 44, 'target', kind='result', tsize=11)
f.edge('b_e', 'b_x', exit=(0.5, 0), entry=L); f.edge('b_e', 'b_y', exit=D, entry=L)
f.edge('b_x', 'b_c', exit=R, entry=(0.5, 0)); f.edge('b_y', 'b_c', exit=R, entry=D)
f.edge('b_c', 'b_t', 'choke', exit=R, entry=L, color='#b85450', width=3)
f.text('tb', 540, 300, 420, 40, 'Every route passes C → target; blocking it alone makes the target unreachable (proved).', size=10, align='left')
f.box('def1', 20, 370, 310, 75, 'Policy hotspot', 'edge attempted by a policy\n(occupancy > 0): behaviour only', 'eval')
f.box('def2', 345, 370, 310, 75, 'High-impact edge', 'removal lowers V or P(goal)\nbut a bypass remains', 'data')
f.box('def3', 670, 370, 310, 75, 'Verified choke', 'removal alone makes the target\nunreachable within H (full-model proof)', 'choke')
register(f, 'Policy hotspot versus verified choke (conceptual example; no measured values).', '§4.9.5',
         ['report/output_v3/CHAPTER_3_DRAFT.md §3.10.1 (terminology)'])

# ============================================================ fig10 Demo3 structural findings
f = Figure('fig10_demo3_structural_findings', 1000, 560)
f.group('go', 20, 20, 300, 450, 'Demo3 dataset overview (H = 8, FULL)', 'data')
rows = [('In-scope pairs', '37'), ('Concluded', '37 / 37'), ('Goal already satisfied', '5'), ('Reachable and verified', '32'),
        ('With single-edge choke', '30'), ('Without single-edge choke', '2')]
for i, (k, v) in enumerate(rows):
    f.box(f'o{i}', 40, 60 + i * 66, 180, 50, k, kind='white', tsize=11, bold=False)
    f.box(f'v{i}', 230, 60 + i * 66, 70, 50, v, kind='data', tsize=12)
f.box('pr', 360, 30, 300, 110, 'Primary choke representative', 'RLN3.SVCB → Domain Admins, d* = 5\n30 distinct affected pairs\n60 choke–pair proof incidences', 'choke')
f.box('by', 690, 30, 290, 110, 'Bypass control representative', 'DUNG.USER → Domain Admins, d* = 2\nno single-edge choke\n1 minimal two-edge cut set', 'data')
f.box('pa', 360, 190, 300, 80, 'Action proof 1: CONTROL_GPO', 'GenericWrite: RLN3.GPO → GPO\nRLAD-DEMO3-KG-3X2', 'choke')
f.box('pb', 360, 290, 300, 80, 'Action proof 2: MODIFY_GPO', 'RestrictedGroups on the same GPO', 'choke')
f.box('rg', 690, 215, 290, 125, 'One remediation group', 'GPO B3B0094D-17ED-4377-\nB309-A8B709B0CB10\nchoke of 30 of 32 escalation pairs\nscope label: per-pair choke', 'choke')
f.edge('pr', 'pa', exit=(0, 0.75), entry=L, points=[(345, 112), (345, 230)]); f.edge('pr', 'pb', exit=(0, 0.75), entry=L, points=[(345, 112), (345, 330)])
f.edge('pa', 'rg', exit=R, entry=(0, 0.3)); f.edge('pb', 'rg', exit=R, entry=(0, 0.75))
f.box('rep', 360, 400, 620, 60, 'Representatives of every choke remediation group: 1 of 1 (0 not represented)', kind='result', tsize=11)
f.note('warn', 20, 485, 960, 60, 'Engineering Demo evidence (lab collection), not part of the registered 615 runs. The two deep-analysis jobs were '
       'created under the planner-v1 snapshot; planner v2 later selected the same two pairs with the same roles (no retraining). '
       'Each result applies to its entry → target pair only.', 'choke')
register(f, 'Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group.', '§4.12.4',
         ['outputs/review3/rl_goal_a_v4_automatic_overview_v1/PLAN_V2_DEMOS.txt (planner v2 on Demo3)',
          'outputs/review3/rl_goal_a_v4_automatic_overview_v1/freeze_demo_check/FREEZE_DEMO_CHECK.json (overview 37/37)',
          'outputs/review3/rl_goal_a_v4_automatic_overview_v1/DEMO3_REGRESSION.txt (GPO choke edges)'])

# ============================================================ fig11 physical architecture (placeholder)
f = Figure('fig11_physical_architecture', 1000, 300)
f.box('ph', 150, 80, 700, 120, 'Physical architecture: placeholder',
      'Physical architecture pending final confirmation of the controlled AD lab deployment.\nNo host, IP address, VLAN or location is drawn.', 'white')
register(f, 'Physical architecture (placeholder, not inserted into the report).', '§3.2.1', ['none (pending confirmation)'])

# ------------------------------------------------------------ write
report = {}
for fig in FIGS:
    (OUT / f'{fig.name}.drawio').write_text(fig.xml(), encoding='utf8')
    report[fig.name] = {**META[fig.name], **fig.stats(), 'overlaps': fig.overlaps(), 'width': fig.width, 'height': fig.height}
(OUT / 'FIGURES.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf8')
for k, v in report.items():
    print(k, v['nodes'], 'nodes', v['edges'], 'edges', 'overlaps', v['overlaps'], 'overflow', v['overflow'])

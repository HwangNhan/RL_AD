"""Portrait versions of the report diagrams (A4 portrait text area 15.92 cm wide), the new physical-architecture diagram, and
the three portrait panels of the detailed overall architecture. Content (labels, boxes, arrows) is taken from
make_figures.py and make_overall_v4.py; only the layout changes. All text is at least 10 (13.5 px after FONT_SCALE):
on a 640 px canvas printed 15.92 cm wide that is 9.5 pt, on a 700 px canvas 8.7 pt.
Run: python make_figures_portrait.py -> figures_portrait/*.drawio (+ fig11 at report/drawio/) and FIGURES_PORTRAIT.json"""
import json
from pathlib import Path

from figkit import Figure

HERE = Path(__file__).parent
OUT = HERE / 'figures_portrait'
OUT.mkdir(exist_ok=True)
D, U, R, L = (0.5, 1), (0.5, 0), (1, 0.5), (0, 0.5)
FIGS, META = [], {}


def register(fig, caption, source):
    FIGS.append(fig)
    META[fig.name] = {'caption': caption, 'source': source}


# ============================================================ fig06 evidence layers (portrait)
f = Figure('fig06_experimental_evidence_design_p', 640, 650)
f.text('src', 20, 10, 600, 44, 'Source of every task: the single synthetic ADSynth V2 graph (research) or controlled lab collections (Demo)', size=11, bold=True)
cols = [('l1', 'Original C5 study', 'Registered / main', '41 tasks × 3 manifests\n× 5 seeds = 615 runs\nfrozen C5 configuration', 'result'),
        ('l2', 'Paired T2 evaluation', 'Supplementary post-hoc', 'same 615 identities\nplan fixed before the run\nnot an external holdout', 'result'),
        ('l3', 'Policy development', 'Non-confirmatory', 'K rounds, K4, T2 design\n21 development tasks\n49 same-graph OOS tasks', 'store'),
        ('l4', 'Engineering Demo', 'Illustration only', 'Demo1, Demo2, Demo3\nlab SharpHound collections\nno population claim', 'data')]
for i, (cid, title, status, body, kind) in enumerate(cols):
    x, y = 20 + (i % 2) * 310, 70 + (i // 2) * 190
    f.box(cid, x, y, 290, 115, title, body, kind)
    f.box(cid + 's', x + 45, y + 135, 200, 38, status, kind='white', tsize=10, bold=False)
    f.edge(cid, cid + 's', exit=D, entry=U)
f.box('claims', 20, 460, 600, 120, 'Claims allowed', 'Main conclusions: C5 study (within the model). T2: supplementary, post-hoc, schedule and budget '
      'not separated. Development and OOS: selection and description only. Demo: shows that the implementation works; never '
      'population evidence.', 'store')
f.text('n6', 20, 590, 600, 50, 'Statistical unit in every layer: the task. Runs are repeated measurements of a task, not independent AD environments.',
       size=10, italic=True)
register(f, 'The four evidence layers of the study and the claims each layer supports', 'make_figures.py fig06 (same content)')

# ============================================================ fig02 logical architecture (portrait)
f = Figure('fig02_logical_system_architecture_p', 640, 800)
layers = [('Presentation', 'result', ['Data & Analysis', 'Results', 'History', 'Research Results', 'Model Development History', 'Reports']),
          ('API and orchestration', 'store', ['Upload and dataset API', 'Survey and overview API', 'Plan and queue API', 'Analysis job API',
                                              'Research API', 'Supervisor and resource gate']),
          ('Analysis services', 'data', ['Dataset intake', 'AD fact extraction', 'Pair survey', 'Structural verifier', 'Overview and planner v2',
                                          'Task graph and export']),
          ('Scientific engine', 'rl', ['MDP environment', 'Q-learning (C5 / T2)', 'Baselines (Dijkstra, Greedy)', 'Exact DP',
                                        'Exact policy evaluator', 'Choke-point verifier']),
          ('Storage and evidence', 'store', ['Dataset store (SHA-256)', 'Structural pair store', 'Job store and result cache',
                                             'Plan runs and provenance', 'Evidence and integrity lock', 'Exports'])]
for i, (name, kind, comps) in enumerate(layers):
    y = 15 + i * 145
    f.box(f'lay{i}', 20, y, 120, 128, name, kind=kind, tsize=11)
    for j, c in enumerate(comps):
        k = 'eval' if (i == 3 and j in (2, 4)) else ('choke' if (i == 3 and j == 5) else kind)
        f.box(f'c{i}_{j}', 155 + (j % 3) * 158, y + 4 + (j // 3) * 64, 150, 58, c,
              kind=k if kind != 'store' or i == 4 else 'white', tsize=10, bold=False)
    if i:
        f.edge(f'lay{i - 1}', f'lay{i}', exit=D, entry=U)
f.legend(20, 740, ['result', 'data', 'rl', 'eval', 'choke', 'store'], per_row=3, cell_w=200)
register(f, 'Logical architecture of RL-ADPath in five layers', 'make_figures.py fig02 (same content)')

# ============================================================ fig03 AD graph to MDP (portrait)
f = Figure('fig03_ad_graph_to_mdp_mapping_p', 640, 860)
f.group('g_ad', 20, 15, 600, 360, 'AD snapshot (illustrative example)', 'data')
f.box('n_e', 50, 65, 120, 50, 'entry user', kind='data', tsize=11)
f.box('n_a', 430, 65, 120, 50, 'user A', kind='data', tsize=11)
f.box('n_g', 430, 160, 120, 50, 'group G', kind='white', tsize=11)
f.box('n_w', 430, 255, 120, 50, 'host W', kind='data', tsize=11)
f.box('n_s', 50, 255, 120, 50, 'user S', kind='data', tsize=11)
f.box('n_da', 50, 160, 120, 50, 'Domain Admins', kind='result', tsize=11)
f.edge('n_e', 'n_a', 'GenericAll', exit=R, entry=L, width=1.6)
f.edge('n_a', 'n_g', 'MemberOf', exit=D, entry=U, dashed=True)
f.edge('n_g', 'n_w', 'AdminTo', exit=D, entry=U, width=1.6)
f.edge('n_w', 'n_s', 'HasSession', exit=L, entry=R, width=1.6)
f.edge('n_s', 'n_da', 'MemberOf', exit=U, entry=D, dashed=True)
f.text('k1', 40, 312, 560, 20, 'solid edge = action relation → becomes an RL action', size=10, align='left')
f.text('k2', 40, 332, 560, 20, 'dashed edge = supporting relation (MemberOf) → precondition only', size=10, align='left')
f.text('k3', 40, 352, 560, 20, 'goal: the attacker controls a member of Domain Admins', size=10, align='left')
f.group('g_mdp', 20, 425, 600, 360, 'Finite-horizon MDP  M = (S, A, P, R, H)', 'rl')
f.box('m_s', 35, 460, 280, 115, 'State s = (x, F, δ)', 'x: privileges gained, steps left\nF: failed actions\nδ: detected or not', 'rl')
f.box('m_a', 325, 460, 280, 115, 'Actions A(s)', 'CONTROL_OBJECT (entry → A)\nADMIN_ACCESS (G → W)\nSESSION_CREDENTIAL_ACCESS\nSTOP', 'rl')
f.box('m_p', 35, 585, 280, 100, 'Transition P', 'success p_s = 1 − p_f − p_d\nfailure p_f (action in F)\ndetection p_d (episode ends)', 'rl')
f.box('m_r', 325, 585, 280, 100, 'Reward R (C5)', '−1 per action\n+100 goal\n−50 detection', 'rl')
f.box('m_h', 35, 695, 280, 75, 'Horizon H = 8', 'at most 8 actions', 'rl')
f.box('m_m', 325, 695, 280, 75, 'Action mask', 'only actions whose preconditions hold', 'rl')
f.edge('g_ad', 'g_mdp', 'mapping', exit=D, entry=U, width=2, color='#9673a6')
f.text('n3', 20, 795, 600, 55, 'p_f and p_d are simulation coefficients drawn per edge from U(0, 0.2); they are not technique probabilities '
       'published by MITRE ATT&CK.', size=10, italic=True)
register(f, 'Mapping of an AD snapshot to the finite-horizon MDP (illustrative graph; names are placeholders)', 'make_figures.py fig03 (same content)')

# ============================================================ fig05 C5 and T2 contracts (portrait)
f = Figure('fig05_c5_t2_training_contracts_p', 640, 690)
f.box('c5l', 20, 20, 180, 80, 'C5 Frozen', 'registered study', 'rl')
f.box('c5b', 220, 25, 400, 70, 'α = 0.5 / √n', 'episodes 1–50,000', 'rl')
f.box('t2l', 20, 140, 180, 90, 'T2 Staged', 'post-hoc engineering release', 'rl')
f.box('t2a', 220, 130, 400, 66, 'Phase 1: α = 0.5 / √n', 'episodes 1–50,000 (same as C5)', 'rl')
f.box('t2b', 220, 215, 400, 80, 'Phase 2: α = 0.1 / √n', 'episodes 50,001–200,000; no reset of Q-table, counters, ε or RNG', 'rl')
f.edge('t2a', 't2b', exit=D, entry=U)
f.diamond('gate', 180, 330, 280, 125, 'gate at 50,000:\nT2 Q digest = locked\nC5 Q digest?', kind='store')
f.edge('t2a', 'gate', exit=L, entry=L, points=[(208, 163), (208, 310), (160, 310), (160, 392)])
f.box('gres', 20, 490, 600, 85, 'Gate result on the 615 registered identities',
      'Q digest equal 615 / 615 · baselines equal 615 / 615 · no run with T2 above DP', 'result')
f.edge('gate', 'gres', 'passed', exit=D, entry=U)
f.text('n5', 20, 590, 600, 90, 'Both contracts use the same reward (C5 Frozen: −1 / +100 / −50), H = 8 and evaluator. T2 has four times the '
       'training budget of C5, so the effect of the schedule is not separated from the effect of the budget.', size=10, italic=True)
register(f, 'Training contracts of C5 and T2 and the episode-50,000 reproduction gate', 'make_figures.py fig05 (same content)')

# ============================================================ fig07 automatic overview and planner v2 (portrait)
f = Figure('fig07_automatic_overview_planner_v2_p', 640, 900)
f.box('p1', 20, 20, 290, 80, 'Pair enumeration', 'enabled User / Computer × Domain Admins, same domain', 'data')
f.box('p2', 330, 20, 290, 80, 'Survey', 'witness within H = 8', 'data')
f.box('p3', 330, 125, 290, 80, 'Structural verification', 'witness edges + bypass witnesses, full-model proof', 'data')
f.box('p4', 20, 125, 290, 80, 'Scoped overview', 'coverage, scope labels, affected pairs per choke', 'data')
f.edge('p1', 'p2', exit=R, entry=L); f.edge('p2', 'p3', exit=D, entry=U); f.edge('p3', 'p4', exit=L, entry=R)
f.box('st', 330, 230, 290, 75, 'Pair status', 'goal already satisfied · no path · inconclusive · verified', 'store')
f.edge('p2', 'st', exit=R, entry=R, points=[(632, 60), (632, 267)])
f.group('pl', 20, 330, 600, 270, 'Structural planner v2 (goal-a-v4-structural-planner-v2)', 'choke')
f.box('r1', 35, 370, 180, 112, 'Primary choke representative', 'first by the ranking below', 'choke')
f.box('r2', 230, 370, 180, 112, 'Additional choke representatives', 'greedy cover of remediation groups, at most 3 in total', 'choke')
f.box('r3', 425, 370, 180, 112, 'Bypass control representative', 'verified, no single-edge choke (at most one)', 'data')
f.text('rk', 35, 490, 570, 104, 'Ranking: newly represented remediation groups → distinct affected pairs → technique types → branch points → '
       'representative routes → bypass routes → d* > 1 → smaller resource estimate → SHA-256 tie-break. '
       'Never reads Q, return, P(goal), DP or names.', size=10, align='left')
f.edge('p4', 'pl', exit=D, entry=(0.24, 0))
f.box('ref', 20, 640, 180, 90, 'Refused (HTTP 409)', 'no job is created', 'white')
f.box('gate', 225, 640, 190, 90, 'Resource gate', '≤ 2,000 states · ≤ 200 actions · ≤ 20 s · ≤ 512 MiB', 'store')
f.box('q', 440, 640, 180, 90, 'Deep-analysis queue', 'immutable plan snapshot; one pair at a time, cancel / resume', 'rl')
f.edge('pl', 'gate', exit=(0.53, 1), entry=U); f.edge('gate', 'ref', 'exceeds', exit=L, entry=R)
f.edge('gate', 'q', 'passes', exit=R, entry=L)
f.box('job', 440, 760, 180, 95, 'Per-pair deep analysis', 'T2, four methods, exact evaluation, choke verification', 'eval')
f.edge('q', 'job', exit=D, entry=U)
f.note('warn', 20, 760, 400, 95, 'Dataset-wide structural claims come from the overview; each deep-analysis result applies to one entry → target pair.', 'choke')
register(f, 'Automatic analysis: dataset overview, structural planner v2 and the deep-analysis queue', 'make_figures.py fig07 (same content)')

# ============================================================ fig08 exact choke verification (portrait)
f = Figure('fig08_exact_choke_verification_p', 640, 900)
f.box('e1', 180, 10, 280, 64, 'Block one eligible action edge', 'fresh copy of the original model', 'choke')
f.diamond('d1', 225, 95, 190, 105, 'target reachable\nwithin H = 8?')
f.box('bw', 20, 225, 270, 75, 'Bypass witness', 'a route that avoids the edge', 'data')
f.box('pf', 350, 225, 235, 75, 'Full-model proof', 'monotone closure or exact BFS on the unsliced model', 'choke')
f.box('vc', 350, 330, 235, 55, 'Verified single-edge choke', kind='choke')
f.box('inc', 350, 410, 235, 70, 'Inconclusive', 'budget reached: never a choke', 'white')
f.edge('e1', 'd1', exit=D, entry=U)
f.edge('d1', 'bw', 'yes', exit=L, entry=U); f.edge('d1', 'pf', 'no', exit=R, entry=U)
f.edge('pf', 'vc', 'proven', exit=D, entry=U)
f.edge('pf', 'inc', 'budget\nreached', exit=R, entry=R, points=[(605, 262), (605, 445)], dashed=True)
f.diamond('d2', 60, 325, 190, 100, 'ΔV or ΔP(goal)\n> 0?')
f.edge('bw', 'd2', exit=D, entry=U)
f.box('hi', 20, 455, 130, 58, 'High-impact edge', kind='eval', tsize=11)
f.box('ne', 160, 455, 130, 58, 'No effect', kind='white', tsize=11)
f.edge('d2', 'hi', 'yes', exit=(0.25, 0.85), entry=U); f.edge('d2', 'ne', 'no', exit=(0.75, 0.85), entry=U)
f.box('e2', 180, 540, 280, 76, 'Block a second edge', 'if no single-edge choke: taken from the bypass witness', 'choke')
f.edge('bw', 'e2', exit=L, entry=L, points=[(8, 262), (8, 578)])
f.diamond('d3', 225, 630, 190, 90, 'target reachable\nwithin H = 8?')
f.diamond('d4', 430, 630, 200, 90, 'each edge alone\nineffective?')
f.edge('e2', 'd3', exit=D, entry=U); f.edge('d3', 'd4', 'no', exit=R, entry=L)
f.box('nc', 20, 750, 300, 50, 'Not a cut set: try the next edge', kind='white', tsize=11, bold=False)
f.box('cut', 370, 750, 250, 50, 'Minimal two-edge cut set', kind='choke')
f.edge('d3', 'nc', 'yes', exit=D, entry=(0.95, 0)); f.edge('d4', 'cut', 'yes', exit=D, entry=(0.66, 0))
f.text('n8', 20, 815, 600, 75, 'Minimal means no proper subset cuts; it is not necessarily a minimum cut. Cut sets of three or more edges '
       'are not searched. A verdict holds for one pair, within the model, H and profile.', size=10, italic=True, align='left')
register(f, 'Exact choke verification by single-edge and two-edge counterfactuals with full-model proofs', 'make_figures.py fig08 (same content)')

# ============================================================ fig09 hotspot versus choke (portrait)
f = Figure('fig09_hotspot_vs_choke_p', 640, 800)
f.group('ga', 20, 15, 600, 290, 'Policy hotspot with a bypass', 'eval')
f.box('a_e', 50, 140, 100, 46, 'entry', kind='data', tsize=11)
f.box('a_x', 270, 65, 100, 46, 'X', kind='data', tsize=11)
f.box('a_y', 270, 210, 100, 46, 'Y', kind='data', tsize=11)
f.box('a_t', 490, 140, 100, 46, 'target', kind='result', tsize=11)
f.edge('a_e', 'a_x', 'used often', exit=(0.5, 0), entry=L, color='#d79b00', width=3)
f.edge('a_x', 'a_t', exit=R, entry=(0.5, 0), color='#d79b00', width=3)
f.edge('a_e', 'a_y', exit=D, entry=L); f.edge('a_y', 'a_t', 'bypass', exit=R, entry=D)
f.text('ta', 35, 265, 570, 35, 'Blocking entry → X lowers the value but the target stays reachable: high occupancy, not a choke.', size=10, align='left')
f.group('gb', 20, 325, 600, 290, 'Verified choke on every route', 'choke')
f.box('b_e', 50, 450, 100, 46, 'entry', kind='data', tsize=11)
f.box('b_x', 230, 375, 100, 46, 'X', kind='data', tsize=11)
f.box('b_y', 230, 520, 100, 46, 'Y', kind='data', tsize=11)
f.box('b_c', 380, 450, 70, 46, 'C', kind='data', tsize=11)
f.box('b_t', 510, 450, 90, 46, 'target', kind='result', tsize=11)
f.edge('b_e', 'b_x', exit=(0.5, 0), entry=L); f.edge('b_e', 'b_y', exit=D, entry=L)
f.edge('b_x', 'b_c', exit=R, entry=(0.5, 0)); f.edge('b_y', 'b_c', exit=R, entry=D)
f.edge('b_c', 'b_t', 'choke', exit=R, entry=L, color='#b85450', width=3)
f.text('tb', 35, 575, 570, 35, 'Every route passes C → target; blocking it alone makes the target unreachable (proved).', size=10, align='left')
f.box('def1', 20, 635, 190, 150, 'Policy hotspot', 'edge attempted by a policy (occupancy > 0): behaviour only', 'eval')
f.box('def2', 225, 635, 190, 150, 'High-impact edge', 'removal lowers V or P(goal) but a bypass remains', 'data')
f.box('def3', 430, 635, 190, 150, 'Verified choke', 'removal alone makes the target unreachable within H (full-model proof)', 'choke')
register(f, 'Policy hotspot versus verified choke (conceptual example; no measured values)', 'make_figures.py fig09 (same content)')

# ============================================================ fig10 Demo3 structural findings (portrait)
f = Figure('fig10_demo3_structural_findings_p', 640, 880)
f.group('go', 20, 15, 600, 235, 'Demo3 dataset overview (H = 8, FULL)', 'data')
rows = [('In-scope pairs', '37'), ('Concluded', '37 / 37'), ('Goal already satisfied', '5'), ('Reachable and verified', '32'),
        ('With single-edge choke', '30'), ('Without single-edge choke', '2')]
for i, (k, v) in enumerate(rows):
    x, y = 35 + (i % 2) * 295, 55 + (i // 2) * 62
    f.box(f'o{i}', x, y, 195, 50, k, kind='white', tsize=10, bold=False)
    f.box(f'v{i}', x + 200, y, 75, 50, v, kind='data', tsize=11)
f.box('pr', 20, 275, 290, 140, 'Primary choke representative', 'RLN3.SVCB → Domain Admins, d* = 5\n30 distinct affected pairs\n60 choke–pair proof incidences', 'choke')
f.box('by', 330, 275, 290, 140, 'Bypass control representative', 'DUNG.USER → Domain Admins, d* = 2\nno single-edge choke\n1 minimal two-edge cut set', 'data')
f.box('pa', 20, 445, 290, 90, 'Action proof 1: CONTROL_GPO', 'GenericWrite: RLN3.GPO → GPO RLAD-DEMO3-KG-3X2', 'choke')
f.box('pb', 20, 555, 290, 80, 'Action proof 2: MODIFY_GPO', 'RestrictedGroups on the same GPO', 'choke')
f.box('rg', 330, 445, 290, 190, 'One remediation group', 'GPO B3B0094D-17ED-4377-\nB309-A8B709B0CB10\nchoke of 30 of 32 escalation pairs\nscope label: per-pair choke', 'choke')
f.edge('pr', 'pa', exit=(0.1, 1), entry=(0.1, 0)); f.edge('pr', 'pb', exit=(0, 0.8), entry=L, points=[(8, 387), (8, 595)])
f.edge('pa', 'rg', exit=R, entry=(0, 0.25)); f.edge('pb', 'rg', exit=R, entry=(0, 0.79))
f.box('rep', 20, 655, 600, 60, 'Representatives of every choke remediation group: 1 of 1 (0 not represented)', kind='result', tsize=11)
f.note('warn', 20, 735, 600, 130, 'Engineering Demo evidence (lab collection), not part of the registered 615 runs. The two deep-analysis jobs were '
       'created under the planner-v1 snapshot; planner v2 later selected the same two pairs with the same roles (no retraining). '
       'Each result applies to its entry → target pair only.', 'choke')
register(f, 'Demo3 structural findings: overview counts, representatives, two GPO action proofs and one remediation group', 'make_figures.py fig10 (same content)')

# ============================================================ fig11 physical architecture (new; roles only)
P = Figure('fig11_physical_architecture', 640, 900)
P.group('lab', 15, 10, 610, 330, 'Trust boundary 1: Controlled lab network (authorized collection)', 'data')
P.box('dc', 30, 45, 280, 70, 'Windows Server', 'Domain Controller · AD DS', 'data')
P.box('cl', 330, 45, 280, 70, 'Authorized domain-joined clients', 'Windows computers in the lab domain', 'data')
P.box('obj', 30, 127, 580, 38, 'Directory objects · group memberships · ACLs · GPOs · sessions', kind='white', tsize=10, bold=False)
# v3.5: SharpHound runs on a domain-joined Windows collection host (drawn as a solid box that contains SharpHound and the ZIP)
P.group('host', 30, 178, 580, 152, '', 'data', dashed=False)
P.text('hostt', 190, 182, 412, 22, 'Domain-joined Windows collection host', size=11, bold=True, align='right')
P.text('hosts', 190, 205, 412, 20, 'SharpHound runs under an authorized domain account', size=10, italic=True, align='right')
P.box('sh', 45, 228, 300, 90, 'SharpHound (collection layer)', 'queries the domain controller and the authorized domain-joined clients', 'data')
P.io('zip', 370, 242, 225, 62, 'SharpHound ZIP', 'snapshot export', 'data')
P.edge('dc', 'obj', exit=D, entry=(0.24, 0)); P.edge('cl', 'obj', exit=D, entry=(0.76, 0))
P.edge('obj', 'sh', 'query', exit=(0.155, 1), entry=(0.25, 0)); P.edge('sh', 'zip', exit=R, entry=L)
P.text('tb', 15, 344, 440, 42, 'Transfer boundary: the ZIP snapshot is uploaded to the analysis workstation. Data only; no action is run '
       'against the live domain.', size=10, italic=True, align='left')
P.group('off', 15, 390, 610, 388, 'Trust boundary 2: Analysis workstation (one host, offline)', 'rl')
P.box('fe', 430, 428, 180, 70, 'RL-ADPath frontend', 'upload, overview, results', 'rl')
P.box('be', 230, 428, 180, 70, 'FastAPI backend', 'datasets, jobs, supervision', 'rl')
P.box('wk', 30, 428, 180, 70, 'Analysis worker', 'isolated, supervised process', 'rl')
P.box('mdp', 30, 516, 280, 75, 'NetworkX graph', 'finite-horizon MDP, H = 8', 'rl')
P.box('mth', 330, 516, 280, 75, 'Policies and reference', 'Q-learning T2 · Dijkstra · Myopic Greedy · DP', 'eval')
P.box('ver', 30, 609, 580, 55, 'Structural overview and exact choke verifier', kind='choke', tsize=11)
P.db('ds', 30, 682, 280, 82, 'Result and evidence storage: datasets, SHA-256 digests, provenance', '', 'store')
P.io('ex', 330, 688, 280, 70, 'Export', 'JSON · CSV · Markdown; report evidence', 'result')
P.edge('zip', 'fe', 'upload', exit=D, entry=(0.38, 0))
P.edge('fe', 'be', exit=L, entry=R); P.edge('be', 'wk', exit=L, entry=R)
P.edge('wk', 'mdp', exit=D, entry=(0.32, 0)); P.edge('mdp', 'mth', exit=R, entry=L)
P.edge('mth', 'ver', exit=D, entry=(0.76, 0)); P.edge('ver', 'ds', exit=(0.24, 1), entry=U); P.edge('ds', 'ex', exit=R, entry=L)
P.box('adm', 15, 790, 610, 66, 'Administrator (manual, outside RL-ADPath)',
      'reviews remediation; manually changes ACL, group, GPO or session configuration; re-collects with SharpHound and re-uploads a new snapshot (dashed arrow back to the lab)', 'white')
P.edge('ex', 'adm', 'review', exit=D, entry=(0.77, 0), dashed=True)
P.edge('adm', 'dc', exit=L, entry=L, points=[(6, 823), (6, 80)], dashed=True)
P.box('lgs1', 20, 868, 12, 12, '', kind='white'); P.box('lgs2', 70, 868, 12, 12, '', kind='white')
P.edge('lgs1', 'lgs2', exit=R, entry=L)
P.text('lgt1', 90, 862, 170, 24, 'data flow', size=10, align='left')
P.box('lgd1', 300, 868, 12, 12, '', kind='white'); P.box('lgd2', 350, 868, 12, 12, '', kind='white')
P.edge('lgd1', 'lgd2', exit=R, entry=L, dashed=True)
P.text('lgt2', 370, 862, 260, 24, 'manual remediation / re-collection', size=10, align='left')
register(P, 'Physical deployment and data flow of RL-ADPath', 'roles stated in report §3.2.1 and Appendix A; no host names or addresses')

# ============================================================ overall architecture, three portrait panels (from make_overall_v4.py)
LANE = {'p1': 'rl', 'p2': 'data', 'p3': 'result', 'p4': 'eval', 'p5': 'choke', 'p6': 'store'}


def bx(fig, cid, x, y, w, h, title, body='', kind='data', **kw):
    fig.box(cid, x, y, w, h, title, body, kind, tsize=10, bsize=10, **kw)


# ---- panel (a): Phase 1 and Phase 2
A = Figure('arch_overall_panel_a', 700, 985)
A.group('L1', 10, 10, 680, 330, 'Phase 1 · Ingestion', 'rl', dashed=False)
A.io('zip', 25, 50, 205, 52, 'SharpHound ZIP', '(Demo upload)', 'rl')
A.io('ads', 250, 50, 205, 52, 'ADSynth V2', '(research graph)', 'rl')
bx(A, 'lim', 25, 122, 200, 40, 'Size and type limits', kind='rl'); bx(A, 'sha', 245, 122, 200, 40, 'SHA-256 dataset digest', kind='rl')
bx(A, 'parse', 465, 122, 210, 40, 'Parse collections', kind='rl')
A.edge('zip', 'lim', exit=D, entry=U); A.edge('ads', 'lim', exit=D, entry=(0.8, 0)); A.edge('lim', 'sha', exit=R, entry=L); A.edge('sha', 'parse', exit=R, entry=L)
A.group('fgrp', 25, 180, 650, 95, 'AD facts', 'rl')
for i, t in enumerate(['Principals', 'ACEs', 'Memberships', 'Sessions', 'SPNs', 'GPO links']):
    bx(A, f'f{i}', 33 + i * 106, 212, 100, 50, t, kind='rl')
A.edge('parse', 'fgrp', exit=D, entry=(0.88, 0))
bx(A, 'slice', 445, 290, 230, 42, 'Goal slice within H = 8', kind='rl')
A.text('mnote', 25, 290, 400, 42, 'MemberOf = supporting relation, never an RL action', size=10, italic=True, align='left')
A.edge('fgrp', 'slice', exit=(0.85, 1), entry=U)
A.group('L2', 10, 355, 680, 625, 'Phase 2 · Task Selection', 'data', dashed=False)
bx(A, 'scope', 25, 395, 650, 50, 'Scope', 'entries (User / Computer) × Domain Admins, same domain')
A.edge('slice', 'scope', 'AD facts', exit=D, entry=(0.8, 0), color='#9673a6', width=2)
bx(A, 'surv', 25, 462, 650, 48, 'Pair survey', 'BFS for a witness within H = 8')
A.edge('scope', 'surv', exit=D, entry=U)
for i, (cid, t, k) in enumerate([('s1', 'Goal already satisfied', 'store'), ('s2', 'No path within H', 'store'),
                                 ('s3', 'Inconclusive', 'eval'), ('s4', 'Reachable', 'result')]):
    bx(A, cid, 25 + i * 165, 527, 155, 48, t, kind=k)
    A.edge('surv', cid, exit=D, entry=U)
bx(A, 'sv', 25, 592, 650, 48, 'Structural verification per pair', 'witness edges + bypass witnesses')
A.edge('s4', 'sv', exit=D, entry=(0.9, 0))
bx(A, 'ov', 25, 657, 650, 48, 'Dataset overview', 'coverage · scoped chokes · affected pairs')
A.edge('sv', 'ov', exit=D, entry=U)
A.group('pgrp', 25, 722, 650, 132, 'Structural planner v2', 'data')
bx(A, 'r1', 35, 752, 150, 58, 'Primary choke representative', kind='choke'); bx(A, 'r2', 195, 752, 150, 58, 'Additional choke representatives', kind='choke')
bx(A, 'r3', 355, 752, 150, 58, 'Bypass control representative', kind='data'); bx(A, 'man', 515, 752, 150, 58, 'Manual choice (expert)', kind='white')
A.text('rank', 35, 815, 630, 34, 'Ranking: new groups · distinct pairs · techniques · branches · SHA-256 tie-break', size=10, italic=True, align='left')
A.edge('ov', 'pgrp', exit=D, entry=U)
bx(A, 'rej', 25, 872, 180, 70, 'Refused (HTTP 409)', 'no job created', kind='eval')
bx(A, 'gate', 225, 872, 230, 70, 'Resource gate', '≤ 2,000 states · ≤ 200 actions · ≤ 20 s · ≤ 512 MiB')
bx(A, 'queue', 475, 872, 200, 70, 'Deep-analysis queue', 'one pair at a time · cancel / resume')
A.edge('pgrp', 'gate', exit=(0.52, 1), entry=U); A.edge('gate', 'rej', 'exceeds', exit=L, entry=R, color='#d6b656')
A.edge('gate', 'queue', 'passes', exit=R, entry=L, color='#6c8ebf')
A.text('cont_a', 300, 948, 375, 26, 'Deep-analysis queue: task continues to panel (b)', size=10, bold=True, align='right', color='#6c8ebf')
register(A, '(a) ingestion and dataset-wide task selection', 'make_overall_v4.py lanes L1-L2 (same boxes, labels and arrows)')

# ---- panel (b): Phase 3
B = Figure('arch_overall_panel_b', 700, 905)
B.text('from_b', 340, 4, 340, 34, 'From panel (a): task from the deep-analysis queue', size=10, bold=True, align='right', color='#6c8ebf')
B.group('L3', 10, 40, 680, 855, 'Phase 3 · MDP and Policies', 'result', dashed=False)
B.group('mgrp', 25, 80, 650, 300, 'Finite-horizon MDP (same for every method)', 'result')
B.edge('from_b', 'mgrp', exit=D, entry=(0.78, 0), color='#6c8ebf', width=2)
bx(B, 'st', 40, 115, 300, 55, 'State', '(x, F, δ), steps left', kind='result'); bx(B, 'mask', 360, 115, 300, 55, 'Action mask', 'preconditions only', kind='result')
bx(B, 'o1', 40, 195, 200, 58, 'Success', 'p_s = 1 − p_f − p_d', kind='white'); bx(B, 'o2', 250, 195, 200, 58, 'Failure', 'p_f', kind='white')
bx(B, 'o3', 460, 195, 200, 58, 'Detection', 'p_d (ends)', kind='white')
B.edge('st', 'o1', exit=D, entry=U); B.edge('st', 'o2', exit=D, entry=U); B.edge('mask', 'o3', exit=D, entry=U)
B.text('pd', 40, 260, 620, 26, 'p_f, p_d ~ U(0, 0.2) per edge', size=10, italic=True, align='left')
bx(B, 'rw', 40, 295, 300, 70, 'Reward C5', '−1 / +100 / −50', kind='result'); bx(B, 'hz', 360, 295, 300, 70, 'Horizon H = 8', 'STOP allowed', kind='result')
B.group('agrp', 25, 405, 650, 285, 'Four methods', 'result')
bx(B, 'q1', 40, 440, 620, 40, 'Tabular Q-learning T2 (200,000 episodes)', kind='result')
bx(B, 'q2', 40, 495, 300, 55, 'Phase 1', '0.5/√n · 1–50,000', kind='white'); bx(B, 'q3', 360, 495, 300, 55, 'Phase 2', '0.1/√n · 50,001–200,000', kind='white')
B.edge('q1', 'q2', exit=(0.25, 1), entry=U); B.edge('q2', 'q3', exit=R, entry=L)
bx(B, 'dij', 40, 565, 300, 55, 'Dijkstra', 'fixed fewest-hop plan', kind='result'); bx(B, 'myo', 360, 565, 300, 55, 'Myopic Greedy', 'one-step expected reward', kind='result')
bx(B, 'dp', 40, 630, 620, 50, 'Exact DP', 'optimum of the same model', kind='store')
B.edge('mgrp', 'agrp', exit=D, entry=U)
bx(B, 'ev', 25, 725, 650, 60, 'Exact policy evaluator', 'V(s₀) · P(goal) · P(detected) · E[actions]', kind='result')
B.edge('agrp', 'ev', 'four policies', exit=D, entry=U)
bx(B, 'inv', 25, 800, 400, 40, 'Invariant: every policy ≤ DP', kind='white')
B.edge('ev', 'inv', exit=(0.3, 1), entry=U)
B.text('wk', 25, 850, 400, 30, 'isolated, supervised job worker', size=10, italic=True, align='left')
B.text('cont_b', 440, 800, 240, 80, 'Exact policy evaluator: occupancy and the same environment continue to panel (c)', size=10, bold=True, align='right', color='#b85450')
register(B, '(b) finite-horizon MDP, T2 and the comparison methods', 'make_overall_v4.py lane L3 (same boxes, labels and arrows)')

# ---- panel (c): Phases 4, 5 and 6 (left gutter carries the two arrows from panel (b))
C = Figure('arch_overall_panel_c', 700, 985)
C.text('from_c', 10, 4, 680, 44, 'From panel (b): exact policy evaluator → occupancy (yellow arrow, Phase 4) and the same environment (red arrow, Phase 5)',
       size=10, bold=True, align='left', color='#b85450')
C.group('L4', 30, 56, 320, 290, 'Phase 4 · Hotspots and Remediation', 'eval', dashed=False)
bx(C, 'occ', 42, 96, 296, 56, 'Policy occupancy', 'exact attempt probability per edge', kind='eval')
C.edge('from_c', 'occ', exit=(0.02, 1), entry=L, points=[(24, 124)], color='#d6b656', width=2)
bx(C, 'hot', 42, 166, 140, 62, 'Policy hotspots', '(candidates only)', kind='eval')
bx(C, 'rem', 198, 166, 140, 62, 'Top-3 remediation', 'set per method', kind='eval')
C.edge('occ', 'hot', exit=D, entry=U); C.edge('occ', 'rem', exit=D, entry=U)
bx(C, 'dv', 198, 242, 67, 40, 'ΔV', kind='white'); bx(C, 'dg', 271, 242, 67, 40, 'ΔP(goal)', kind='white')
bx(C, 'byp', 198, 292, 140, 44, 'Bypass witness', kind='white')
C.edge('rem', 'dv', exit=D, entry=U); C.edge('rem', 'dg', exit=D, entry=U)
C.text('hn', 42, 242, 150, 80, 'hotspot ≠ choke; proposals, not proofs', size=10, italic=True, align='left')
C.group('L5', 30, 358, 320, 622, 'Phase 5 · Exact Choke Verification', 'choke', dashed=False)
bx(C, 'cand', 42, 398, 296, 62, 'Candidates', 'every action edge (not STOP, not MemberOf)', kind='choke')
C.edge('from_c', 'cand', exit=(0.005, 1), entry=L, points=[(13, 429)], color='#b85450', width=2)
bx(C, 'blk', 42, 472, 296, 55, 'Block one edge', 'on a fresh copy of the model', kind='choke')
C.diamond('reach', 90, 540, 200, 100, 'Goal reachable\nwithin H = 8?')
bx(C, 'yes1', 36, 662, 150, 66, 'High-impact edge', 'ΔV or ΔP(goal) > 0', kind='data')
bx(C, 'yes2', 36, 745, 150, 58, 'No effect', '(bypass exists)', kind='white')
bx(C, 'proof', 194, 662, 150, 66, 'Full-model proof', 'fixed point / exact BFS', kind='choke')
bx(C, 'vch', 194, 745, 150, 58, 'Verified single-edge choke', kind='choke')
C.edge('cand', 'blk', exit=D, entry=U); C.edge('blk', 'reach', exit=D, entry=U)
C.edge('reach', 'yes1', 'yes', exit=L, entry=U, color='#6c8ebf'); C.edge('reach', 'proof', 'no', exit=R, entry=U, color='#b85450')
C.edge('yes1', 'yes2', exit=D, entry=U); C.edge('proof', 'vch', exit=D, entry=U)
bx(C, 'cut', 42, 820, 296, 66, 'Minimal two-edge cut sets', 'when no single edge cuts (minimal ≠ minimum)', kind='choke')
C.edge('yes2', 'cut', exit=D, entry=(0.25, 0))
bx(C, 'inc', 42, 900, 296, 62, 'Inconclusive (budget)', 'never reported as a choke', kind='eval')
C.group('L6', 368, 56, 322, 924, 'Phase 6 · Results', 'store', dashed=False)
C.db('store', 385, 96, 290, 76, 'Result store: result record + SHA-256 digest', '', 'store')
C.edge('rem', 'store', 'proposals', exit=R, entry=(0, 0.3), points=[(356, 197), (356, 119)], color='#666666')
C.edge('vch', 'store', 'verdicts', exit=R, entry=(0, 0.7), points=[(361, 774), (361, 149)], color='#666666')
C.group('tabs', 378, 190, 302, 282, 'Web interface (result view)', 'store')
for i, t in enumerate(['Overview', 'Task graph', 'Learning process', 'Choke points', 'Four-method comparison', 'Risk matrix',
                       'Remediation', 'Evidence']):
    bx(C, f't{i}', 386 + (i % 2) * 147, 223 + (i // 2) * 60, 140, 52, t, kind='white')
C.edge('store', 'tabs', exit=D, entry=U)
bx(C, 'scopew', 378, 488, 302, 70, 'Header: entry · target · role · coverage', '“applies to this pair only”', kind='store')
bx(C, 'pages', 378, 574, 302, 80, 'Research Results ·', 'Model Development History (integrity-checked)', kind='store')
C.io('exp', 396, 670, 266, 66, 'Export', 'JSON · CSV · Markdown', 'store')
bx(C, 'adm', 384, 762, 290, 95, 'Administrator remediation', 'and re-collection (manual, outside RL-ADPath)', kind='white')
C.edge('tabs', 'scopew', exit=D, entry=U); C.edge('scopew', 'pages', exit=D, entry=U); C.edge('pages', 'exp', exit=D, entry=U)
C.edge('exp', 'adm', exit=D, entry=U, dashed=True)
register(C, '(c) policy hotspots, exact choke verification and result delivery', 'make_overall_v4.py lanes L4-L6 (same boxes, labels and arrows)')


# ------------------------------------------------------------ write
report = {}
for fig in FIGS:
    target = HERE if fig.name == 'fig11_physical_architecture' else OUT
    (target / f'{fig.name}.drawio').write_text(fig.xml(), encoding='utf8')
    report[fig.name] = {**META[fig.name], **fig.stats(), 'overlaps': fig.overlaps(), 'width': fig.width, 'height': fig.height,
                        'bodyPtAtTextWidth': round(13.5 * 0.75 * 601.7 / fig.width, 2), 'maxCanvasHeight': round(850 * fig.width / 601.7)}
(OUT / 'FIGURES_PORTRAIT.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf8')
for k, v in report.items():
    flag = '' if v['height'] <= v['maxCanvasHeight'] else ' HEIGHT-LIMITED'
    print(k, v['width'], 'x', v['height'], f"{v['bodyPtAtTextWidth']} pt{flag}", 'overlaps', v['overlaps'], 'overflow', v['overflow'])

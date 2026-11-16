"""Detailed overall architecture of RL-ADPath (draw.io XML), one short label per box.
Output: RL_ADPath_Overall_Architecture_v4.drawio (same folder). Run: python make_overall_v4.py"""
from html import escape
from pathlib import Path

cells, edges = [], []
LANES = [  # id, title, x, width, fill, stroke, lane background
    ('L1', 'Phase 1 · Ingestion', 10, 250, '#e1d5e7', '#9673a6', '#fbf7fc'),
    ('L2', 'Phase 2 · Task Selection', 280, 330, '#dae8fc', '#6c8ebf', '#f5f9fe'),
    ('L3', 'Phase 3 · MDP and Policies', 630, 330, '#d5e8d4', '#82b366', '#f6fbf5'),
    ('L4', 'Phase 4 · Hotspots and Remediation', 980, 300, '#fff2cc', '#d6b656', '#fffcf2'),
    ('L5', 'Phase 5 · Exact Choke Verification', 980, 300, '#f8cecc', '#b85450', '#fef7f7'),
    ('L6', 'Phase 6 · Results', 1300, 250, '#f5f5f5', '#666666', '#fcfcfc'),
]
H = 920
lane_style = {}
for lid, title, x, w, fill, stroke, bg in LANES:
    y, h = (10, 330) if lid == 'L4' else (360, 570) if lid == 'L5' else (10, H)
    cells.append(f'<mxCell id="{lid}" value="{escape(title)}" style="swimlane;collapsible=0;startSize=34;rounded=1;arcSize=2;'
                 f'fillColor={fill};strokeColor={stroke};swimlaneFillColor={bg};fontStyle=1;fontSize=14;html=1;" vertex="1" parent="1">'
                 f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    lane_style[lid] = (fill, stroke)

SHAPES = {'box': 'rounded=1;', 'io': 'shape=parallelogram;perimeter=parallelogramPerimeter;size=0.1;',
          'db': 'shape=cylinder3;boundedLbl=1;size=8;', 'dia': 'rhombus;', 'note': 'text;fontColor=#555555;fontStyle=2;align=left;verticalAlign=middle;',
          'group': 'rounded=1;dashed=1;fillColor=none;verticalAlign=top;fontStyle=1;'}


def box(cid, lane, x, y, w, h, text, kind='box', fill=None, stroke=None, size=11, bold_first=True):
    lf, ls = lane_style[lane]
    lines = text.split('\n')
    if bold_first and kind not in ('note', 'group'):
        lines[0] = f'<b>{lines[0]}</b>'
    label = escape('<br>'.join(lines))
    style = SHAPES[kind] + ('' if kind in ('note', 'group') else f'fillColor={fill or lf};') + \
        ('strokeColor=none;' if kind == 'note' else f'strokeColor={stroke or ls};') + f'whiteSpace=wrap;html=1;fontSize={size};'
    cells.append(f'<mxCell id="{cid}" value="{label}" style="{style}" vertex="1" parent="{lane}">'
                 f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')


def arrow(s, t, label='', color='#5f6b7a', dashed=False, width=1.5, exit=None, entry=None):
    style = (f'edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endSize=6;fontSize=10;labelBackgroundColor=#FFFFFF;'
             f'strokeColor={color};strokeWidth={width};' + ('dashed=1;' if dashed else ''))
    if exit:
        style += f'exitX={exit[0]};exitY={exit[1]};exitDx=0;exitDy=0;'
    if entry:
        style += f'entryX={entry[0]};entryY={entry[1]};entryDx=0;entryDy=0;'
    edges.append(f'<mxCell id="e{len(edges)}" value="{escape(label)}" style="{style}" edge="1" parent="1" source="{s}" target="{t}">'
                 f'<mxGeometry relative="1" as="geometry"/></mxCell>')


DOWN, UP, RIGHT, LEFT = (0.5, 1), (0.5, 0), (1, 0.5), (0, 0.5)

# ---------------- Phase 1: ingestion
box('zip', 'L1', 10, 50, 110, 50, 'SharpHound ZIP\n(Demo upload)', 'io')
box('ads', 'L1', 130, 50, 110, 50, 'ADSynth V2\n(research graph)', 'io')
box('lim', 'L1', 20, 125, 210, 34, 'Size and type limits')
box('sha', 'L1', 20, 175, 210, 34, 'SHA-256 dataset digest')
box('parse', 'L1', 20, 225, 210, 34, 'Parse collections')
box('fgrp', 'L1', 15, 280, 220, 250, 'AD facts', 'group')
for i, (cid, t) in enumerate([('f1', 'Principals'), ('f2', 'ACEs'), ('f3', 'Memberships'), ('f4', 'Sessions'),
                              ('f5', 'SPNs'), ('f6', 'GPO links')]):
    box(cid, 'L1', 25 + (i % 2) * 105, 310 + (i // 2) * 70, 95, 50, t, size=11)
box('slice', 'L1', 20, 560, 210, 40, 'Goal slice\nwithin H = 8')
box('mnote', 'L1', 20, 615, 210, 40, 'MemberOf = supporting relation,\nnever an RL action', 'note')
arrow('zip', 'lim', exit=DOWN, entry=UP); arrow('ads', 'lim', exit=DOWN, entry=UP)
arrow('lim', 'sha', exit=DOWN, entry=UP); arrow('sha', 'parse', exit=DOWN, entry=UP)
arrow('parse', 'fgrp', exit=DOWN, entry=UP); arrow('fgrp', 'slice', exit=DOWN, entry=UP)

# ---------------- Phase 2: task selection
box('scope', 'L2', 15, 50, 300, 50, 'Scope\nentries (User / Computer) × Domain Admins, same domain')
box('surv', 'L2', 15, 120, 300, 40, 'Pair survey\nBFS for a witness within H = 8')
for i, (cid, t, f) in enumerate([('s1', 'Goal already\nsatisfied', '#f5f5f5'), ('s2', 'No path\nwithin H', '#f5f5f5'),
                                 ('s3', 'Inconclusive', '#fff2cc'), ('s4', 'Reachable', '#d5e8d4')]):
    box(cid, 'L2', 15 + i * 76, 180, 70, 46, t, fill=f, size=10)
box('sv', 'L2', 15, 250, 300, 40, 'Structural verification per pair\nwitness edges + bypass witnesses')
box('ov', 'L2', 15, 310, 300, 50, 'Dataset overview\ncoverage · scoped chokes · affected pairs')
box('pgrp', 'L2', 10, 380, 310, 205, 'Structural planner v2', 'group')
box('r1', 'L2', 20, 410, 140, 50, 'Primary choke\nrepresentative', fill='#f8cecc', stroke='#b85450')
box('r2', 'L2', 170, 410, 140, 50, 'Additional choke\nrepresentatives', fill='#f8cecc', stroke='#b85450')
box('r3', 'L2', 20, 475, 140, 50, 'Bypass control\nrepresentative')
box('man', 'L2', 170, 475, 140, 50, 'Manual choice\n(expert)', fill='#ffffff')
box('rank', 'L2', 20, 535, 290, 40, 'Ranking: new groups · distinct pairs ·\ntechniques · branches · SHA-256 tie-break', 'note')
box('gate', 'L2', 60, 610, 210, 64, 'Resource gate\n≤ 2,000 states · ≤ 200 actions\n≤ 20 s · ≤ 512 MiB')
box('rej', 'L2', 60, 700, 210, 40, 'Refused (HTTP 409)\nno job created', fill='#fff2cc', stroke='#d6b656')
box('queue', 'L2', 60, 770, 210, 50, 'Deep-analysis queue\none pair at a time · cancel / resume')
arrow('slice', 'scope', 'AD facts', color='#9673a6', width=2, exit=RIGHT, entry=LEFT)
arrow('scope', 'surv', exit=DOWN, entry=UP)
for s in ('s1', 's2', 's3', 's4'):
    arrow('surv', s, exit=DOWN, entry=UP)
arrow('s4', 'sv', exit=DOWN, entry=(0.9, 0))
arrow('sv', 'ov', exit=DOWN, entry=UP)
arrow('ov', 'pgrp', exit=DOWN, entry=UP)
arrow('pgrp', 'gate', exit=DOWN, entry=UP)
arrow('gate', 'rej', 'exceeds', color='#d6b656', exit=DOWN, entry=UP)
arrow('gate', 'queue', 'passes', color='#6c8ebf', exit=(1, 0.5), entry=(1, 0.5))

# ---------------- Phase 3: MDP and policies
box('mgrp', 'L3', 10, 45, 310, 260, 'Finite-horizon MDP (same for every method)', 'group')
box('st', 'L3', 20, 75, 140, 50, 'State\n(x, F, δ), steps left')
box('mask', 'L3', 170, 75, 140, 50, 'Action mask\npreconditions only')
box('o1', 'L3', 20, 145, 90, 50, 'Success\np_s = 1 − p_f − p_d', fill='#ffffff', size=10)
box('o2', 'L3', 120, 145, 90, 50, 'Failure\np_f', fill='#ffffff', size=10)
box('o3', 'L3', 220, 145, 90, 50, 'Detection\np_d (ends)', fill='#ffffff', size=10)
box('pd', 'L3', 20, 205, 290, 30, 'p_f, p_d ~ U(0, 0.2) per edge', 'note')
box('rw', 'L3', 20, 240, 140, 50, 'Reward C5\n−1 / +100 / −50')
box('hz', 'L3', 170, 240, 140, 50, 'Horizon H = 8\nSTOP allowed')
box('agrp', 'L3', 10, 325, 310, 300, 'Four methods', 'group')
box('q1', 'L3', 20, 355, 290, 34, 'Tabular Q-learning T2 (200,000 episodes)')
box('q2', 'L3', 20, 400, 140, 50, 'Phase 1\n0.5/√n · 1–50,000', fill='#ffffff', size=10)
box('q3', 'L3', 170, 400, 140, 50, 'Phase 2\n0.1/√n · 50,001–200,000', fill='#ffffff', size=10)
box('dij', 'L3', 20, 465, 140, 50, 'Dijkstra\nfixed fewest-hop plan')
box('myo', 'L3', 170, 465, 140, 50, 'Myopic Greedy\none-step expected reward')
box('dp', 'L3', 20, 530, 290, 50, 'Exact DP\noptimum of the same model', fill='#f5f5f5', stroke='#666666')
box('ev', 'L3', 20, 650, 290, 64, 'Exact policy evaluator\nV(s₀) · P(goal) · P(detected) · E[actions]')
box('inv', 'L3', 20, 730, 290, 34, 'Invariant: every policy ≤ DP', fill='#ffffff')
box('wk', 'L3', 20, 780, 290, 30, 'isolated, supervised job worker', 'note')
arrow('queue', 'mgrp', 'task', color='#6c8ebf', width=2, exit=RIGHT, entry=LEFT)
arrow('st', 'o1', exit=DOWN, entry=UP); arrow('st', 'o2', exit=DOWN, entry=UP); arrow('mask', 'o3', exit=DOWN, entry=UP)
arrow('mgrp', 'agrp', exit=DOWN, entry=UP)
arrow('q1', 'q2', exit=(0.25, 1), entry=UP); arrow('q2', 'q3', exit=RIGHT, entry=LEFT)
arrow('agrp', 'ev', 'four policies', exit=DOWN, entry=UP)
arrow('ev', 'inv', exit=DOWN, entry=UP)

# ---------------- Phase 4: hotspots and remediation
box('occ', 'L4', 15, 45, 270, 46, 'Policy occupancy\nexact attempt probability per edge')
box('hot', 'L4', 15, 115, 125, 56, 'Policy hotspots\n(candidates only)', fill='#ffe6cc', stroke='#d79b00')
box('rem', 'L4', 160, 115, 125, 56, 'Top-3 remediation\nset per method')
box('dv', 'L4', 160, 190, 60, 40, 'ΔV', fill='#ffffff', size=10)
box('dg', 'L4', 225, 190, 60, 40, 'ΔP(goal)', fill='#ffffff', size=10)
box('byp', 'L4', 160, 245, 125, 40, 'Bypass witness', fill='#ffffff', size=10)
box('hn', 'L4', 15, 190, 130, 60, 'hotspot ≠ choke;\nproposals, not proofs', 'note')
arrow('ev', 'occ', 'occupancy', color='#d6b656', width=2, exit=RIGHT, entry=LEFT)
arrow('occ', 'hot', exit=DOWN, entry=UP); arrow('occ', 'rem', exit=DOWN, entry=UP)
arrow('rem', 'dv', exit=DOWN, entry=UP); arrow('rem', 'dg', exit=DOWN, entry=UP)

# ---------------- Phase 5: choke verification
box('cand', 'L5', 15, 45, 270, 46, 'Candidates\nevery action edge (not STOP, not MemberOf)')
box('blk', 'L5', 15, 110, 270, 40, 'Block one edge\non a fresh copy of the model')
box('reach', 'L5', 60, 170, 180, 90, 'Goal reachable\nwithin H = 8?', 'dia', bold_first=False)
box('yes1', 'L5', 15, 290, 125, 50, 'High-impact edge\nΔV or ΔP(goal) > 0', fill='#dae8fc', stroke='#6c8ebf', size=10)
box('yes2', 'L5', 15, 355, 125, 40, 'No effect\n(bypass exists)', fill='#ffffff', size=10)
box('proof', 'L5', 160, 290, 125, 50, 'Full-model proof\nfixed point / exact BFS', size=10)
box('vch', 'L5', 160, 355, 125, 50, 'Verified\nsingle-edge choke', fill='#f8cecc', stroke='#b85450')
box('cut', 'L5', 15, 440, 270, 50, 'Minimal two-edge cut sets\nwhen no single edge cuts (minimal ≠ minimum)')
box('inc', 'L5', 15, 515, 270, 40, 'Inconclusive (budget)\nnever reported as a choke', fill='#fff2cc', stroke='#d6b656')
arrow('ev', 'cand', 'same environment', color='#b85450', width=2, exit=(1, 0.8), entry=LEFT)
arrow('cand', 'blk', exit=DOWN, entry=UP); arrow('blk', 'reach', exit=DOWN, entry=UP)
arrow('reach', 'yes1', 'yes', color='#6c8ebf', exit=(0, 0.5), entry=UP)
arrow('yes1', 'yes2', exit=DOWN, entry=UP)
arrow('reach', 'proof', 'no', color='#b85450', exit=(1, 0.5), entry=UP)
arrow('proof', 'vch', exit=DOWN, entry=UP)
arrow('yes2', 'cut', exit=DOWN, entry=(0.25, 0))

# ---------------- Phase 6: results
box('store', 'L6', 25, 50, 200, 70, 'Result store\nresult record + SHA-256 digest', 'db')
box('tabs', 'L6', 10, 145, 230, 250, 'Web interface (result view)', 'group')
for i, t in enumerate(['Overview', 'Task graph', 'Learning process', 'Choke points', 'Four-method comparison', 'Risk matrix',
                       'Remediation', 'Evidence']):
    box(f't{i}', 'L6', 20 + (i % 2) * 110, 175 + (i // 2) * 52, 100, 42, t, fill='#ffffff', size=10)
box('scopew', 'L6', 10, 410, 230, 46, 'Header: entry · target · role · coverage\n“applies to this pair only”', size=10)
box('pages', 'L6', 10, 475, 230, 60, 'Research Results ·\nModel Development History\n(integrity-checked)', size=10)
box('exp', 'L6', 25, 555, 200, 50, 'Export\nJSON · CSV · Markdown', 'io')
box('adm', 'L6', 25, 640, 200, 80, 'Administrator remediation\nand re-collection\n(manual, outside RL-ADPath)', fill='#ffffff')
arrow('rem', 'store', 'proposals', color='#666666', exit=RIGHT, entry=(0, 0.3))
arrow('vch', 'store', 'verdicts', color='#666666', exit=RIGHT, entry=(0, 0.7))
arrow('store', 'tabs', exit=DOWN, entry=UP)
arrow('tabs', 'scopew', exit=DOWN, entry=UP)
arrow('scopew', 'pages', exit=DOWN, entry=UP)
arrow('pages', 'exp', exit=DOWN, entry=UP)
arrow('exp', 'adm', dashed=True, exit=DOWN, entry=UP)

xml = ('<mxfile host="app.diagrams.net"><diagram id="rladpath-architecture-v4" name="RL-ADPath architecture (detailed)">'
       '<mxGraphModel dx="1570" dy="1040" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
       f'pageScale="1" pageWidth="1570" pageHeight="{H + 30}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
       + ''.join(cells) + ''.join(edges) + '</root></mxGraphModel></diagram></mxfile>')
out = Path(__file__).with_name('RL_ADPath_Overall_Architecture_v4.drawio')
out.write_text(xml, encoding='utf8')
print(out, len(xml), 'cells', len(cells), 'edges', len(edges))

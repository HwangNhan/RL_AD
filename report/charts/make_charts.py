"""Numerical report charts generated from the pinned evidence files (no hand-entered number).

Inputs are read only if their SHA-256 matches the pin (same pins as the T2 research view). Each chart is written as a
vector SVG (real <text>, Times New Roman) with its data table (CSV); PNG previews are rendered by export_png.py.
Run from A1: python report/charts/make_charts.py
"""
import csv
import hashlib
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape

T2_DIR = 'report/RL_ADPath_Evidence_Package_v3/outputs/review3/v4_t2_registered_tasks_20261114'
PINS = {f'{T2_DIR}/SUMMARY.json': '6491b04d6b84123c3bbefbb0bb8eba88a70422924b33607dff9bcaa515f44f8d',
        f'{T2_DIR}/SEED_VARIANCE.json': '02a852110deb1fd3a96818aec41cf90eb0fcf3bb96100f48a59c33a0f0f4c1f7',
        f'{T2_DIR}/T2_TASKS.csv': 'a7399a350120e0bd41dedabc1cab1a212cddde6610fa6419ede9a9cb85b77e67'}
OUT = Path('report/charts/output')
OUT.mkdir(parents=True, exist_ok=True)
# validated categorical palette (dataviz reference instance, light mode), fixed slot order
C5, T2, DIJ, TG, DP = '#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4'
INK, INK2, GRID, FONT = '#0b0b0b', '#52514e', '#e4e3df', 'Times New Roman'
PROFILES = ['ACL_PROFILE', 'KERBEROS_PROFILE', 'GPO_PROFILE', 'MIXED_PROFILE', 'FULL_PROFILE']
NAME = {p: p.replace('_PROFILE', '') for p in PROFILES}
NAME['FULL_PROFILE'] = 'FULL (n = 1)'

# grayscale / black-and-white safety: every series after the first carries a hand-drawn hatch (plain lines and circles,
# no <pattern> or clipPath, so Word renders it); the hatch follows the series, like its colour
HATCH = {C5: 'none', T2: 'diag', DIJ: 'back', TG: 'dots', DP: 'cross'}


def hatch(x, y, w, h, kind, step=6):
    if kind == 'none' or w <= 0 or h <= 0:
        return ''
    out = []
    if kind in ('diag', 'cross'):
        c = -h
        while c < w:
            t0, t1 = max(0.0, -c), min(h, w - c)
            if t1 > t0:
                out.append(f'<line x1="{x + c + t0:.1f}" y1="{y + h - t0:.1f}" x2="{x + c + t1:.1f}" y2="{y + h - t1:.1f}"/>')
            c += step
    if kind in ('back', 'cross'):
        c = -h
        while c < w:
            t0, t1 = max(0.0, -c), min(h, w - c)
            if t1 > t0:
                out.append(f'<line x1="{x + c + t0:.1f}" y1="{y + t0:.1f}" x2="{x + c + t1:.1f}" y2="{y + t1:.1f}"/>')
            c += step
    if kind == 'dots':
        yy = y + 3
        while yy < y + h - 1:
            xx = x + 3
            while xx < x + w - 1:
                out.append(f'<circle cx="{xx:.1f}" cy="{yy:.1f}" r="1.2" fill="#ffffff" stroke="none"/>')
                xx += step
            yy += step
    return f'<g stroke="#ffffff" stroke-width="1.3" opacity="0.95">{"".join(out)}</g>'


data = {}
for rel, pin in PINS.items():
    raw = Path(rel).read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != pin:
        raise SystemExit(f'SHA mismatch: {rel}')
    data[rel] = raw
summary = json.loads(data[f'{T2_DIR}/SUMMARY.json'])
seeds = json.loads(data[f'{T2_DIR}/SEED_VARIANCE.json'])
tasks = list(csv.DictReader(io.StringIO(data[f'{T2_DIR}/T2_TASKS.csv'].decode('utf8'))))
pp = summary['per_profile']
TOL = 1e-9


def equal_dp(rows, key):
    return sum(abs(float(r[key]) - float(r['dp'])) <= TOL for r in rows)


def by_profile(p):
    return [r for r in tasks if r['profile'] == p]


# ------------------------------------------------------------------ tiny SVG bar-chart writer
W, H = 640, 380
ML, MR, MT, MB = 64, 16, 56, 70


def fmt(v, d):
    return f'{v:,.{d}f}'


def bar_chart(name, title, ylabel, groups, series, values, ymax, ticks, digits=2, note='', labels=False):
    """groups: x categories; series: [(label, color)]; values[g][s]."""
    pw, ph = W - ML - MR, H - MT - MB
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
           f'<text x="{ML}" y="22" font-size="15" font-weight="bold" fill="{INK}">{escape(title)}</text>']
    # legend (always present for >= 2 series), one row under the title
    lx = ML
    for label, color in series:
        out.append(f'<rect x="{lx}" y="31" width="14" height="14" rx="2" fill="{color}"/>' + hatch(lx, 31, 14, 14, HATCH.get(color, 'none'), 5))
        out.append(f'<text x="{lx + 19}" y="42.5" font-size="13" fill="{INK2}">{escape(label)}</text>')
        lx += 26 + 7 * len(label)
    for t in ticks:
        y = MT + ph - ph * t / ymax
        out.append(f'<line x1="{ML}" y1="{y:.1f}" x2="{W - MR}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{ML - 6}" y="{y + 4:.1f}" font-size="13" text-anchor="end" fill="{INK2}">{fmt(t, 0 if t == int(t) else 1)}</text>')
    out.append(f'<text transform="translate(16,{MT + ph / 2}) rotate(-90)" font-size="13" text-anchor="middle" fill="{INK2}">{escape(ylabel)}</text>')
    gw = pw / len(groups)
    n = len(series)
    bw = min(26, (gw - 16 - 2 * (n - 1)) / n)
    for gi, g in enumerate(groups):
        x0 = ML + gi * gw + (gw - (n * bw + (n - 1) * 2)) / 2
        for si, (label, color) in enumerate(series):
            v = values[gi][si]
            h = ph * v / ymax
            x = x0 + si * (bw + 2)
            y = MT + ph - h
            r = min(4, h / 2, bw / 2)
            # rounded data end, square at the baseline
            out.append(f'<path d="M{x:.1f},{MT + ph:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} H{x + bw - r:.1f} '
                       f'Q{x + bw:.1f},{y:.1f} {x + bw:.1f},{y + r:.1f} V{MT + ph:.1f} Z" fill="{color}"><title>{escape(g)} · {escape(label)}: '
                       f'{fmt(v, digits)}</title></path>' + hatch(x, y, bw, h, HATCH.get(color, 'none')))
            if labels:
                out.append(f'<text x="{x + bw / 2:.1f}" y="{y - 4:.1f}" font-size="12.5" text-anchor="middle" fill="{INK2}">{fmt(v, digits)}</text>')
        out.append(f'<text x="{ML + gi * gw + gw / 2:.1f}" y="{MT + ph + 18}" font-size="13" text-anchor="middle" fill="{INK}">{escape(g)}</text>')
    out.append(f'<line x1="{ML}" y1="{MT + ph}" x2="{W - MR}" y2="{MT + ph}" stroke="{INK2}" stroke-width="1"/>')
    if note:
        out.append(f'<text x="{ML}" y="{H - 14}" font-size="12.5" font-style="italic" fill="{INK2}">{escape(note)}</text>')
    out.append('</svg>')
    (OUT / f'{name}.svg').write_text('\n'.join(out), encoding='utf8')
    with open(OUT / f'{name}.csv', 'w', newline='', encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(['group'] + [s[0] for s in series])
        for g, row in zip(groups, values):
            w.writerow([g] + [repr(v) for v in row])


def stacked_h(name, title, groups, parts, values, note=''):
    """Horizontal 100% bars: parts=[(label,color)], values[g][p] counts."""
    lm, pw = 120, W - 120 - 30
    rowh, top = 34, 64
    h = top + rowh * len(groups) + 50
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" font-family="{FONT}">',
           f'<rect width="{W}" height="{h}" fill="#ffffff"/>',
           f'<text x="{lm}" y="22" font-size="15" font-weight="bold" fill="{INK}">{escape(title)}</text>']
    lx = lm
    for label, color in parts:
        out.append(f'<rect x="{lx}" y="31" width="14" height="14" rx="2" fill="{color}"/>' + hatch(lx, 31, 14, 14, HATCH.get(color, 'none'), 5))
        out.append(f'<text x="{lx + 19}" y="42.5" font-size="13" fill="{INK2}">{escape(label)}</text>')
        lx += 26 + 7 * len(label)
    for gi, g in enumerate(groups):
        y = top + gi * rowh
        tot = sum(values[gi])
        x = lm
        out.append(f'<text x="{lm - 8}" y="{y + 17}" font-size="13" text-anchor="end" fill="{INK}">{escape(g)} (n={tot})</text>')
        for pi, (label, color) in enumerate(parts):
            v = values[gi][pi]
            if not v:
                continue
            wdt = pw * v / tot
            out.append(f'<rect x="{x:.1f}" y="{y + 4}" width="{max(0, wdt - 2):.1f}" height="20" rx="3" fill="{color}"><title>{escape(g)} · '
                       f'{escape(label)}: {v}</title></rect>' + hatch(x, y + 4, max(0, wdt - 2), 20, HATCH.get(color, 'none')))
            if wdt > 26:
                ink = '#ffffff' if color in (C5,) else INK
                out.append(f'<rect x="{x + wdt / 2 - 12:.1f}" y="{y + 6}" width="22" height="16" rx="3" fill="#ffffff" opacity="0.9"/>'
                           f'<text x="{x + wdt / 2 - 1:.1f}" y="{y + 18.5}" font-size="12.5" text-anchor="middle" fill="{INK}">{v}</text>')
            x += wdt
    if note:
        out.append(f'<text x="{lm}" y="{h - 14}" font-size="12.5" font-style="italic" fill="{INK2}">{escape(note)}</text>')
    out.append('</svg>')
    (OUT / f'{name}.svg').write_text('\n'.join(out), encoding='utf8')
    with open(OUT / f'{name}.csv', 'w', newline='', encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(['group'] + [p[0] for p in parts])
        for g, row in zip(groups, values):
            w.writerow([g] + row)


groups = [NAME[p] for p in PROFILES]
groups_all = groups + ['All 41']
# 1. expected return by profile, five methods (C5 and T2 on the same 615 identities)
bar_chart('chart01_expected_return_by_profile', 'Mean expected return by profile', 'expected return (reward units)', groups,
          [('C5', C5), ('T2', T2), ('Dijkstra', DIJ), ('Topology Greedy (historical)', TG), ('DP', DP)],
          [[pp[p]['C5'], pp[p]['T2'], pp[p]['Dijkstra'], pp[p]['TopoGreedy'], pp[p]['DP']] for p in PROFILES], 80, [0, 20, 40, 60, 80],
          note='Task means over 3 manifests × 5 seeds. FULL: n = 1, descriptive only.')
# 2. DP gap
gap = [[pp[p]['DP'] - pp[p]['C5'], pp[p]['DP_minus_T2']] for p in PROFILES]
t2v, c5v, dpv = ([float(r[k]) for r in tasks] for k in ('t2', 'c5', 'dp'))
gap.append([sum(d - c for d, c in zip(dpv, c5v)) / len(tasks), sum(d - t for d, t in zip(dpv, t2v)) / len(tasks)])
bar_chart('chart02_dp_gap', 'Mean DP gap (DP − policy), lower is better', 'DP − policy', groups_all, [('C5', C5), ('T2', T2)], gap, 2.5,
          [0, 0.5, 1, 1.5, 2, 2.5], digits=3, labels=True, note='Same task, manifest, reward and horizon for every method.')
# 3. seed variability
sd = [[seeds[p]['c5_mean_sd'], seeds[p]['t2_mean_sd']] for p in PROFILES] + [[seeds['ALL']['c5_mean_sd'], seeds['ALL']['t2_mean_sd']]]
bar_chart('chart03_seed_variability', 'Mean standard deviation across the 5 seeds', 'mean seed SD', groups_all, [('C5', C5), ('T2', T2)], sd, 2.5,
          [0, 0.5, 1, 1.5, 2, 2.5], digits=3, labels=True, note=f'Per task × manifest cell; {seeds["ALL"]["cells"]} cells in total.')
# 4. tasks equal to DP
eq = [[equal_dp(by_profile(p), 'c5'), equal_dp(by_profile(p), 't2')] for p in PROFILES] + [[equal_dp(tasks, 'c5'), equal_dp(tasks, 't2')]]
bar_chart('chart04_tasks_equal_to_dp', 'Tasks whose mean equals DP (tolerance 1e-9)', 'number of tasks', groups_all, [('C5', C5), ('T2', T2)], eq,
          20, [0, 5, 10, 15, 20], digits=0, labels=True, note='Profiles have 10 tasks each; FULL has 1; all profiles together 41.')
# 5. T2 vs C5 win / draw / loss
wdl = [list(pp[p]['wdl_vs_C5']) for p in PROFILES]
wdl.append([sum(x[i] for x in wdl) for i in range(3)])
stacked_h('chart05_t2_vs_c5_wdl', 'T2 versus C5, task level (win / draw / loss)', groups_all,
          [('T2 higher', T2), ('equal', '#c9c8c2'), ('C5 higher', C5)], wdl,
          note='Task means of the 15 paired runs; equality tolerance 1e-9.')
manifest = {'inputs': [{'path': rel, 'sha256': pin} for rel, pin in PINS.items()],
            'charts': sorted(p.name for p in OUT.glob('chart*.svg')),
            'checkpointCurves': 'not generated: the supplementary learning-reproduction data are not in A1 '
                                '(outputs/review3/rl_goal_a_v4_learning_repro_v1 holds only scripts after the 2026-11-14 cleanup)'}
(OUT / 'CHARTS_MANIFEST.json').write_text(json.dumps(manifest, indent=1), encoding='utf8')
print(json.dumps({'dp_gap_all': gap[-1], 'seed_sd_all': sd[-1], 'equal_dp_all': eq[-1], 'wdl_all': wdl[-1]}))

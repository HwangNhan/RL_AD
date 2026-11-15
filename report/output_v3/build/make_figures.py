"""Generate report figures as SVG and PNG (PyMuPDF). Data are copied from the locked evidence cited in the captions."""
import csv
import json
import os
import shutil
import sys

import pymupdf

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'figures')
A1 = r'C:\Users\NguyenNhan\Desktop\A1'
os.makedirs(OUT, exist_ok=True)

INK = '#1f2933'
MUTED = '#5f6b7a'
GRID = '#d9dee5'
C = {'q': '#1f6fb2', 'dp': '#2e8b57', 'dij': '#d9822b', 'grd': '#8e5bb5', 'myo': '#8e5bb5', 'red': '#c0392b',
     'ACL_PROFILE': '#1f6fb2', 'KERBEROS_PROFILE': '#d9822b', 'GPO_PROFILE': '#2e8b57', 'MIXED_PROFILE': '#c0392b',
     'FULL_PROFILE': '#8e5bb5'}
FONT = 'font-family="Helvetica, Arial, sans-serif"'


def esc(t):
    return str(t).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def rich(t, size):
    """Escape a label and turn `_{..}` into a real subscript (tspan with dy; MuPDF ignores baseline-shift)."""
    import re
    out, sh = [], round(size * 0.3, 1)
    for i, part in enumerate(re.split(r'_\{([^}]*)\}', str(t))):
        if i % 2:
            out.append(f'<tspan dy="{sh}" font-size="{round(size * 0.72, 1)}">{esc(part)}</tspan><tspan dy="-{sh}"> </tspan>')
        elif part:
            out.append(esc(part))
    return ''.join(out)


def _width(t, size, weight='normal'):
    """Approximate rendered width (Helvetica) of a label; subscripts count at 72 %."""
    import re
    narrow = set("ijlt.,:;|!()[]{} '")
    w = 0.0
    for i, part in enumerate(re.split(r'_\{([^}]*)\}', str(t))):
        f = 0.72 if i % 2 else 1.0
        for ch in part:
            w += f * size * (0.28 if ch in narrow else 0.62 if ch.isupper() or ch.isdigit() else 0.52)
    return w * (1.06 if weight == 'bold' else 1.0)


def text(x, y, t, size=12, anchor='start', weight='normal', fill=INK, rot=None, style='normal'):
    if '_{' in str(t) and anchor != 'start' and rot is None:   # MuPDF misplaces dy-tspans in centred text
        x = x - _width(t, size, weight) / (2 if anchor == 'middle' else 1)
        anchor = 'start'
    tr = f' transform="rotate({rot} {x} {y})"' if rot is not None else ''
    return (f'<text x="{x}" y="{y}" {FONT} font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" '
            f'font-style="{style}" fill="{fill}"{tr}>{rich(t, size)}</text>')


def box(x, y, w, h, lines, fill='#eef3f8', stroke='#1f6fb2', size=11, bold_first=True, rx=6, nbold=1, dash=False, style='normal'):
    d = ' stroke-dasharray="6,4"' if dash else ''
    s = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"{d}/>']
    n = len(lines)
    lh = size + 3
    y0 = y + h / 2 - (n - 1) * lh / 2 + size / 3
    for i, ln in enumerate(lines):
        s.append(text(x + w / 2, y0 + i * lh, ln, size, 'middle', 'bold' if (i < nbold and bold_first) else 'normal', style=style))
    return ''.join(s)


def _head(x1, y1, x2, y2, color):
    import math
    ang = math.atan2(y2 - y1, x2 - x1)
    L, W = 10, 4.5
    bx, by = x2 - L * math.cos(ang), y2 - L * math.sin(ang)
    px, py = -math.sin(ang) * W, math.cos(ang) * W
    return f'<polygon points="{x2:.1f},{y2:.1f} {bx + px:.1f},{by + py:.1f} {bx - px:.1f},{by - py:.1f}" fill="{color}"/>'


def arrow(x1, y1, x2, y2, color=MUTED, label=None, dash=False, lsize=10, loff=(0, -5)):
    import math
    d = ' stroke-dasharray="5,4"' if dash else ''
    ang = math.atan2(y2 - y1, x2 - x1)
    ex, ey = x2 - 8 * math.cos(ang), y2 - 8 * math.sin(ang)
    s = f'<line x1="{x1}" y1="{y1}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{color}" stroke-width="1.6"{d}/>' + _head(x1, y1, x2, y2, color)
    if label:
        s += text((x1 + x2) / 2 + loff[0], (y1 + y2) / 2 + loff[1], label, lsize, 'middle', fill=color)
    return s


def elbow(points, color=MUTED):
    pts = ' '.join(f'{x},{y}' for x, y in points[:-1])
    (xa, ya), (xb, yb) = points[-2], points[-1]
    import math
    ang = math.atan2(yb - ya, xb - xa)
    ex, ey = xb - 8 * math.cos(ang), yb - 8 * math.sin(ang)
    return (f'<polyline points="{pts} {ex:.1f},{ey:.1f}" fill="none" stroke="{color}" stroke-width="1.6"/>' + _head(xa, ya, xb, yb, color))


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<defs><marker id="ah" markerWidth="9" markerHeight="7" refX="8" refY="3.5" orient="auto">'
            f'<polygon points="0 0, 9 3.5, 0 7" fill="{MUTED}"/></marker></defs>'
            f'<rect width="{w}" height="{h}" fill="white"/>{body}</svg>')


def _dash_segments(pts, on, off):
    import math
    out, draw, left = [], True, on
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        pos = 0.0
        while L > 0 and pos < L - 1e-9:
            step = min(left, L - pos)
            if draw:
                a, b = pos / L, (pos + step) / L
                out.append((x1 + (x2 - x1) * a, y1 + (y2 - y1) * a, x1 + (x2 - x1) * b, y1 + (y2 - y1) * b))
            pos += step
            left -= step
            if left <= 1e-9:
                draw = not draw
                left = on if draw else off
    return out


def undash(svgtext):
    """MuPDF ignores stroke-dasharray: replace dashed line/path/polyline/rect elements by explicit segments."""
    import re

    def attr(el, k):
        m = re.search(k + r'="([^"]*)"', el)
        return m.group(1) if m else None

    def repl(m):
        el = m.group(0)
        on, off = (float(v) for v in attr(el, 'stroke-dasharray').split(','))
        tag = el[1:el.index(' ')]
        if tag == 'line':
            pts = [(float(attr(el, 'x1')), float(attr(el, 'y1'))), (float(attr(el, 'x2')), float(attr(el, 'y2')))]
        elif tag == 'polyline':
            pts = [tuple(map(float, q.split(','))) for q in attr(el, 'points').split()]
        elif tag == 'path':
            pts = [tuple(map(float, q.split(','))) for q in re.findall(r'[-\d.]+,[-\d.]+', attr(el, 'd'))]
        elif tag == 'rect':
            x, y, w, h = (float(attr(el, k)) for k in ('x', 'y', 'width', 'height'))
            pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
            fill = attr(el, 'fill') or 'none'
            el_fill = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{attr(el, "rx") or 0}" fill="{fill}"/>' if fill != 'none' else ''
        else:
            return el
        col, wd = attr(el, 'stroke'), attr(el, 'stroke-width') or '1'
        segs = ''.join(f'<line x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}" stroke="{col}" stroke-width="{wd}"/>'
                       for a, b, c, d in _dash_segments(pts, on, off))
        return (el_fill if tag == 'rect' else '') + segs
    return re.sub(r'<(line|polyline|path|rect)\b[^>]*stroke-dasharray="[^"]*"[^>]*/>', repl, svgtext)


def save(name, content):
    p = os.path.join(OUT, name + '.svg')
    open(p, 'w', encoding='utf8').write(undash(content))
    doc = pymupdf.open(p)
    pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2.5, 2.5))
    pix.save(os.path.join(OUT, name + '.png'))
    print(name, pix.width, pix.height)


# ---------- Figure 3.1 pipeline ----------
def fig3_1():
    b = []
    steps = [('SharpHound ZIP', 'intake and digests'), ('AD facts', 'principals, ACEs,', 'sessions, GPO links'),
             ('Pair survey', 'BFS within H = 8'), ('Task selection', 'Automatic or Manual'),
             ('Resource gate', '≤ 2,000 states, ≤ 200 actions,', '≤ 20 s, ≤ 512 MiB')]
    x = 20
    for i, st in enumerate(steps):
        b.append(box(x, 30, 150, 70, list(st), size=12 if i < 4 else 11))
        if i < len(steps) - 1:
            b.append(arrow(x + 150, 65, x + 172, 65))
        x += 172
    b.append(arrow(20 + 4 * 172 + 75, 100, 20 + 4 * 172 + 75, 135))
    b.append(box(560, 135, 330, 70, ['Task environment (MDP)', 'goal slice, profile mask, action universe;',
                                     'p_{f}, p_{d} ~ U(0, 0.2); H = 8; reward C5 Frozen'], fill='#fff4e6', stroke='#d9822b', size=12))
    b.append(arrow(560, 170, 470, 170))
    b.append(box(140, 135, 330, 70, ['Four methods, exact evaluation', 'Q-learning (T2 or C5) | Dijkstra fixed plan',
                                     'Myopic Greedy | exact DP optimum'], fill='#eaf6ee', stroke='#2e8b57', size=12))
    b.append(arrow(305, 205, 305, 240))
    b.append(box(140, 240, 330, 70, ['Policy hotspots and remediation sets', 'top-3 edges by policy occupancy;',
                                     'exact ΔV, ΔP(goal), bypass witness'], size=12))
    b.append(arrow(725, 205, 725, 240, label='every action edge', loff=(62, 4)))
    b.append(box(560, 240, 330, 70, ['Verified choke analysis', 'each edge removed alone from the original model;',
                                     'full-model proof; minimal cut sets'], fill='#fdecea', stroke='#c0392b', size=12))
    b.append(arrow(725, 310, 725, 345))
    b.append(elbow([(305, 310), (305, 372), (560, 372)]))
    b.append(box(560, 345, 330, 55, ['Result, task graph, exports', 'contract fields, Q SHA, provenance'], size=12))
    b.append(text(20, 420, 'The scientific study (C5/615) and the development rounds use the same environment, reward and exact', 11, fill=MUTED))
    b.append(text(20, 435, 'evaluator, without the upload and selection steps.', 11, fill=MUTED))
    save('fig3_1_pipeline', svg(910, 445, ''.join(b)))


# ---------- Figure 3.2 transition ----------
def fig3_2():
    b = [box(30, 150, 200, 80, ['State s = (x, F, δ)', 'x: privileges, remaining steps h', 'F: failed actions, δ = 0'], size=12)]
    b.append(box(330, 60, 200, 60, ['choose real action a', 'a ∈ A_{real}(s)'], fill='#fff4e6', stroke='#d9822b', size=12))
    b.append(box(330, 270, 200, 55, ['choose STOP', 'reward 0, episode ends'], fill='#f2f2f2', stroke=MUTED, size=12))
    b.append(arrow(230, 175, 330, 95))
    b.append(arrow(230, 205, 330, 295))
    outs = [('Success (p_{s} = 1 − p_{f} − p_{d})', 'x ← succ_{a}(x), one step used', 'reward −1 (+99 if the goal is reached)', '#eaf6ee', '#2e8b57', 10),
            ('Failure (p_{f})', 'x unchanged, one step used, F ← F ∪ {a}', 'reward −1, episode continues', '#eef3f8', '#1f6fb2', 120),
            ('Detection (p_{d})', 'terminal, δ = 1', 'reward −51', '#fdecea', '#c0392b', 230)]
    for t, l2, l3, f, s_, y in outs:
        b.append(box(640, y, 270, 75, [t, l2, l3], fill=f, stroke=s_, size=12))
        b.append(arrow(530, 90, 640, y + 37))
    b.append(text(30, 380, 'Other terminations: goal reached, horizon H = 8 exhausted, no legal real action (dead end).', 12, fill=MUTED))
    save('fig3_2_transition', svg(930, 395, ''.join(b)))


# ---------- Figure: attack-graph semantics (Demo1, real relations from the export) ----------
def node(x, y, label, kind, sub=None, above=False):
    col = {'user': '#1f6fb2', 'group': '#d9a400', 'computer': '#2e8b57', 'target': '#c0392b'}[kind]
    if kind == 'computer':
        shape = f'<rect x="{x - 11}" y="{y - 11}" width="22" height="22" rx="3" fill="{col}"/>'
    elif kind == 'target':
        shape = f'<polygon points="{x},{y - 14} {x + 14},{y} {x},{y + 14} {x - 14},{y}" fill="{col}"/>'
    elif kind == 'group':
        shape = f'<circle cx="{x}" cy="{y}" r="12" fill="{col}"/>'
    else:
        shape = f'<circle cx="{x}" cy="{y}" r="12" fill="{col}"/>'
    if above:
        s = shape + text(x, y - 32, label, 11, 'middle', 'bold') + (text(x, y - 19, sub, 10, 'middle', fill=MUTED) if sub else '')
        return s
    s = shape + text(x, y + 28, label, 11, 'middle', 'bold')
    if sub:
        s += text(x, y + 42, sub, 10, 'middle', fill=MUTED)
    return s


def edge(p1, p2, label, kind='action', color=None, width=1.8, loff=(0, -6), r=16):
    import math
    (x1, y1), (x2, y2) = p1, p2
    ang = math.atan2(y2 - y1, x2 - x1)
    xa, ya = x1 + r * math.cos(ang), y1 + r * math.sin(ang)
    xb, yb = x2 - r * math.cos(ang), y2 - r * math.sin(ang)
    col = color or (MUTED if kind == 'member' else INK)
    d = ' stroke-dasharray="6,4"' if kind == 'member' else ''
    ex, ey = xb - 8 * math.cos(ang), yb - 8 * math.sin(ang)
    s = (f'<path d="M{xa:.1f},{ya:.1f} L{ex:.1f},{ey:.1f}" fill="none" stroke="{col}" stroke-width="{width}"{d}/>'
         + _head(xa, ya, xb, yb, col))
    if label:
        mx, my = (xa + xb) / 2 + loff[0], (ya + yb) / 2 + loff[1]
        s += (f'<rect x="{mx - len(label) * 3.1 - 3:.1f}" y="{my - 10:.1f}" width="{len(label) * 6.2 + 6:.1f}" height="13" fill="white"/>'
              + text(mx, my, label, 10, 'middle', fill=col, style='italic' if kind == 'member' else 'normal'))
    return s


DEMO1 = {'ENTRY': (70, 150), 'SVC': (230, 70), 'W01': (230, 230), 'W02': (400, 70), 'WIN01': (400, 230),
         'OPS': (560, 230), 'WIN02': (560, 70), 'DA': (720, 70), 'DAG': (870, 70)}
DEMO1_LABEL = {'ENTRY': ('RLD1.ENTRY', 'user (entry)', 'user'), 'SVC': ('RLD1.SVC', 'user', 'user'),
               'W01': ('GG_RLD1_W01_ADM', 'group', 'group'), 'W02': ('GG_RLD1_W02_ADM', 'group', 'group'),
               'WIN01': ('RLAD-WIN01', 'computer', 'computer'), 'WIN02': ('RLAD-WIN02', 'computer', 'computer'),
               'OPS': ('RLD1.OPS', 'user', 'user'), 'DA': ('RLD1.DA', 'user', 'user'), 'DAG': ('Domain Admins', 'target group', 'target')}
DEMO1_EDGES = [('ENTRY', 'SVC', 'GenericAll', 'action'), ('SVC', 'W02', 'MemberOf', 'member'), ('W02', 'WIN02', 'AdminTo', 'action'),
               ('WIN02', 'DA', 'HasSession', 'action'), ('DA', 'DAG', 'MemberOf', 'member'), ('ENTRY', 'W01', 'MemberOf', 'member'),
               ('W01', 'WIN01', 'AdminTo', 'action'), ('WIN01', 'OPS', 'HasSession', 'action'), ('OPS', 'W02', 'MemberOf', 'member')]


def demo1_graph(dx, dy, scale=1.0, styles=None, blocked=None, show_labels=True):
    """styles: edge index -> (color, width). blocked: edge index drawn crossed out."""
    styles, b = styles or {}, []
    P = {k: (dx + x * scale, dy + y * scale) for k, (x, y) in DEMO1.items()}
    for i, (s_, t, lab, kind) in enumerate(DEMO1_EDGES):
        col, wd = styles.get(i, (None, 1.8))
        b.append(edge(P[s_], P[t], lab if show_labels else None, kind, col, wd))
        if blocked is not None and i == blocked:
            mx, my = (P[s_][0] + P[t][0]) / 2, (P[s_][1] + P[t][1]) / 2 + 9
            b.append(f'<line x1="{mx - 9}" y1="{my - 9}" x2="{mx + 9}" y2="{my + 9}" stroke="{C["red"]}" stroke-width="3.2"/>'
                     f'<line x1="{mx - 9}" y1="{my + 9}" x2="{mx + 9}" y2="{my - 9}" stroke="{C["red"]}" stroke-width="3.2"/>')
    for k, (lab, sub, kind) in DEMO1_LABEL.items():
        b.append(node(*P[k], lab, kind, sub, above=DEMO1[k][1] < 100))
    return ''.join(b)


def fig_attack_graph():
    b = [demo1_graph(20, 40)]
    leg = [('#1f6fb2', 'user'), ('#d9a400', 'group'), ('#2e8b57', 'computer'), ('#c0392b', 'target group (Domain Admins)')]
    x = 40
    for col, lab in leg:
        b.append(f'<circle cx="{x}" cy="355" r="7" fill="{col}"/>' + text(x + 12, 359, lab, 11))
        x += 85 if len(lab) < 10 else 230
    b.append(f'<line x1="{x}" y1="355" x2="{x + 30}" y2="355" stroke="{INK}" stroke-width="1.8"/>' + text(x + 36, 359, 'modeled action (RL action)', 11))
    x += 210
    b.append(f'<path d="M{x},355 L{x + 30},355" fill="none" stroke="{MUTED}" stroke-width="1.8" stroke-dasharray="6,4"/>'
             + text(x + 36, 359, 'MemberOf (supporting relation, never an action)', 11))
    save('fig3_0_attack_graph', svg(1000 + 120, 380, ''.join(b)))


def fig_counterfactual():
    """Demo1 verification results (Table 55): original task, the verified AdminTo choke, and the most-used hotspot edge."""
    red, blue, grn = C['red'], C['q'], C['dp']
    primary = {0: (blue, 3.2), 1: (blue, 3.2), 2: (blue, 3.2), 3: (blue, 3.2), 4: (blue, 3.2)}
    bypass_ok = {5: (grn, 3.2), 6: (grn, 3.2), 7: (grn, 3.2), 8: (grn, 3.2), 2: (grn, 3.2), 3: (grn, 3.2), 4: (grn, 3.2)}
    panels = [('A. Original task: Goal A reachable (d* = 3), P*(goal) = 0.7160', primary, None,
               'primary route (blue); a bypass through RLAD-WIN01 and RLD1.OPS also exists'),
              ('B. Block AdminTo GG_RLD1_W02_ADM → RLAD-WIN02 alone (fresh copy of the model)', {}, 2,
               'unreachable within H = 8, full-model fixed-point proof → verified choke; ΔP(goal) = 0.7160, ΔV = 56.4938'),
              ('C. Block GenericAll RLD1.ENTRY → RLD1.SVC alone (policy hotspot, occupancy 1.0)', bypass_ok, 0,
               'still reachable through the replayed bypass (green), d* 3 → 4 → high-impact edge, not a choke; ΔP(goal) = 0.2127')]
    b, y = [], 10
    for title, st, blk, note in panels:
        b.append(text(20, y + 18, title, 13, weight='bold'))
        b.append(demo1_graph(30, y + 30, 0.92, st, blk))
        b.append(text(20, y + 305, note, 12, fill=MUTED))
        y += 325
    save('fig5_6_counterfactual', svg(1000, y + 5, ''.join(b)))


# ---------- line/bar chart helpers ----------
def axes(x0, y0, w, h, xmin, xmax, ymin, ymax, xticks, yticks, xlab, ylab, logx=False, xfmt=str, yfmt=str):
    import math
    def X(v):
        if logx:
            return x0 + (math.log10(v) - math.log10(xmin)) / (math.log10(xmax) - math.log10(xmin)) * w
        return x0 + (v - xmin) / (xmax - xmin) * w

    def Y(v):
        return y0 + h - (v - ymin) / (ymax - ymin) * h
    b = []
    for t in yticks:
        b.append(f'<line x1="{x0}" y1="{Y(t)}" x2="{x0 + w}" y2="{Y(t)}" stroke="{GRID}" stroke-width="1"/>')
        b.append(text(x0 - 6, Y(t) + 4, yfmt(t), 11, 'end', fill=MUTED))
    for t in xticks:
        b.append(f'<line x1="{X(t)}" y1="{y0 + h}" x2="{X(t)}" y2="{y0 + h + 5}" stroke="{MUTED}"/>')
        b.append(text(X(t), y0 + h + 18, xfmt(t), 11, 'middle', fill=MUTED))
    b.append(f'<line x1="{x0}" y1="{y0 + h}" x2="{x0 + w}" y2="{y0 + h}" stroke="{INK}"/>')
    b.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y0 + h}" stroke="{INK}"/>')
    b.append(text(x0 + w / 2, y0 + h + 38, xlab, 12, 'middle'))
    b.append(text(x0 - 48, y0 + h / 2, ylab, 12, 'middle', rot=-90))
    return b, X, Y


def legend(x, y, items, size=11):
    b = []
    for i, (lab, col, kind) in enumerate(items):
        yy = y + i * 18
        if kind == 'line':
            b.append(f'<line x1="{x}" y1="{yy}" x2="{x + 22}" y2="{yy}" stroke="{col}" stroke-width="2.5"/>')
        elif kind == 'dash':
            b.append(f'<line x1="{x}" y1="{yy}" x2="{x + 22}" y2="{yy}" stroke="{col}" stroke-width="2" stroke-dasharray="5,3"/>')
        else:
            b.append(f'<rect x="{x}" y="{yy - 7}" width="14" height="12" fill="{col}"/>')
        b.append(text(x + 28, yy + 4, lab, size))
    return b


# ---------- Figure 3.3 schedules ----------
def fig3_3():
    """Body figure: C5 and T2 only. (a) coefficient c(e) over the training episodes; (b) step size c/√n."""
    import math
    b, X, Y = axes(70, 40, 330, 250, 0, 200000, 0, 0.6, [0, 50000, 100000, 150000, 200000], [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
                   'training episode k', 'coefficient c(k)', xfmt=lambda v: f'{v:,}', yfmt=lambda v: f'{v:g}')
    b.append(text(70, 25, '(a) Coefficient of the step size', 13, weight='bold'))
    b.append(f'<polyline points="{X(0)},{Y(0.5) - 2} {X(50000)},{Y(0.5) - 2}" fill="none" stroke="{C["dij"]}" stroke-width="4"/>')
    b.append(f'<polyline points="{X(0)},{Y(0.5) + 2} {X(50000)},{Y(0.5) + 2} {X(50000)},{Y(0.1)} {X(200000)},{Y(0.1)}" fill="none" '
             f'stroke="{C["q"]}" stroke-width="2.6"/>')
    b.append(f'<line x1="{X(50000)}" y1="40" x2="{X(50000)}" y2="290" stroke="{INK}" stroke-dasharray="3,3"/>')
    b.append(text(X(50000) + 5, 55, 'phase boundary, k = 50,000', 11, fill=MUTED))
    b += legend(200, 130, [('C5: c = 0.5, episodes 1–50,000', C['dij'], 'line'),
                           ('T2 Staged: 0.5 then 0.1, episodes 1–200,000', C['q'], 'line')], 11)
    b2, X2, Y2 = axes(520, 40, 330, 250, 1, 1e5, -3.6, -0.2, [1, 10, 100, 1000, 10000, 100000],
                      [-3.5, -3, -2.5, -2, -1.5, -1, -0.5], 'update count n of a pair (log scale)', 'log₁₀ α_{n}', logx=True,
                      xfmt=lambda v: {1: '1', 10: '10', 100: '10²', 1000: '10³', 10000: '10⁴', 100000: '10⁵'}[v], yfmt=lambda v: f'{v:g}'.replace('-', '−'))
    b += b2
    b.append(text(520, 25, '(b) Step size α_{n} = c / √n', 13, weight='bold'))
    ns = [10 ** (i / 20) for i in range(0, 101)]
    for c, col in ((0.5, C['dij']), (0.1, C['q'])):
        pts = ' '.join(f'{X2(n):.1f},{Y2(math.log10(c / math.sqrt(n))):.1f}' for n in ns)
        b.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.4"/>')
    b += legend(560, 255, [('c = 0.5 (C5; T2 phase 1)', C['dij'], 'line'), ('c = 0.1 (T2 phase 2)', C['q'], 'line')], 11)
    b.append(text(70, 350, 'Q, the update counts n, ε and the random-number streams are not reset at the phase boundary.', 12, fill=MUTED))
    save('fig3_3_schedules', svg(900, 365, ''.join(b)))


def figB_schedules():
    """Appendix figure: development history (C5, K1, K4-B, T2 phases)."""
    import math
    b, X, Y = axes(80, 30, 560, 300, 1, 1e5, -3.6, -0.2, [1, 10, 100, 1000, 10000, 100000],
                   [-3.5, -3, -2.5, -2, -1.5, -1, -0.5], 'update count n of a (state, action) pair (log scale)',
                   'log₁₀ α_{n}', logx=True,
                   xfmt=lambda v: {1: '1', 10: '10', 100: '10²', 1000: '10³', 10000: '10⁴', 100000: '10⁵'}[v],
                   yfmt=lambda v: f'{v:g}'.replace('-', '−'))
    ns = [10 ** (i / 20) for i in range(0, 101)]

    def path(f, col, dash=False):
        pts = ' '.join(f'{X(n):.1f},{Y(math.log10(f(n))):.1f}' for n in ns)
        d = ' stroke-dasharray="6,4"' if dash else ''
        return f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.4"{d}/>'
    b.append(path(lambda n: 0.5 / math.sqrt(n), C['dij']))
    b.append(path(lambda n: 0.1 / math.sqrt(n), C['q']))
    b.append(path(lambda n: (0.1 + 0.4 / (1 + n / 500)) / math.sqrt(n), C['grd'], True))
    b += legend(95, 255, [('C5; T2 phase 1 (episodes 1–50,000): 0.5/√n', C['dij'], 'line'),
                          ('K1; T2 phase 2 (episodes 50,001–200,000): 0.1/√n', C['q'], 'line'),
                          ('K4-B: (0.1 + 0.4/(1 + n/500))/√n', C['grd'], 'line')], 11)
    save('figB_schedules_full', svg(700, 390, ''.join(b)))


# ---------- Figure 3.4 classification ----------
def fig3_4():
    b = [box(330, 15, 260, 50, ['Eligible candidate edge e', 'from the task action registry'])]
    b.append(arrow(460, 65, 460, 95))
    b.append(box(300, 95, 320, 55, ['Remove e alone from a fresh copy', 'of the original environment (H = 8)'], fill='#fff4e6', stroke='#d9822b'))
    b.append(arrow(460, 150, 460, 180))
    b.append(box(330, 180, 260, 50, ['Goal A reachable within H?', 'bounded shortest distance'], fill='#f7f7f7', stroke=MUTED))
    b.append(arrow(330, 205, 220, 255, label='no', loff=(-10, -4)))
    b.append(arrow(590, 205, 700, 255, label='yes', loff=(10, -4)))
    b.append(box(60, 255, 320, 60, ['Full-model proof', 'least fixed point; bounded BFS if needed'], fill='#fdecea', stroke='#c0392b'))
    b.append(box(540, 255, 320, 60, ['Replay bypass witness on the full model', 'then exact DP: ΔV, ΔP(goal), d*'], fill='#eef3f8'))
    b.append(arrow(220, 315, 220, 350))
    b.append(box(60, 350, 320, 50, ['Verified structural action choke', 'unreachable within H = 8, proven'], fill='#f9d6d2', stroke='#c0392b'))
    b.append(arrow(700, 315, 700, 350))
    b.append(box(540, 350, 320, 76, ['ΔV > ε or ΔP(goal) > ε or d* increases', '→ high-impact remediation edge',
                                     'else occupancy > 0 → policy hotspot only', 'else no measured effect'], fill='#eaf6ee', stroke='#2e8b57', size=11))
    b.append(text(460, 455, 'Any proof that cannot be completed (state limit, timeout, slice/full-model disagreement, non-finite value)', 11, 'middle', fill=MUTED))
    b.append(text(460, 470, 'is inconclusive and is never reported as a choke. STOP and MemberOf are never candidates.', 11, 'middle', fill=MUTED))
    save('fig3_4_classification', svg(920, 480, ''.join(b)))


# ---------- Overall architecture (one layout -> SVG/PNG and an editable .drawio file) ----------
WARN, PURP, BLUE, GREEN, ORANGE, RED, GREY = (('#fff2cc', '#d6b656'), ('#e1d5e7', '#9673a6'), ('#dae8fc', '#6c8ebf'),
                                               ('#d5e8d4', '#82b366'), ('#ffe6cc', '#d79b00'), ('#f8cecc', '#b85450'),
                                               ('#f5f5f5', '#666666'))
ARCH_PHASES = [  # id, x, y, w, h, header lines, (fill, stroke), pale fill
    ('p1', 10, 10, 185, 690, ['Phase 1', 'Ingestion'], PURP, '#fbf7fc'),
    ('p2', 225, 10, 175, 690, ['Phase 2', 'Task Selection'], BLUE, '#f5f9fe'),
    ('p3', 430, 10, 240, 690, ['Phase 3', 'Policy Evaluation'], GREEN, '#f6fbf5'),
    ('p4', 740, 10, 280, 290, ['Phase 4', 'Hotspots and Remediation Sets'], WARN, '#fffcf2'),
    ('p5', 740, 320, 280, 380, ['Phase 5', 'Exact Choke Verification'], RED, '#fef7f7'),
    ('p6', 1050, 10, 180, 690, ['Phase 6', 'Results'], GREY, '#fcfcfc')]
ARCH_NODES = [  # id, parent, shape, x, y, w, h, lines, n bold lines, colors, font size, extra
    ('in1', 'p1', 'para', 18, 68, 82, 64, ['SharpHound', 'ZIP', '(Demo)'], 2, PURP, 12, {}),
    ('in2', 'p1', 'para', 105, 68, 82, 64, ['ADSynth', 'graph', '(research)'], 2, PURP, 12, {}),
    ('intake', 'p1', 'rect', 20, 165, 165, 75, ['Dataset Intake', 'and Validation', 'limits, SHA-256 digests'], 2, PURP, 12, {}),
    ('facts', 'p1', 'rect', 20, 275, 165, 85, ['AD Fact', 'Extraction', 'principals, ACEs,', 'sessions, SPN, GPOs'], 2, PURP, 12, {}),
    ('memnote', 'p1', 'text', 20, 375, 165, 40, ['MemberOf: supporting relation,', 'never an RL action'], 0, None, 11, {'italic': 1}),
    ('survey', 'p2', 'rect', 232, 68, 161, 75, ['Pair Survey', 'BFS within H = 8', 'topology only'], 1, BLUE, 12, {}),
    ('sel', 'p2', 'rect', 232, 175, 161, 95, ['Automatic Task', 'Selector', 'or Manual choice;', 'reads no Q or DP result'], 2, BLUE, 12, {}),
    ('gate', 'p2', 'rect', 232, 305, 161, 95, ['Resource Gate', '≤ 2,000 states', '≤ 200 actions', '≤ 20 s, ≤ 512 MiB'], 1, BLUE, 12, {}),
    ('rej', 'p2', 'rect', 247, 440, 131, 50, ['Task refused', '(HTTP 409, no job)'], 1, WARN, 11, {}),
    ('env', 'p3', 'rect', 440, 68, 220, 95, ['Finite-Horizon MDP', 'Environment', 'H = 8; p_{f}, p_{d} ~ U(0, 0.2)',
                                             'reward −1 / +100 / −50'], 2, GREEN, 12, {}),
    ('grp', 'p3', 'group', 440, 190, 220, 268, ['Four methods (same environment)'], 1, GREEN, 11, {}),
    ('q', 'p3', 'rect', 452, 220, 196, 52, ['Tabular Q-learning', 'T2 (Demo) · C5 (615 study)'], 1, GREEN, 12, {}),
    ('dij', 'p3', 'rect', 452, 282, 196, 50, ['Dijkstra Baseline', 'fixed fewest-hop plan'], 1, GREEN, 12, {}),
    ('myo', 'p3', 'rect', 452, 342, 196, 50, ['Myopic Greedy Baseline', 'one-step expected reward'], 1, GREEN, 12, {}),
    ('dp', 'p3', 'rect', 452, 402, 196, 46, ['Exact DP Reference', 'optimum of the same model'], 1, GREY, 12, {}),
    ('eval', 'p3', 'rect', 440, 490, 220, 85, ['Exact Policy Evaluator', 'V(s_{0}), P(goal), P(detected)', 'every policy ≤ DP'], 1, GREEN, 12, {}),
    ('wnote', 'p3', 'text', 440, 600, 220, 40, ['runs in an isolated,', 'asynchronous job worker'], 0, None, 11, {'italic': 1}),
    ('occ', 'p4', 'rect', 750, 68, 260, 55, ['Policy Occupancy Analysis', 'exact attempt probability of each edge'], 1, WARN, 12, {}),
    ('hot', 'p4', 'rect', 750, 150, 125, 80, ['Policy hotspots', 'candidates only;', 'hotspot ≠ choke'], 1, ORANGE, 11, {}),
    ('rem', 'p4', 'rect', 885, 150, 125, 80, ['Remediation', 'Analysis', 'top-3 set per method:', 'ΔV, ΔP(goal), bypass'], 2, WARN, 11, {}),
    ('pnote', 'p4', 'text', 750, 245, 260, 30, ['Proposals only; not verified chokes.'], 0, None, 11, {'italic': 1}),
    ('cand', 'p5', 'rect', 750, 378, 260, 58, ['Choke-Point Verifier', 'every action edge (not STOP, not MemberOf)'], 1, RED, 11, {}),
    ('blk', 'p5', 'rect', 750, 456, 260, 40, ['block one edge on a fresh copy of the model'], 0, RED, 11, {}),
    ('reach', 'p5', 'rhombus', 770, 518, 150, 84, ['Goal A reachable', 'within H = 8?'], 0, RED, 11, {}),
    ('yes', 'p5', 'rect', 940, 525, 70, 70, ['High impact', 'or hotspot', 'only'], 0, BLUE, 10, {}),
    ('no', 'p5', 'rect', 775, 630, 140, 60, ['Verified choke', 'full-model proof', '+ minimal cut sets'], 1, RED, 11, {}),
    ('inc', 'p5', 'rect', 925, 630, 85, 60, ['Inconclusive', 'never a choke'], 1, WARN, 10, {}),
    ('store', 'p6', 'cyl', 1060, 68, 160, 80, ['Result Store', 'result record + digest'], 1, GREY, 12, {}),
    ('web', 'p6', 'rect', 1060, 190, 160, 80, ['Web Interface', 'task graph, comparison,', 'choke badges'], 1, GREY, 12, {}),
    ('exp', 'p6', 'para', 1060, 310, 160, 60, ['Export Service', 'JSON / CSV / Markdown'], 1, GREY, 12, {}),
    ('admin', 'p6', 'rect', 1060, 585, 160, 100, ['Administrator', 'remediation and', 're-collection', '(manual, outside', 'RL-ADPath)'],
     0, GREY, 11, {'dash': 1, 'italic': 1})]
# edges: id, source, target, points (absolute, from exit point to entry point inclusive), label, label pos (x, y, rot), style
ARCH_EDGES = [
    ('e_in1', 'in1', 'intake', [(59, 132), (59, 165)], None, None, {}),
    ('e_in2', 'in2', 'intake', [(146, 132), (146, 165)], None, None, {}),
    ('e_if', 'intake', 'facts', [(102.5, 240), (102.5, 275)], None, None, {}),
    ('e1', 'facts', 'survey', [(185, 317.5), (210, 317.5), (210, 105.5), (232, 105.5)], 'AD facts', (205, 215, -90), {'c': PURP[1], 'w': 2}),
    ('e_ss', 'survey', 'sel', [(312.5, 143), (312.5, 175)], None, None, {}),
    ('e_sg', 'sel', 'gate', [(312.5, 270), (312.5, 305)], None, None, {}),
    ('e_gr', 'gate', 'rej', [(312.5, 400), (312.5, 440)], 'exceeds', (342, 424, 0), {'c': WARN[1]}),
    ('e2', 'gate', 'env', [(393, 352.5), (415, 352.5), (415, 115.5), (440, 115.5)], 'passes', (411, 235, -90), {'c': BLUE[1], 'w': 2}),
    ('e_eg', 'env', 'grp', [(550, 163), (550, 190)], None, None, {}),
    ('e_ge', 'grp', 'eval', [(550, 458), (550, 490)], None, None, {}),
    ('e3', 'eval', 'occ', [(660, 511.25), (688, 511.25), (688, 95.5), (750, 95.5)], 'four evaluated policies and metrics',
     (683, 300, -90), {'c': WARN[1], 'w': 2}),
    ('e4', 'eval', 'cand', [(660, 553.75), (718, 553.75), (718, 407), (750, 407)], 'same environment', (731, 480, -90), {'c': RED[1], 'w': 2}),
    ('e_oh', 'occ', 'hot', [(812.5, 123), (812.5, 150)], None, None, {}),
    ('e_or', 'occ', 'rem', [(947.5, 123), (947.5, 150)], None, None, {}),
    ('e_cb', 'cand', 'blk', [(880, 436), (880, 456)], None, None, {}),
    ('e_br', 'blk', 'reach', [(845, 496), (845, 518)], None, None, {}),
    ('e_ry', 'reach', 'yes', [(920, 560), (940, 560)], 'yes', (930, 553, 0), {'c': BLUE[1]}),
    ('e_rn', 'reach', 'no', [(845, 602), (845, 630)], 'no', (857, 620, 0), {'c': RED[1]}),
    ('e_ri', 'reach', 'inc', [(882.5, 581), (882.5, 615), (967.5, 615), (967.5, 630)], None, None, {'c': WARN[1], 'dash': 1}),
    ('e_p4s', 'p4', 'store', [(1020, 95), (1060, 95)], 'proposals', (1040, 89, 0), {'c': GREY[1]}),
    ('e_p5s', 'p5', 'store', [(1020, 660), (1032, 660), (1032, 118), (1060, 118)], 'verdicts', (1029, 400, -90), {'c': GREY[1]}),
    ('e_es', 'eval', 'store', [(455, 575), (455, 722), (1042, 722), (1042, 138), (1060, 138)], 'metrics', (800, 726, 0), {'c': GREY[1]}),
    ('e_sw', 'store', 'web', [(1140, 148), (1140, 190)], None, None, {}),
    ('e_wx', 'web', 'exp', [(1140, 270), (1140, 310)], None, None, {}),
    ('e_xa', 'exp', 'admin', [(1140, 370), (1140, 585)], None, None, {'c': GREY[1], 'dash': 1})]


def _arch_svg():
    b = []
    for pid, x, y, w, h, head, (fill, stroke), pale in ARCH_PHASES:
        b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{pale}" stroke="{stroke}" stroke-width="1.4"/>')
        b.append(f'<path d="M{x},{y + 44} L{x},{y + 6} Q{x},{y} {x + 6},{y} L{x + w - 6},{y} Q{x + w},{y} {x + w},{y + 6} '
                 f'L{x + w},{y + 44} Z" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        b.append(text(x + w / 2, y + 19, head[0], 14, 'middle', 'bold'))
        b.append(text(x + w / 2, y + 37, head[1], 14, 'middle', 'bold'))
    for nid, par, shape, x, y, w, h, lines, nb, cols, fs, ex in ARCH_NODES:
        it = 'italic' if ex.get('italic') else 'normal'
        if shape == 'text':
            lh = fs + 3
            for i, ln in enumerate(lines):
                b.append(text(x + w / 2, y + h / 2 - (len(lines) - 1) * lh / 2 + fs / 3 + i * lh, ln, fs, 'middle', fill=MUTED, style=it))
            continue
        fill, stroke = cols
        if shape == 'group':
            b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="none" stroke="{stroke}" stroke-width="1.3" stroke-dasharray="6,4"/>')
            b.append(text(x + w / 2, y + 17, lines[0], fs, 'middle', 'bold'))
            continue
        if shape == 'para':
            k = 8
            b.append(f'<polygon points="{x + k},{y} {x + w},{y} {x + w - k},{y + h} {x},{y + h}" fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')
        elif shape == 'rhombus':
            b.append(f'<polygon points="{x + w / 2},{y} {x + w},{y + h / 2} {x + w / 2},{y + h} {x},{y + h / 2}" fill="white" stroke="{stroke}" stroke-width="1.4"/>')
        elif shape == 'cyl':
            e = 9
            b.append(f'<path d="M{x},{y + e} L{x},{y + h - e} A{w / 2},{e} 0 0 0 {x + w},{y + h - e} L{x + w},{y + e}" fill="white" stroke="{stroke}" stroke-width="1.4"/>'
                     f'<ellipse cx="{x + w / 2}" cy="{y + e}" rx="{w / 2}" ry="{e}" fill="white" stroke="{stroke}" stroke-width="1.4"/>')
            y, h = y + 2 * e, h - 2 * e
        else:
            d = ' stroke-dasharray="6,4"' if ex.get('dash') else ''
            b.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{"white" if shape == "rect" and cols in (GREEN, BLUE, PURP, GREY, RED) and nid not in ("no", "dp", "admin", "yes") else fill}" stroke="{stroke}" stroke-width="1.4"{d}/>')
        lh = fs + 3
        y0 = y + h / 2 - (len(lines) - 1) * lh / 2 + fs / 3
        for i, ln in enumerate(lines):
            b.append(text(x + w / 2, y0 + i * lh, ln, fs, 'middle', 'bold' if i < nb else 'normal', style=it,
                          fill=MUTED if ex.get('italic') else INK))
    for eid, s_, t, pts, lab, lp, st in ARCH_EDGES:
        col, wd = st.get('c', MUTED), st.get('w', 1.5)
        d = ' stroke-dasharray="6,4"' if st.get('dash') else ''
        (xa, ya), (xb, yb) = pts[-2], pts[-1]
        import math
        ang = math.atan2(yb - ya, xb - xa)
        ex_, ey_ = xb - 8 * math.cos(ang), yb - 8 * math.sin(ang)
        p = ' '.join(f'{px},{py}' for px, py in pts[:-1]) + f' {ex_:.1f},{ey_:.1f}'
        b.append(f'<polyline points="{p}" fill="none" stroke="{col}" stroke-width="{wd}"{d}/>' + _head(xa, ya, xb, yb, col))
        if lab:
            lx, ly, rot = lp
            if rot == 0:
                b.append(f'<rect x="{lx - len(lab) * 2.9 - 3}" y="{ly - 10}" width="{len(lab) * 5.8 + 6}" height="13" fill="white"/>')
                b.append(text(lx, ly, lab, 10, 'middle', fill=col))
            else:
                b.append(text(lx, ly, lab, 11, 'middle', fill=col, rot=rot))
    return svg(1240, 740, ''.join(b))


def _arch_drawio():
    """Editable draw.io source of the same layout (children use coordinates relative to their phase)."""
    from xml.sax.saxutils import quoteattr
    pos = {p[0]: (p[1], p[2]) for p in ARCH_PHASES}
    geo = {p[0]: (p[1], p[2], p[3], p[4]) for p in ARCH_PHASES}
    cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
    for pid, x, y, w, h, head, (fill, stroke), pale in ARCH_PHASES:
        st = (f'swimlane;collapsible=0;startSize=44;rounded=1;arcSize=3;fillColor={fill};strokeColor={stroke};'
              f'swimlaneFillColor={pale};fontStyle=1;fontSize=14;whiteSpace=wrap;html=1;')
        cells.append(f'<mxCell id="{pid}" value={quoteattr("<br>".join(head))} style="{st}" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    for nid, par, shape, x, y, w, h, lines, nb, cols, fs, ex in ARCH_NODES:
        geo[nid] = (x, y, w, h)
        html = '<br>'.join((f'<b>{ln}</b>' if i < nb else ln).replace('_{', '<sub>').replace('}', '</sub>') for i, ln in enumerate(lines))
        if ex.get('italic'):
            html = f'<i>{html}</i>'
        base = f'whiteSpace=wrap;html=1;fontSize={fs};'
        if shape == 'text':
            st = 'text;align=center;verticalAlign=middle;fontColor=#555555;' + base
        else:
            fill, stroke = cols
            st = {'rect': 'rounded=1;', 'para': 'shape=parallelogram;perimeter=parallelogramPerimeter;size=0.08;',
                  'rhombus': 'rhombus;', 'cyl': 'shape=cylinder3;boundedLbl=1;size=9;',
                  'group': 'rounded=1;dashed=1;fillColor=none;verticalAlign=top;'}[shape]
            st += (f'fillColor={fill};' if shape not in ('group',) else '') + f'strokeColor={stroke};' + base
            if ex.get('dash'):
                st += 'dashed=1;'
        px, py = pos[par]
        cells.append(f'<mxCell id="{nid}" value={quoteattr(html)} style="{st}" vertex="1" parent="{par}">'
                     f'<mxGeometry x="{x - px}" y="{y - py}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    for eid, s_, t, pts, lab, lp, st in ARCH_EDGES:
        (sx, sy, sw, sh), (tx, ty, tw, th) = geo[s_], geo[t]
        (x0, y0), (x1, y1) = pts[0], pts[-1]
        style = (f'edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;fontSize=10;labelBackgroundColor=#FFFFFF;'
                 f'strokeColor={st.get("c", "#5f6b7a")};strokeWidth={st.get("w", 1.5)};'
                 f'exitX={(x0 - sx) / sw:.4f};exitY={(y0 - sy) / sh:.4f};entryX={(x1 - tx) / tw:.4f};entryY={(y1 - ty) / th:.4f};'
                 + ('dashed=1;' if st.get('dash') else ''))
        mid = ''.join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in pts[1:-1])
        arr = f'<Array as="points">{mid}</Array>' if mid else ''
        cells.append(f'<mxCell id="{eid}" value={quoteattr(lab or "")} style="{style}" edge="1" parent="1" source="{s_}" target="{t}">'
                     f'<mxGeometry relative="1" as="geometry">{arr}</mxGeometry></mxCell>')
    return ('<mxfile host="app.diagrams.net"><diagram id="rladpath-architecture" name="RL-ADPath architecture">'
            '<mxGraphModel dx="1240" dy="740" grid="1" gridSize="10" guides="1" connect="1" arrows="1" page="1" pageScale="1" '
            'pageWidth="1240" pageHeight="740" math="0" shadow="0"><root>' + ''.join(cells) + '</root></mxGraphModel></diagram></mxfile>')


def fig4_1():
    name = 'fig4_1_architecture'
    p = os.path.join(OUT, name + '.svg')
    open(p, 'w', encoding='utf8').write(undash(_arch_svg()))
    doc = pymupdf.open(p)
    doc[0].get_pixmap(matrix=pymupdf.Matrix(3.2, 3.2)).save(os.path.join(OUT, name + '.png'))
    dd = os.path.join(os.path.dirname(os.path.dirname(OUT)), '..', 'drawio')
    open(os.path.join(dd, 'RL_ADPath_Overall_Architecture_v2.drawio'), 'w', encoding='utf8').write(_arch_drawio())
    shutil.copyfile(os.path.join(OUT, name + '.png'), os.path.join(dd, 'RL_ADPath_Overall_Architecture_v2.png'))
    print(name, 'and drawio v2 written')


def fig4_1_old():
    b = [box(20, 20, 870, 70, ['Frontend (React 18, TypeScript, Vite; Cytoscape.js)',
                               'GroundedV4Page: Data & Analysis (upload, survey, Automatic / Manual) | Result view: progress bar,',
                               'tabs Overview, Graph, Learning Process, Choke Points, Comparison, Risk Matrix, Remediation, Evidence'], size=11)]
    b.append(arrow(455, 90, 455, 120, label='HTTP / JSON', loff=(45, 4)))
    b.append(box(20, 120, 870, 70, ['FastAPI backend - api/grounded_v4_api.py',
                                    'intake | survey | task profiles | preflight | resource gate | cache identity + fail-closed cache',
                                    'job status, history, graph (provenance-checked), export JSON / CSV / MD'], fill='#fff4e6', stroke='#d9822b', size=11))
    b.append(arrow(455, 190, 455, 220, label='spawn, 3 GiB / 1,800 s guard', loff=(85, 4)))
    b.append(box(20, 220, 870, 70, ['Worker process - grounded_v4_worker.py',
                                    're-verify dataset, config and source digests; analyze_demo; progress.json; result.json + result.sha256.json',
                                    'content-addressed stores: datasets, surveys, resource gates, jobs, cache index, counterfactual cache'], fill='#eaf6ee', stroke='#2e8b57', size=11))
    mods = [('Environment', 'mdp, model, slice,', 'transition, reward'), ('Learning', 'q_trainer_counted,', 'q_trainer_staged, q_policy'),
            ('Baselines + DP', 'baselines, exact,', 'MyopicGreedyV1'), ('Verification', 'verified_choke, choke,', 'task_graph')]
    x = 20
    for m in mods:
        b.append(box(x, 320, 205, 65, list(m), size=11))
        b.append(arrow(x + 102, 290, x + 102, 320))
        x += 222
    b.append(text(20, 410, 'Research pipeline (615 study, development rounds) calls the same environment, learning and evaluation modules directly.', 11, fill=MUTED))
    save('fig4_1_architecture', svg(910, 425, ''.join(b)))


# ---------- Figure 4.2 lifecycle ----------
def fig4_2():
    b = []
    row1 = [('Submit job', 'Automatic or Manual'), ('Preflight', 'survey status reachable?'), ('Resource gate', 'budget OK?'),
            ('Cache identity', 'contracts + Q key'), ('Cache lookup', 'valid result?')]
    x = 15
    for i, r in enumerate(row1):
        b.append(box(x, 30, 160, 60, list(r), size=11))
        if i < 4:
            b.append(arrow(x + 160, 60, x + 180, 60))
        x += 180
    b.append(arrow(95 + 180, 90, 95 + 180, 130, color=C['red'], label='409', loff=(18, 0)))
    b.append(arrow(95 + 360, 90, 95 + 360, 130, color=C['red'], label='409', loff=(18, 0)))
    b.append(box(195, 128, 340, 40, ['Refused: no job, no worker, no history entry'], fill='#fdecea', stroke=C['red'], size=11))
    b.append(arrow(850, 90, 850, 128, label='hit', loff=(14, 0)))
    b.append(box(770, 128, 145, 44, ['Cache hit', 'cached result, 0 workers'], fill='#eaf6ee', stroke='#2e8b57', size=10))
    b.append(elbow([(748, 90), (748, 185), (74, 185), (74, 200)]))
    b.append(text(560, 181, 'miss: start worker (429 if another worker is running)', 10, 'middle', fill=MUTED))
    stages = ['Reading upload', 'Building task', 'Exact DP', 'Q-learning training', 'Evaluating 4 methods', 'Remediation', 'Choke verification']
    x = 15
    for i, s_ in enumerate(stages):
        b.append(box(x, 200, 118, 48, [s_], fill='#fff4e6', stroke='#d9822b', size=10, bold_first=False))
        if i < len(stages) - 1:
            b.append(arrow(x + 118, 224, x + 128, 224))
        x += 128
    b.append(arrow(840, 248, 840, 285))
    b.append(box(560, 285, 350, 50, ['Completed: result record + digest', 'cache index updated; history entry'], fill='#eaf6ee', stroke='#2e8b57', size=11))
    b.append(box(15, 285, 470, 50, ['Failed: memory guard (3 GiB), timeout (1,800 s), source digest changed,',
                                    'Q > DP or Myopic > DP invariant, verification mismatch'], fill='#fdecea', stroke=C['red'], size=11, bold_first=False))
    b.append(text(15, 360, 'The worker reports its stage to the interface; during training it also reports the episodes done and the episode budget.', 11, fill=MUTED))
    save('fig4_2_lifecycle', svg(925, 375, ''.join(b)))


# ---------- Figure 5.1 profile returns ----------
def fig5_1():
    rows = list(csv.DictReader(open(os.path.join(A1, 'outputs', 'review3', 'rl_goal_a_v4_correction_v1', 'corrected_results', 'PROFILE_DESCRIPTIVE.csv'), encoding='utf8')))
    t2 = json.load(open(os.path.join(A1, 'outputs', 'review3', 'v4_t2_registered_tasks_20261114', 'SUMMARY.json'), encoding='utf8'))['per_profile']
    for r in rows:
        r['t2_return_mean'] = t2['ALL' if r['profile'] == 'ALL_PROFILES_SECONDARY' else r['profile']]['T2']
    names = {'ACL_PROFILE': 'ACL', 'KERBEROS_PROFILE': 'KERBEROS', 'GPO_PROFILE': 'GPO', 'MIXED_PROFILE': 'MIXED', 'FULL_PROFILE': 'FULL (1 task)', 'ALL_PROFILES_SECONDARY': 'All 41 tasks'}
    series = [('q_return_mean', 'Q-learning (C5)', C['q']), ('t2_return_mean', 'Q-learning (T2)', '#17a2a2'), ('dp_return_mean', 'DP (exact optimum)', C['dp']),
              ('dijkstra_return_mean', 'Dijkstra (fixed plan)', C['dij']), ('greedy_return_mean', 'Topology Greedy', C['grd'])]
    b, X, Y = axes(80, 50, 720, 300, 0, len(rows), 0, 80, [], [0, 20, 40, 60, 80], 'task profile', 'mean expected return')
    gw = 720 / len(rows)
    bw = gw * 0.82 / len(series)
    for i, r in enumerate(rows):
        for j, (k, lab, col) in enumerate(series):
            v = float(r[k])
            x = 80 + i * gw + gw * 0.09 + j * bw
            b.append(f'<rect x="{x:.1f}" y="{Y(v):.1f}" width="{bw - 1:.1f}" height="{Y(0) - Y(v):.1f}" fill="{col}"/>')
        b.append(text(80 + i * gw + gw / 2, 50 + 300 + 18, names[r['profile']], 11, 'middle', fill=INK))
    for j, (_, lab, col) in enumerate(series):
        b.append(f'<rect x="{40 + j * 160}" y="388" width="14" height="12" fill="{col}"/>')
        b.append(text(60 + j * 160, 399, lab, 11))
    save('fig5_1_profile_returns', svg(840, 415, ''.join(b).replace('task profile</text>', '</text>')))


# ---------- Figure 5.2 task-level Q - Dijkstra ----------
def fig5_2():
    rows = list(csv.DictReader(open(os.path.join(A1, r'outputs\review3\rl_goal_a_v4_correction_v1\corrected_results\TASK_TABLE.csv'), encoding='utf8')))
    vals = sorted(((float(r['Q_return']) - float(r['Dijkstra_return']), r['profile']) for r in rows))
    b, X, Y = axes(80, 50, 760, 280, 0, len(vals), -10, 30, [], [-10, 0, 10, 20, 30], '41 registered tasks, sorted by Q − Dijkstra',
                   'Q − Dijkstra (task mean of 15 runs)', yfmt=lambda v: f'{v:g}'.replace('-', '−'))
    bw = 760 / len(vals)
    for i, (v, p) in enumerate(vals):
        y1, y2 = (Y(v), Y(0)) if v >= 0 else (Y(0), Y(v))
        h = max(y2 - y1, 0.8)
        b.append(f'<rect x="{80 + i * bw + 1:.1f}" y="{y1:.1f}" width="{bw - 2:.1f}" height="{h:.1f}" fill="{C[p]}"/>')
    b.append(f'<line x1="80" y1="{Y(0)}" x2="840" y2="{Y(0)}" stroke="{INK}" stroke-width="1.2"/>')
    b += legend(110, 70, [('ACL', C['ACL_PROFILE'], 'bar'), ('KERBEROS', C['KERBEROS_PROFILE'], 'bar'), ('GPO', C['GPO_PROFILE'], 'bar'),
                          ('MIXED', C['MIXED_PROFILE'], 'bar'), ('FULL', C['FULL_PROFILE'], 'bar')], 10)
    save('fig5_2_task_q_minus_dijkstra', svg(870, 415, ''.join(b)))


# ---------- Figure 5.4 demo checkpoints ----------
def fig5_4():
    eps = [1000, 5000, 10000, 25000, 50000, 200000]
    data = [('Demo1', [56.4938, 40.8462, 56.4938, 56.4938, 56.4938, 56.4938], 56.4938, 50.3272, C['q']),
            ('Demo2', [26.007, 21.4762, 17.5208, 22.868, 13.8781, 27.2155], 27.3943, 24.3299, C['dij'])]
    b, X, Y = axes(80, 40, 600, 300, 800, 250000, 0, 65, eps, [0, 10, 20, 30, 40, 50, 60], 'training episode (log scale)',
                   'exact expected return of the greedy Q policy', logx=True,
                   xfmt=lambda v: {1000: '1k', 5000: '5k', 10000: '10k', 25000: '25k', 50000: '50k', 200000: '200k'}[v], yfmt=lambda v: f'{v:g}')
    b.append(f'<line x1="{X(50000)}" y1="40" x2="{X(50000)}" y2="340" stroke="{INK}" stroke-dasharray="3,3"/>')
    b.append(text(X(50000) + 4, 52, 'phase boundary', 10, fill=MUTED))
    for name, ys, dp, dij, col in data:
        pts = ' '.join(f'{X(e):.1f},{Y(v):.1f}' for e, v in zip(eps, ys))
        b.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2.4"/>')
        for e, v in zip(eps, ys):
            b.append(f'<circle cx="{X(e):.1f}" cy="{Y(v):.1f}" r="3.5" fill="{col}"/>')
        for xa in range(80, 680, 12):
            b.append(f'<line x1="{xa}" y1="{Y(dp):.1f}" x2="{xa + 7}" y2="{Y(dp):.1f}" stroke="{col}" stroke-width="1.4"/>')
        for xa in range(80, 680, 6):
            b.append(f'<line x1="{xa}" y1="{Y(dij):.1f}" x2="{xa + 2}" y2="{Y(dij):.1f}" stroke="{col}" stroke-width="1.2"/>')
        b.append(text(684, Y(dp) + 4, f'DP {dp:.2f}', 9, fill=col))
        b.append(text(684, Y(dij) + 4, f'Dijkstra {dij:.2f}', 9, fill=col))
    b += legend(770, 60, [('Demo1 (Q)', C['q'], 'line'), ('Demo2 (Q)', C['dij'], 'line')], 10)
    b.append(text(770, 125, 'long dashes: DP', 10, fill=MUTED))
    b.append(text(770, 141, 'short dashes: Dijkstra', 10, fill=MUTED))
    b.append(text(770, 157, 'checkpoint 50k = C5 Q SHA', 10, fill=MUTED))
    save('fig5_4_demo_checkpoints', svg(940, 395, ''.join(b)))


# ---------- Figure 5.5 demo methods ----------
def fig5_5():
    demos = ['Demo1', 'Demo2']
    vals = {'Q-learning (T2)': [56.4938, 27.2155], 'Dijkstra': [50.3272, 24.3299],
            'Myopic Greedy': [56.4031, 10.4185], 'DP': [56.4938, 27.3943]}
    cols = [C['q'], C['dij'], C['myo'], C['dp']]
    b, X, Y = axes(80, 40, 600, 300, 0, 2, 0, 60, [], [0, 20, 40, 60], '', 'exact expected return', yfmt=lambda v: f'{v:g}')
    gw = 300
    bw = gw * 0.8 / 4
    for i, d in enumerate(demos):
        for j, (k, col) in enumerate(zip(vals, cols)):
            v = vals[k][i]
            y1, y2 = (Y(v), Y(0)) if v >= 0 else (Y(0), Y(v))
            x = 80 + i * gw + gw * 0.1 + j * bw
            b.append(f'<rect x="{x:.1f}" y="{y1:.1f}" width="{bw - 2:.1f}" height="{y2 - y1:.1f}" fill="{col}"/>')
            b.append(text(x + bw / 2 - 1, (y1 - 4) if v >= 0 else (y2 + 12), f'{v:.1f}', 9, 'middle', fill=INK))
        b.append(text(80 + i * gw + gw / 2, 360, d, 12, 'middle'))
    b.append(f'<line x1="80" y1="{Y(0)}" x2="680" y2="{Y(0)}" stroke="{INK}"/>')
    b += legend(700, 60, [(k, c, 'bar') for k, c in zip(vals, cols)], 10)
    save('fig5_5_demo_methods', svg(870, 380, ''.join(b)))


def screenshots():
    """Crop two real UI screenshots from the release-test evidence (no editing of their content)."""
    from PIL import Image
    src = os.path.join(A1, 'outputs', 'review3')
    im = Image.open(os.path.join(src, 'rl_goal_a_v4_four_method_binding_v1', 'screenshots', 'demo1_1440_auto_first_recommended.png'))
    im.crop((284, 196, 1370, 592)).save(os.path.join(OUT, 'scr_task_selection.png'))
    im = Image.open(os.path.join(src, 'rl_goal_a_v4_task_graph_v1', 'screenshots', 'demo1_1440_overlay_verified_chokes.png'))
    im.crop((284, 120, 1370, 902)).save(os.path.join(OUT, 'scr_task_graph.png'))
    print('screenshots cropped')


# ---------- Technique risk matrix (Section 5.13.4) ----------
def fig5_8():
    rows = list(csv.DictReader(open(os.path.join(A1, r'outputs\review3\v4_proposal_alignment_v1\TECHNIQUE_TABLE.csv'), encoding='utf8')))
    b, X, Y = axes(90, 30, 640, 330, 0, 1.2, 0, 0.6, [0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2], [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
                   'expected attempts of the technique by the DP-optimal attacker (per task)',
                   'mean ΔP(goal) when all its actions are blocked', xfmt=lambda v: f'{v:.1f}', yfmt=lambda v: f'{v:.1f}')
    # labels of crowded points are moved to empty areas (data coordinates) and joined to their point by a leader line
    place = {'CONTROL_GPO': (0.62, 0.105), 'MODIFY_GPO': (0.62, 0.07), 'GPO_APPLY_HOST': (0.62, 0.035),
             'SESSION_CREDENTIAL_ACCESS': (0.03, 0.21), 'ADMIN_ACCESS': (0.09, 0.065), 'TAKE_OWNERSHIP': (0.09, 0.012)}
    for r in rows:
        x, y = float(r['mean_dp_expected_attempts']), float(r['mean_delta_p_goal_if_blocked'])
        col = C['red'] if int(r['verified_chokes']) > 0 else C['q']
        px, py = X(x), Y(y)
        b.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="6" fill="{col}" fill-opacity="0.85"/>')
        if r['action_type'] in place:
            lx, ly = place[r['action_type']]
            b.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{X(lx) - 3:.1f}" y2="{Y(ly) - 4:.1f}" stroke="{MUTED}" stroke-width="0.8"/>')
            b.append(text(X(lx), Y(ly), r['action_type'], 10, fill=INK))
        else:
            b.append(text(px + 10, py - 10, r['action_type'], 10, fill=INK))
    b.append(f'<circle cx="760" cy="60" r="6" fill="{C["red"]}"/>')
    b.append(text(772, 64, 'has verified chokes', 11))
    b.append(f'<circle cx="760" cy="82" r="6" fill="{C["q"]}"/>')
    b.append(text(772, 86, 'no verified choke', 11))
    save('fig5_8_technique_risk', svg(920, 420, ''.join(b)))


# ---------- v2: generalized deployment (physical) architecture ----------
def fig_physical():
    b = []
    b.append(box(20, 30, 380, 300, [''], fill='#f7f9fb', stroke=MUTED, size=12))
    b.append(text(210, 52, 'Controlled AD lab (domain AD.RLADPATH.COM)', 12, 'middle', weight='bold'))
    b.append(box(40, 70, 160, 60, ['Domain controller', 'AD DS, Kerberos, GPO'], size=11))
    b.append(box(220, 70, 160, 60, ['Domain-joined clients', 'e.g. RLAD-WIN01, RLAD-WIN02'], size=10))
    b.append(box(40, 175, 340, 70, ['Collection host (domain account)', 'SharpHound 2.17.1.0', 'methods Default and LoggedOn'], fill='#fff4e6', stroke='#d9822b', size=11))
    b.append(arrow(120, 175, 120, 130, label='directory queries', loff=(-48, 2)))
    b.append(arrow(300, 175, 300, 130, label='session queries', loff=(46, 2)))
    b.append(box(40, 268, 340, 45, ['SharpHound ZIP (JSON), SHA-256 recorded'], fill='#ffffff', stroke=MUTED, size=11))
    b.append(arrow(210, 245, 210, 268))
    b.append(box(470, 30, 420, 300, [''], fill='#f7f9fb', stroke=MUTED, size=12))
    b.append(text(680, 52, 'Analysis workstation (Windows 11, offline analysis)', 12, 'middle', weight='bold'))
    b.append(box(490, 70, 380, 55, ['Web UI (React, Vite)', 'upload, task selection, results, task graph, exports'], size=11))
    b.append(box(490, 145, 380, 55, ['API service (FastAPI)', 'intake and validation, survey, selector, resource gate, cache'], size=11))
    b.append(box(490, 220, 380, 90, ['Isolated worker process', 'MDP build, Q-learning (C5 / T2), Dijkstra, Myopic Greedy,',
                                      'exact DP and evaluation, choke verification', 'guards: 3 GiB memory, 1,800 s per job'], fill='#eaf6ee', stroke='#2e8b57', size=11))
    b.append(arrow(680, 125, 680, 145))
    b.append(arrow(680, 200, 680, 220))
    b.append(elbow([(380, 290), (435, 290), (435, 97), (490, 97)]))
    b.append(text(441, 200, 'ZIP upload', 10, fill=MUTED, rot=-90))
    b.append(text(20, 355, 'Generalized deployment: only the known roles and components are shown.', 11, fill=MUTED))
    save('fig3_physical', svg(910, 380, ''.join(b)))


# ---------- v2: training loop ----------
def fig_trainloop():
    b = []
    b.append(box(30, 40, 230, 70, ['Episode reset', 'initial state s₀ (entry controls itself,', 'F = ∅, h = H = 8)'], size=11))
    b.append(box(330, 40, 250, 70, ['Candidate set C(s)', 'goal-filtered legal actions + STOP'], fill='#fff4e6', stroke='#d9822b', size=11))
    b.append(box(650, 40, 230, 70, ['Action selection', 'count-based ε (least-updated)', 'else argmax Q(κ(s), ·)'], size=11))
    b.append(box(650, 160, 230, 80, ['Environment transition', 'sample success / failure / detection', 'from the manifest p_{s}, p_{f}, p_{d}'], fill='#eaf6ee', stroke='#2e8b57', size=11))
    b.append(box(330, 160, 250, 80, ['Reward and next state', 'r = −1 (+99 goal, −51 detection), s′', 'STOP: r = 0, terminal'], size=11))
    b.append(box(30, 160, 230, 80, ['Q update', 'n ← n + 1; α = c(k)/√n', 'Q ← Q + α (y − Q)'], fill='#fdecea', stroke='#c0392b', size=11))
    b.append(box(30, 290, 230, 60, ['Episode end', 'reverse replay of the trace', 'ε ← max(0.4, 0.99994 ε)'], size=11))
    b.append(box(330, 290, 550, 60, ['After N episodes (C5: 50,000; T2: 200,000)', 'greedy policy from Q → exact evaluation (return, P(goal), P(detected))'], fill='#f7f9fb', stroke=MUTED, size=11))
    b.append(arrow(260, 75, 330, 75))
    b.append(arrow(580, 75, 650, 75))
    b.append(arrow(765, 110, 765, 160))
    b.append(arrow(650, 200, 580, 200))
    b.append(arrow(330, 200, 260, 200))
    b.append(elbow([(145, 160), (145, 130), (300, 130), (300, 100), (330, 100)]))
    b.append(text(150, 145, 's ← s′ (not terminal)', 10, fill=MUTED))
    b.append(arrow(145, 240, 145, 290, label='terminal', loff=(28, 4)))
    b.append(elbow([(90, 290), (90, 270), (15, 270), (15, 75), (30, 75)]))
    b.append(arrow(260, 320, 330, 320, label='k = N', loff=(0, -6)))
    save('fig3_trainloop', svg(900, 365, ''.join(b)))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) > 1:      # regenerate only the named figures, e.g. fig5_4 fig5_8
        for name in sys.argv[1:]:
            globals()[name]()
        sys.exit(0)
    for f in (fig3_1, fig3_2, fig3_3, figB_schedules, fig3_4, fig_attack_graph, fig4_1, fig4_2, fig5_1, fig5_2, fig5_4, fig5_5,
              fig_counterfactual, screenshots):
        f()
    shutil.copyfile(os.path.join(A1, r'outputs\review3\rl_goal_a_v4_t2_staged_v1\figures\t2_checkpoint_curve.png'),
                    os.path.join(OUT, 'fig5_3_t2_checkpoints.png'))
    print('copied fig5_3')

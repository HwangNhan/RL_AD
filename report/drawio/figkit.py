"""Small draw.io writer for the report figures.

Plain-text labels (html=0) so that the exported SVG keeps real <text> elements (no foreignObject, nothing rasterized).
Times New Roman, titles 12 pt bold, body 10 pt. Six colours with fixed meanings (see PALETTE).
"""
from __future__ import annotations

from xml.sax.saxutils import escape

FONT = 'Times New Roman'
FONT_SCALE = 1.35   # 1000 px canvas on an A4 landscape text area (24.62 cm): 13.5 px body = about 9.4 pt in Word
PALETTE = {  # meaning: (fill, stroke)
    'data': ('#dae8fc', '#6c8ebf'),        # blue   data / preprocessing
    'rl': ('#e1d5e7', '#9673a6'),          # purple MDP / RL
    'eval': ('#ffe6cc', '#d79b00'),        # orange baselines / evaluation
    'choke': ('#f8cecc', '#b85450'),       # red    choke / remediation
    'result': ('#d5e8d4', '#82b366'),      # green  results / evidence
    'store': ('#f5f5f5', '#666666'),       # grey   storage / support
    'white': ('#ffffff', '#666666'),
}
LEGEND_TEXT = {'data': 'Data / preprocessing', 'rl': 'MDP / RL', 'eval': 'Baselines / evaluation',
               'choke': 'Choke / remediation', 'result': 'Results / evidence', 'store': 'Storage / support'}


def _v(text):
    return escape(text, {'"': '&quot;', '\n': '&#xa;'})


def wrap(text, width_px, size):
    """Greedy line breaking (Times New Roman, about 0.47 x font size per character) so labels need no auto-wrap
    (draw.io exports auto-wrapped labels as foreignObject, which Word does not render)."""
    limit = max(8, int(width_px / (0.47 * size)))
    out = []
    for para in text.split('\n'):
        line = ''
        for word in para.split(' '):
            if line and len(line) + 1 + len(word) > limit:
                out.append(line)
                line = word
            else:
                line = f'{line} {word}' if line else word
        out.append(line)
    return '\n'.join(out)


class Figure:
    def __init__(self, name, width, height):
        self.name, self.width, self.height = name, width, height
        self.cells, self.edges, self.boxes, self.overflow = [], [], {}, []

    # ---------------------------------------------------------------- vertices
    def _cell(self, cid, value, style, x, y, w, h, parent='1'):
        style = style.replace('whiteSpace=wrap;', '')
        if 'fontSize=' in style:                        # one global scale: 10 -> 12.5 px, 12 -> 15 px
            raw = style.split('fontSize=')[1].split(';')[0]
            size = round(float(raw) * FONT_SCALE, 1)
            style = style.replace(f'fontSize={raw};', f'fontSize={size};')
        else:
            size = 11 * FONT_SCALE
        pad = 40 if 'rhombus' in style else (24 if 'parallelogram' in style else 10)
        value = wrap(value, w - pad, size) if value else value
        if value and not style.startswith('text;') or (value and parent != '1'):
            lines = value.count('\n') + 1
            need = lines * size * 1.2 + (6 if parent != '1' else 8)
            if 'verticalAlign=top' in style and parent == '1' and '_b' not in cid:
                need = size * 1.2 * (value.count('\n') + 1) + 8
            if need > h + 0.5 and 'rhombus' not in style:
                self.overflow.append((cid, round(need), h))
        self.cells.append(f'<mxCell id="{cid}" value="{_v(value)}" style="{style}" vertex="1" parent="{parent}">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

    def box(self, cid, x, y, w, h, title, body='', kind='data', shape='rounded=1;arcSize=8;', tsize=12, bsize=10, bold=True):
        fill, stroke = PALETTE[kind]
        common = f'fontFamily={FONT};html=0;whiteSpace=wrap;strokeColor={stroke};fillColor={fill};'
        if body:
            ts, bs = tsize * FONT_SCALE, bsize * FONT_SCALE          # sizes as rendered (_cell applies the scale)
            tlines = wrap(title, w - 10, ts).count('\n') + 1
            blines = wrap(body, w - 14, bs).count('\n') + 1
            title_h = tlines * ts * 1.2
            needed = title_h + 4 + blines * bs * 1.2 + 6
            if needed > h:
                self.overflow.append((cid, round(needed), h))
            top = max(3, int((h - needed) // 2))       # centre title + body vertically in the box
            self._cell(cid, title, f'{shape}{common}fontSize={tsize};fontStyle={1 if bold else 0};verticalAlign=top;spacingTop={top};', x, y, w, h)
            body_y = int(top + title_h + 4)
            self._cell(cid + '_b', body, f'text;fontFamily={FONT};html=0;fontSize={bsize};align=center;verticalAlign=top;'
                       f'strokeColor=none;fillColor=none;', 2, body_y, w - 4, max(14, h - body_y - 2), parent=cid)
        else:
            self._cell(cid, title, f'{shape}{common}fontSize={tsize};fontStyle={1 if bold else 0};verticalAlign=middle;', x, y, w, h)
        self.boxes[cid] = (x, y, w, h)

    def diamond(self, cid, x, y, w, h, text, kind='choke'):
        self.box(cid, x, y, w, h, text, kind=kind, shape='rhombus;', tsize=10, bold=False)

    def io(self, cid, x, y, w, h, title, body='', kind='data'):
        self.box(cid, x, y, w, h, title, body, kind, shape='shape=parallelogram;perimeter=parallelogramPerimeter;size=0.08;')

    def db(self, cid, x, y, w, h, title, body='', kind='store'):
        self.box(cid, x, y, w, h, title, body, kind, shape='shape=cylinder3;boundedLbl=1;size=8;')

    def group(self, cid, x, y, w, h, title, kind='store', dashed=True):
        fill, stroke = PALETTE[kind]
        self._cell(cid, title, f'rounded=1;arcSize=3;fontFamily={FONT};html=0;fontSize=12;fontStyle=1;verticalAlign=top;align=left;'
                   f'spacingLeft=8;spacingTop=2;strokeColor={stroke};fillColor=none;{"dashed=1;" if dashed else ""}', x, y, w, h)
        self.boxes[cid] = (x, y, w, h, 'group')

    def text(self, cid, x, y, w, h, text, size=10, italic=False, align='center', bold=False, color='#333333'):
        style = (f'text;fontFamily={FONT};html=0;whiteSpace=wrap;fontSize={size};align={align};verticalAlign=middle;fontColor={color};'
                 f'fontStyle={(1 if bold else 0) + (2 if italic else 0)};strokeColor=none;fillColor=none;')
        self._cell(cid, text, style, x, y, w, h)
        self.boxes[cid] = (x, y, w, h, 'text')

    def note(self, cid, x, y, w, h, text, kind='store'):
        fill, stroke = PALETTE[kind]
        self._cell(cid, text, f'shape=note;size=12;fontFamily={FONT};html=0;whiteSpace=wrap;fontSize=10;fontStyle=2;'
                   f'fillColor=#ffffff;strokeColor={stroke};align=left;spacingLeft=6;', x, y, w, h)
        self.boxes[cid] = (x, y, w, h)

    def legend(self, x, y, kinds, per_row=6, cell_w=160):
        for i, k in enumerate(kinds):
            cx, cy = x + (i % per_row) * cell_w, y + (i // per_row) * 22
            fill, stroke = PALETTE[k]
            self._cell(f'lg_{k}', '', f'rounded=1;fillColor={fill};strokeColor={stroke};', cx, cy + 3, 16, 12)
            self.text(f'lgt_{k}', cx + 20, cy, cell_w - 24, 18, LEGEND_TEXT[k], size=10, align='left')

    # ---------------------------------------------------------------- edges
    def edge(self, s, t, label='', exit=None, entry=None, points=(), dashed=False, color='#555555', width=1.2, end='block'):
        style = (f'edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;html=0;fontFamily={FONT};fontSize={round(10 * FONT_SCALE, 1)};endArrow={end};'
                 f'endSize=6;strokeColor={color};strokeWidth={width};labelBackgroundColor=#ffffff;' + ('dashed=1;' if dashed else ''))
        if exit:
            style += f'exitX={exit[0]};exitY={exit[1]};exitDx=0;exitDy=0;'
        if entry:
            style += f'entryX={entry[0]};entryY={entry[1]};entryDx=0;entryDy=0;'
        pts = ''.join(f'<mxPoint x="{px}" y="{py}"/>' for px, py in points)
        geo = f'<mxGeometry relative="1" as="geometry">{"<Array as=" + chr(34) + "points" + chr(34) + ">" + pts + "</Array>" if pts else ""}</mxGeometry>'
        self.edges.append(f'<mxCell id="edge_{len(self.edges)}" value="{_v(label)}" style="{style}" edge="1" parent="1" source="{s}" target="{t}">{geo}</mxCell>')

    # ---------------------------------------------------------------- checks / output
    def overlaps(self):
        """Pairs of top-level shapes whose rectangles intersect (containment by a group is allowed)."""
        items = list(self.boxes.items())
        bad = []
        for i, (a, ra) in enumerate(items):
            for b, rb in items[i + 1:]:
                ax, ay, aw, ah = ra[:4]
                bx, by, bw, bh = rb[:4]
                if ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah:
                    a_in_b = bx <= ax and by <= ay and ax + aw <= bx + bw and ay + ah <= by + bh
                    b_in_a = ax <= bx and ay <= by and bx + bw <= ax + aw and by + bh <= ay + ah
                    if (a_in_b and len(rb) == 5 and rb[4] == 'group') or (b_in_a and len(ra) == 5 and ra[4] == 'group'):
                        continue
                    bad.append((a, b))
        return bad

    def xml(self):
        return (f'<mxfile host="app.diagrams.net"><diagram id="{self.name}" name="{self.name}"><mxGraphModel dx="{self.width}" '
                f'dy="{self.height}" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" '
                f'pageScale="1" pageWidth="{self.width}" pageHeight="{self.height}" background="#ffffff" math="0" shadow="0"><root>'
                '<mxCell id="0"/><mxCell id="1" parent="0"/>' + ''.join(self.cells) + ''.join(self.edges) +
                '</root></mxGraphModel></diagram></mxfile>')

    def stats(self):
        n_nodes = sum(1 for c in self.cells if 'vertex="1"' in c and not c.split('id="')[1].startswith(('lg_', 'lgt_'))
                      and '_b"' not in c.split(' value=')[0])
        return {'nodes': n_nodes, 'edges': len(self.edges), 'overflow': self.overflow}

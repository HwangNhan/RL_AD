
# ---------------------------------------------------------------- figures (v3.4): every page A4 portrait
FIGDIR.mkdir(exist_ok=True)
for key in ('fig5_6_counterfactual', 'fig5_2_task_q_minus_dijkstra', 'fig5_8_technique_risk', 'fig5_5_demo_methods', 'figB_schedules_full'):
    shutil.copyfile(A1 / f'report/output_v3/build/figures/{key}.png', FIGDIR / f'{key}.png')
BD.FIGDIR = str(FIGDIR)
PORTRAIT = A1 / 'report/drawio/figures_portrait'
EXPORT = json.loads((PORTRAIT / 'export.json').read_text(encoding='utf8').split('\n', 0)[0][(PORTRAIT / 'export.json').read_text(encoding='utf8').index('{'):])
TEXT_W, TEXT_H = 15.92, 24.62           # A4 portrait text area (2.54 cm margins)
MAX_H = TEXT_H - 2.4                    # room for a two-line caption
from PIL import Image  # noqa: E402

_orig_figure = BD.Emitter.figure


def _picture(self, path, w_px, h_px):
    width = min(TEXT_W, MAX_H * w_px / h_px)
    p = self.para()
    BD.fmt_par(p, after=2, before=6, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    p.add_run().add_picture(str(path), width=Cm(width))
    return width


def figure(self, cap, key):
    """Diagrams use their portrait versions (report/drawio/figures_portrait, exported by diagrams.net at 300 DPI); charts keep
    the Figure-QA PNG; no section is ever landscape."""
    if key == 'arch_panels':
        return arch_panels(self, cap)
    if not key.startswith('qa_'):
        return _orig_figure(self, cap, key)
    name = key[3:]
    if name.startswith('fig'):
        stem = name if name == 'fig11_physical_architecture' else name + '_p'
        css = EXPORT[stem]
        path = PORTRAIT / f'{stem}.png'
        width = _picture(self, path, css['cssWidthPx'], css['cssHeightPx'])
        body_pt = round(13.5 * 0.75 * width / (css['cssWidthPx'] * 2.54 / 96), 2)
        LOG.append({'figure': stem, 'orientation': 'portrait', 'widthCm': round(width, 2),
                    'heightCm': round(width * css['cssHeightPx'] / css['cssWidthPx'], 2), 'bodyPt': body_pt})
    else:
        path = A1 / f'report/charts/output/{name}.png'
        w_px, h_px = Image.open(path).size
        width = _picture(self, path, w_px, h_px)
        LOG.append({'figure': name, 'orientation': 'portrait', 'widthCm': round(width, 2), 'heightCm': round(width * h_px / w_px, 2)})
    self.caption(cap)


PANELS = [('a', 'arch_overall_panel_a', '(1 of 3): (a) ingestion and dataset-wide task selection'),
          ('b', 'arch_overall_panel_b', '(2 of 3): (b) finite-horizon MDP, T2 and the comparison methods'),
          ('c', 'arch_overall_panel_c', '(3 of 3): (c) policy hotspots, exact choke verification and result delivery')]


def _panel_caption(self, num, letter, text, repeat):
    """Caption 'Figure N(x). text' in the Caption style; panel (a) advances the SEQ counter, (b) and (c) repeat it (\\c), so all
    three panels carry the same figure number and appear in the List of Figures."""
    from docx.oxml import OxmlElement as _E
    p = self.para('Caption')
    p.add_run('Figure ')
    fb = _E('w:fldChar'); fb.set(qn('w:fldCharType'), 'begin')
    it = _E('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = f' SEQ Figure \\r {num} \\* ARABIC ' if repeat else ' SEQ Figure \\* ARABIC '
    fs = _E('w:fldChar'); fs.set(qn('w:fldCharType'), 'separate')
    fe = _E('w:fldChar'); fe.set(qn('w:fldCharType'), 'end')
    for child in (fb, it, fs):
        p.add_run()._r.append(child)
    p.add_run(str(num))
    p.add_run()._r.append(fe)
    p.add_run(f'({letter}). Detailed logical architecture of RL-ADPath {text}')
    for rr in p.runs:
        rr.italic = True
        rr.font.size = Pt(11)
        rr.font.name = BD.FONT
    BD.fmt_par(p, after=10, before=4, align=WD_ALIGN_PARAGRAPH.CENTER)


def arch_panels(self, cap):
    num = re.match(r'^Figure ([0-9]+):', self.T(cap)).group(1)
    for k, (letter, stem, text) in enumerate(PANELS):
        css = EXPORT[stem]
        if k:
            brk = self.para()
            brk.paragraph_format.page_break_before = True
            BD.fmt_par(brk, after=0, before=0, line=0.6)
        width = _picture(self, PORTRAIT / f'{stem}.png', css['cssWidthPx'], css['cssHeightPx'])
        _panel_caption(self, num, letter, text, repeat=bool(k))
        LOG.append({'figure': f'{stem} (Figure {num}({letter}))', 'orientation': 'portrait', 'widthCm': round(width, 2),
                    'heightCm': round(width * css['cssHeightPx'] / css['cssWidthPx'], 2),
                    'bodyPt': round(13.5 * 0.75 * width / (css['cssWidthPx'] * 2.54 / 96), 2)})


BD.Emitter.figure = figure


# ---------------------------------------------------------------- v3.5: logical architecture = the source PNG, byte for byte
ARCH_SRC = A1 / 'report/figures_final/diagrams/png/RL_ADPath_Overall_Architecture_v4.drawio.png'
ARCH_SHA = 'ac2096236aa69e6b341b09e3e63631b076bc6de18f1a848a435eec0a3f9bbfbc'
import hashlib as _hl  # noqa: E402
assert _hl.sha256(ARCH_SRC.read_bytes()).hexdigest() == ARCH_SHA, 'source PNG changed'
CROPS = [('a', A1 / 'report/figures_final/diagrams/png/arch_v4_crop_a.png', 'Enlarged original view of ingestion and dataset-wide task selection.'),
         ('b', A1 / 'report/figures_final/diagrams/png/arch_v4_crop_b.png', 'Enlarged original view of the finite-horizon MDP, T2 and comparison methods.'),
         ('c', A1 / 'report/figures_final/diagrams/png/arch_v4_crop_c.png', 'Enlarged original view of policy hotspots, exact choke verification and result delivery.')]
CROP_MAX_H = TEXT_H - 1.8               # one-line caption


def _panel_caption(self, num, letter, text, repeat):
    """'Figure N(x). text' in the Caption style; panel (a) advances the SEQ counter, (b) and (c) repeat it (\\r N), so all three
    panels carry the same figure number and appear in the List of Figures."""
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
    p.add_run(f'({letter}). {text}')
    for rr in p.runs:
        rr.italic = True
        rr.font.size = Pt(11)
        rr.font.name = BD.FONT
    BD.fmt_par(p, after=10, before=4, align=WD_ALIGN_PARAGRAPH.CENTER)


def arch_full(self, cap):
    """Figure 19: the source PNG itself (python-docx stores the file bytes unchanged), full text width, original aspect ratio."""
    w_px, h_px = Image.open(ARCH_SRC).size
    p = self.para()
    BD.fmt_par(p, after=2, before=6, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
    p.add_run().add_picture(str(ARCH_SRC), width=Cm(TEXT_W))
    self.caption(cap)
    LOG.append({'figure': 'RL_ADPath_Overall_Architecture_v4.drawio.png (byte-identical)', 'sha256': ARCH_SHA,
                'widthCm': TEXT_W, 'heightCm': round(TEXT_W * h_px / w_px, 2)})


def arch_crops(self, cap):
    num = re.match(r'^Figure ([0-9]+):', self.T(cap)).group(1)
    for k, (letter, path, text) in enumerate(CROPS):
        w_px, h_px = Image.open(path).size
        width = min(TEXT_W, CROP_MAX_H * w_px / h_px)
        p = self.para()
        BD.fmt_par(p, after=2, before=0, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
        p.paragraph_format.page_break_before = True
        p.add_run().add_picture(str(path), width=Cm(width))
        _panel_caption(self, num, letter, text, repeat=bool(k))
        LOG.append({'figure': f'crop {letter} (Figure {num}({letter}))', 'cropPx': [w_px, h_px], 'widthCm': round(width, 2),
                    'heightCm': round(width * h_px / w_px, 2), 'scaleVsFullFigure': round((width / w_px) / (TEXT_W / 1542), 2)})


_fig_v34 = figure


def figure(self, cap, key):  # noqa: F811
    if key == 'arch_full':
        return arch_full(self, cap)
    if key == 'arch_crops':
        return arch_crops(self, cap)
    assert key != 'arch_panels', 'redrawn panels are no longer used'
    return _fig_v34(self, cap, key)


# "Figures 9.?oc(a)-(c)": the plural form is not mapped by build_docx.apply_maps
_orig_apply_maps = BD.apply_maps


def _apply_maps(t, tmap, fmap, rmap, amap=None):
    t = re.sub(r'Figures ' + BD.LAB, lambda m: 'Figures ' + fmap.get(m.group(1), m.group(1)), t)
    return _orig_apply_maps(t, tmap, fmap, rmap, amap)


BD.apply_maps = _apply_maps
BD.Emitter.figure = figure

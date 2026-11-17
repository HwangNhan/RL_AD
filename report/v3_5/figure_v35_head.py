
# ---------------------------------------------------------------- figures (v3.4): every page A4 portrait
FIGDIR.mkdir(exist_ok=True)
for key in ('fig5_6_counterfactual', 'fig5_2_task_q_minus_dijkstra', 'fig5_8_technique_risk', 'fig5_5_demo_methods', 'figB_schedules_full'):
    shutil.copyfile(A1 / f'report/figures_final/charts/png/{key}.png', FIGDIR / f'{key}.png')
BD.FIGDIR = str(FIGDIR)
PORTRAIT = A1 / 'report/figures_final/diagrams/png'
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
    """Diagrams use their portrait versions (report/figures_final/diagrams, exported by diagrams.net at 300 DPI); charts keep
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
        path = A1 / f'report/figures_final/charts/png/{name}.png'
        w_px, h_px = Image.open(path).size
        width = _picture(self, path, w_px, h_px)
        LOG.append({'figure': name, 'orientation': 'portrait', 'widthCm': round(width, 2), 'heightCm': round(width * h_px / w_px, 2)})
    self.caption(cap)



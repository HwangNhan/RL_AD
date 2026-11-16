"""Build report/FIGURE_QA.docx: every report figure on its own page, with the page size, margins, fonts and Caption style
of report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx (the template is opened, its body emptied, styles kept).

Each figure is inserted as SVG (Office svgBlip extension) with its 300-DPI PNG as fallback, aspect ratio kept, centred,
caption below, picture and caption kept on one page. Writes report/figure_qa/qa_layout.json with the inserted sizes and the
effective text size in Word (pt) computed from the SVG's own px sizes. Run from A1."""
import copy
import json
import re
import sys
from pathlib import Path

import docx
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from lxml import etree

sys.path.insert(0, 'report/drawio')
import figkit  # noqa: E402

TEMPLATE = 'report/RL_ADPath_Capstone_Report_v3_1_Automatic_Overview.docx'
OUT = Path('report/FIGURE_QA.docx')
PX_CM = 2.54 / 96
FIG = json.loads(Path('report/drawio/figures/FIGURES.json').read_text(encoding='utf8'))
S = figkit.FONT_SCALE
DIAGRAM_FONTS = {'body': 10 * S, 'title': 12 * S, 'smallest': 10 * S}          # px in the drawio SVGs
CHART_FONTS = {'body': 13, 'title': 15, 'smallest': 12.5}                        # px in the chart SVGs

ITEMS = [(name, f'report/drawio/figures/{name}', meta['section'], meta['caption'], 'diagram')
         for name, meta in FIG.items() if name != 'fig11_physical_architecture']
CHART_CAPTIONS = {
    'chart01_expected_return_by_profile': ('§4.5.1', 'Mean expected return by profile in the registered study (C5 and T2 on the same 615 '
                                           'identities; Dijkstra and the historical Topology Greedy baseline; DP optimum). FULL: n = 1, descriptive only.'),
    'chart02_dp_gap': ('§4.6.2', 'Mean DP gap of C5 and T2 by profile and over all 41 tasks (lower is better).'),
    'chart03_seed_variability': ('§4.6.4', 'Mean standard deviation of the learned return across the five seeds, C5 versus T2.'),
    'chart04_tasks_equal_to_dp': ('§4.6.3', 'Number of tasks whose mean equals the DP optimum (tolerance 10⁻⁹), C5 versus T2.'),
    'chart05_t2_vs_c5_wdl': ('§4.6.1', 'T2 versus C5 at the task level: wins, draws and losses (tolerance 10⁻⁹).'),
}
ITEMS += [(n, f'report/charts/output/{n}', sec, cap, 'chart') for n, (sec, cap) in CHART_CAPTIONS.items()]
SVG_EXT = '{96DAC541-7B7A-43D3-8B79-37D633B846F1}'
ASVG = 'http://schemas.microsoft.com/office/drawing/2016/SVG/main'


def svg_size(path):
    head = Path(path).read_text(encoding='utf8')[:600]
    w = float(re.search(r'\swidth="([\d.]+)"', head).group(1))
    h = float(re.search(r'\sheight="([\d.]+)"', head).group(1))
    return w, h


doc = docx.Document(TEMPLATE)
body = doc.element.body
last_sect = body.find(qn('w:sectPr'))
for child in list(body):
    if child is not last_sect:
        body.remove(child)
base = doc.sections[0]
margin = {k: getattr(base, k) for k in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin', 'header_distance', 'footer_distance')}
A4_W, A4_H = base.page_width, base.page_height
layout = []
for i, (name, stem, section, caption, kind) in enumerate(ITEMS):
    w_px, h_px = svg_size(stem + '.svg')
    landscape = kind == 'diagram'                      # every diagram is 1000 px wide: portrait would put body text near 5.6 pt
    sec = doc.sections[0] if i == 0 else doc.add_section(WD_SECTION.NEW_PAGE)
    sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = (A4_H, A4_W) if landscape else (A4_W, A4_H)
    for k, v in margin.items():
        setattr(sec, k, v)
    text_w = (sec.page_width - sec.left_margin - sec.right_margin) / 360000
    text_h = (sec.page_height - sec.top_margin - sec.bottom_margin) / 360000
    max_h = text_h - 1.7                               # metadata line + caption
    width = min(text_w, max_h * w_px / h_px)
    height = width * h_px / w_px
    scale = width / (w_px * PX_CM)
    fonts = DIAGRAM_FONTS if kind == 'diagram' else CHART_FONTS
    pt = {k: round(v * scale * 0.75, 1) for k, v in fonts.items()}
    meta = doc.add_paragraph()
    meta.paragraph_format.space_after = Pt(4)
    r = meta.add_run(f'QA {i + 1:02d} · {name}.svg · {section} · {"landscape" if landscape else "portrait"} · inserted '
                     f'{width:.2f} × {height:.2f} cm · text in Word ≈ body {pt["body"]} pt, title {pt["title"]} pt, smallest {pt["smallest"]} pt')
    r.font.size = Pt(9)
    pic = doc.add_paragraph()
    pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic.paragraph_format.keep_with_next = True
    pic.paragraph_format.space_after = Pt(4)
    run = pic.add_run()
    run.add_picture(stem + '.png', width=Cm(width))
    # SVG as the primary image (svgBlip), PNG kept as the fallback
    part = Part(PackURI(f'/word/media/figqa_{i + 1:02d}.svg'), 'image/svg+xml', Path(stem + '.svg').read_bytes(), doc.part.package)
    rid = doc.part.relate_to(part, RT.IMAGE)
    blip = run._r.xpath('.//a:blip')[0]
    ext_lst = etree.SubElement(blip, qn('a:extLst'))
    ext = etree.SubElement(ext_lst, qn('a:ext'))
    ext.set('uri', SVG_EXT)
    svg_blip = etree.SubElement(ext, f'{{{ASVG}}}svgBlip', nsmap={'asvg': ASVG})
    svg_blip.set(qn('r:embed'), rid)
    cap = doc.add_paragraph(style='Caption')
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.add_run(f'Figure {i + 1}. {caption}')
    layout.append({'qa': i + 1, 'file': name + '.svg', 'kind': kind, 'section': section, 'caption': caption,
                   'orientation': 'landscape' if landscape else 'portrait', 'svgPx': [w_px, h_px],
                   'insertedCm': [round(width, 2), round(height, 2)], 'textAreaCm': [round(text_w, 2), round(text_h, 2)],
                   'scale': round(scale, 4), 'textPt': pt, 'heightLimited': width < text_w - 0.01})
doc.save(OUT)
Path('report/figure_qa').mkdir(exist_ok=True)
Path('report/figure_qa/qa_layout.json').write_text(json.dumps(layout, indent=1, ensure_ascii=False), encoding='utf8')
for row in layout:
    print(row['qa'], row['file'], row['orientation'], row['insertedCm'], row['textPt'], 'height-limited' if row['heightLimited'] else '')

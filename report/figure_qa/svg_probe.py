"""Probe: does Word render the SVG (svgBlip) or the PNG fallback? The fallback here is a blank white PNG, so any drawing in
the exported PDF can only come from the SVG. Writes report/figure_qa/svg_probe.docx. Run from A1."""
import io
import sys
from pathlib import Path

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import Part
from docx.oxml.ns import qn
from docx.shared import Cm
from lxml import etree
from PIL import Image

svg = Path(sys.argv[1] if len(sys.argv) > 1 else 'report/drawio/figures/fig08_exact_choke_verification.svg')
doc = docx.Document()
buf = io.BytesIO()
Image.new('RGB', (100, 60), 'white').save(buf, 'PNG')
buf.seek(0)
run = doc.add_paragraph().add_run()
run.add_picture(buf, width=Cm(15))
part = Part(PackURI('/word/media/probe.svg'), 'image/svg+xml', svg.read_bytes(), doc.part.package)
rid = doc.part.relate_to(part, RT.IMAGE)
blip = run._r.xpath('.//a:blip')[0]
ext = etree.SubElement(etree.SubElement(blip, qn('a:extLst')), qn('a:ext'))
ext.set('uri', '{96DAC541-7B7A-43D3-8B79-37D633B846F1}')
ASVG = 'http://schemas.microsoft.com/office/drawing/2016/SVG/main'
etree.SubElement(ext, f'{{{ASVG}}}svgBlip', nsmap={'asvg': ASVG}).set(qn('r:embed'), rid)
doc.save('report/figure_qa/svg_probe.docx')
print('ok')

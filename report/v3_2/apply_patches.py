"""Re-create report/v3_2/md from report/output_v3 (the v3.1 Markdown sources, read only) and apply the v3.2 patches in order.
Run from A1: python report/v3_2/apply_patches.py"""
import importlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / 'output_v3'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'patches'))
MD = HERE / 'md'
MD.mkdir(exist_ok=True)
for name in ['CHAPTER_1_DRAFT.md', 'CHAPTER_2_DRAFT.md', 'CHAPTER_3_DRAFT.md', 'CHAPTER_4_DRAFT.md', 'CHAPTER_5_DRAFT.md',
             'CHAPTER_6_DRAFT.md', 'APPENDIX_DRAFT.md']:
    shutil.copyfile(SRC / name, MD / name)
import mdpatch  # noqa: E402

for mod in ['p1_ch1_ch2', 'p2_ch3', 'p3_ch3b', 'p4_ch4', 'p5_ch5', 'p6_ch6', 'p7_app', 'p8_xref', 'p9_condense', 'p10_trim']:
    if (HERE / 'patches' / f'{mod}.py').exists():
        importlib.import_module(mod)
        print('applied', mod)
mdpatch.save_log(HERE / 'patch_log.json')
print('changes logged:', len(mdpatch.LOG))

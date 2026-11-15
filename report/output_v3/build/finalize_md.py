"""Rewrite the chapter Markdown files with the final table/figure/algorithm/citation numbers used in the Word files.
The reference lists (refs_final.py: academic [11]-[24] and artifacts [A1]-[A14]) are frozen and are NOT rewritten here.
Idempotent."""
import os
import sys

import build_docx as B

sys.stdout.reconfigure(encoding='utf-8')
all_blocks = [B.read_blocks(p) for p in B.CHAPTERS]
tmap, fmap, amap = B.build_maps(all_blocks)
rmap = B.ref_order(all_blocks)
assert all(k == v for k, v in rmap.items()), rmap  # numbering of the academic references is frozen
for p in B.CHAPTERS:
    s = open(p, encoding='utf8').read()
    out, in_code = [], False
    for line in s.split('\n'):
        if line.strip().startswith('```'):
            in_code = not in_code
            out.append(line)
            continue
        out.append(line if (in_code or line.strip().startswith('$$')) else B.apply_maps(line, tmap, fmap, rmap, amap))
    open(p, 'w', encoding='utf8').write('\n'.join(out))
print('markdown synchronised; tables', len(tmap), 'figures', len(fmap), 'algorithms', len(amap))

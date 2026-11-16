"""One-off patch of make_figures_portrait.py: new panel (c) layout, inner routes in fig08/fig11, single-label cylinders,
direct 'AD facts' edge in panel (a)."""
from pathlib import Path

p = Path(__file__).with_name('make_figures_portrait.py')
s = p.read_text(encoding='utf8')
i = s.index('# ---- panel (c)')
j = s.index('# ------------------------------------------------------------ write')
s = s[:i] + Path(r'C:\Users\NGUYEN~1\AppData\Local\Temp\panel_c.txt').read_text(encoding='utf8') + '\n' + s[j:]
L = s.split('\n')


def find(prefix):
    k = [n for n, line in enumerate(L) if line.startswith(prefix)]
    assert len(k) == 1, prefix
    return k[0]


k = find("f.box('pf', 350, 225, 270, 75,"); L[k] = L[k].replace('270, 75,', '235, 75,', 1)
k = find("f.box('vc', 350, 330, 270, 55,"); L[k] = L[k].replace('270, 55,', '235, 55,', 1)
k = find("f.box('inc', 350, 410, 270, 70,"); L[k] = L[k].replace('270, 70,', '235, 70,', 1)
k = find("f.edge('pf', 'inc',"); L[k] = L[k].replace('(632, 262), (632, 445)', '(605, 262), (605, 445)')
k = find("P.edge('adm', 'dc',"); L[k] = "P.edge('adm', 'dc', exit=L, entry=L, points=[(6, 820), (6, 87)], dashed=True)"
k = [n for n, line in enumerate(L) if "'reviews remediation; changes ACL" in line][0]
L[k] = L[k].replace("'reviews remediation; changes ACL, group, GPO or session configuration; re-collects with SharpHound and re-uploads a new snapshot'",
                    "'reviews remediation; manually changes ACL, group, GPO or session configuration; re-collects with SharpHound and "
                    "re-uploads a new snapshot (dashed arrow back to the lab)'")
k = find("P.db('ds',"); L[k] = "P.db('ds', 30, 670, 280, 80, 'Dataset and result stores: SHA-256 digests, provenance', '', 'store')"
k = find("A.edge('slice', 'scope', 'AD facts'"); L[k] = "A.edge('slice', 'scope', 'AD facts', exit=D, entry=(0.177, 0), color='#9673a6', width=2)"
p.write_text('\n'.join(L), encoding='utf8', newline='\n')
print('patched')

"""v3.5 Markdown edits (diagram fix only): Appendix A.3 (Figure 19 = source PNG, Figure 20(a)-(c) = crops), the Section 3.2.2
pointer, and the Section 3.2.1 physical-deployment paragraph (collection host, analysis workstation). No number changes."""
import json
from pathlib import Path

MD = Path(__file__).parent / 'md'
log = []


def rep(name, old, new):
    p = MD / name
    s = p.read_text(encoding='utf8')
    assert s.count(old) == 1, (name, old[:60], s.count(old))
    p.write_text(s.replace(old, new), encoding='utf8', newline='\n')
    log.append({'file': name, 'old': old, 'new': new})


A3_OLD_START = 'Figure 9.?ov(a)–(c) presents the detailed logical architecture in three portrait panels.'
s = (MD / 'APPENDIX_DRAFT.md').read_text(encoding='utf8')
i = s.index(A3_OLD_START)
j = s.index('![Figure 9.?ov: Detailed logical architecture of RL-ADPath](fig:arch_panels)') + \
    len('![Figure 9.?ov: Detailed logical architecture of RL-ADPath](fig:arch_panels)')
A3_NEW = (
    'Figure 9.?ov presents the complete logical architecture in its original form. Because the full architecture contains six '
    'phases and many cross-phase connections, Figures 9.?oc(a)–(c) provide enlarged portrait views. The full-resolution PNG and '
    'editable Draw.io source are delivered with the report.\n\n'
    '![Figure 9.?ov: Complete logical architecture of RL-ADPath](fig:arch_full)\n\n'
    'Figure 9.?oc(a)–(c) are rectangular crops of the same PNG, printed at a uniform scale with no other change; adjacent crops '
    'overlap slightly so that arrows crossing a phase boundary stay visible. The arrow labeled “task” leaves panel (a) and '
    'continues in panel (b); the arrows labeled “occupancy” and “same environment” leave panel (b) and continue in panel (c). '
    'Figure 9.?ov is the logical architecture, not the physical architecture, which is Figure 3.?ph. The delivered files are '
    '`RL_ADPath_Overall_Architecture_v4.drawio.png` and `RL_ADPath_Overall_Architecture_v4.drawio`.\n\n'
    '![Figure 9.?oc: Enlarged original views of the logical architecture](fig:arch_crops)')
log.append({'file': 'APPENDIX_DRAFT.md', 'old': s[i:j], 'new': A3_NEW})
(MD / 'APPENDIX_DRAFT.md').write_text(s[:i] + A3_NEW + s[j:], encoding='utf8', newline='\n')

rep('CHAPTER_3_DRAFT.md',
    'A detailed view of the six phases is provided in Appendix A, Figure 9.?ov(a)–(c); the full-resolution PNG and the editable '
    'Draw.io file are delivered with the report.',
    'The complete logical architecture is shown in Appendix A, Figure 9.?ov, with enlarged views of its six phases in '
    'Figures 9.?oc(a)–(c); the full-resolution PNG and the editable Draw.io file are delivered with the report.')
rep('CHAPTER_3_DRAFT.md',
    'The controlled AD lab contains a Windows Server domain controller (AD DS) and domain-joined Windows clients, with their '
    'directory objects, group memberships, ACLs, GPOs and sessions; SharpHound runs there with a domain account authorized for '
    'the lab. The ZIP file crosses the transfer boundary as data only. On the analysis workstation, the frontend,',
    'The controlled lab network contains a Windows Server domain controller (AD DS) and authorized domain-joined Windows clients, '
    'with their directory objects, group memberships, ACLs, GPOs and sessions. SharpHound runs on a domain-joined Windows '
    'collection host under an authorized domain account, queries the domain controller and the authorized clients, and produces '
    'the ZIP snapshot. The ZIP is uploaded to the analysis workstation as data only; no action is run against the live domain. '
    'The analysis workstation is one host: on it, the frontend,')
(Path(__file__).parent / 'patch_log_v35.json').write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding='utf8')
print('patched', len(log))

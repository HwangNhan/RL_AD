"""v3.4 Markdown edits (report/v3_4/md, copied from v3.3): physical architecture text and figure, Figure 18(a)-(c) references,
appendix wording, Demo3 deep-analysis table split into (a)/(b). Every replacement must match exactly once; changes are logged."""
import json
from pathlib import Path

MD = Path(__file__).with_name('md')
LOG = []


def rep(name, old, new, note):
    p = MD / name
    s = p.read_text(encoding='utf8')
    assert s.count(old) == 1, (name, old[:80], s.count(old))
    p.write_text(s.replace(old, new), encoding='utf8', newline='\n')
    LOG.append({'file': name, 'note': note})


rep('CHAPTER_3_DRAFT.md',
    '''The physical topology of the final lab deployment has not yet been confirmed for this report. No topology is therefore drawn, and no host, address, network segment or deployment location is stated. The method fixes only the roles. Data collection is the only interaction with the lab: SharpHound, run with a domain account on a collection host, queries the directory and the sessions of the domain-joined machines, and its output is transferred as a ZIP archive to an analysis workstation. After collection, RL training, policy evaluation and choke verification run offline and do not execute attack techniques against the live lab or any production system.

[PHYSICAL ARCHITECTURE FIGURE TO BE INSERTED AFTER FINAL LAB DEPLOYMENT CONFIRMATION]''',
    '''The deployment is separated into a controlled AD collection environment and an offline analysis environment. SharpHound collects directory and session information from the authorized lab and exports a ZIP snapshot. RL-ADPath receives only this snapshot; graph construction, policy training, exact evaluation and choke verification are performed offline. The system does not execute attack techniques or apply remediation to the live directory. Any remediation and subsequent re-collection are performed manually by the administrator.

Figure 3.?ph shows the deployment by role. The controlled AD lab contains a Windows Server domain controller (AD DS) and domain-joined Windows clients, with their directory objects, group memberships, ACLs, GPOs and sessions; SharpHound runs there with a domain account authorized for the lab. The ZIP file crosses the transfer boundary as data only. On the analysis workstation, the frontend, the FastAPI backend and an isolated, supervised worker build the NetworkX graph and the finite-horizon MDP, run Q-learning T2, Dijkstra, Myopic Greedy and DP, and perform the structural overview and the exact choke verification; datasets and results are stored with SHA-256 digests and exported as JSON, CSV or Markdown. Solid arrows are data flow; dashed arrows are the manual remediation and re-collection by the administrator, outside RL-ADPath. No host name, address or number of machines is part of the method.

![Figure 3.?ph: Physical deployment and data flow of RL-ADPath. SharpHound collection occurs in the controlled AD lab; graph construction, policy evaluation and choke verification run offline on the analysis workstation. Remediation and re-collection are manual administrative activities](fig:qa_fig11_physical_architecture)''',
    'Physical Architecture completed: marker removed, required deployment text, role-based figure (fig11) inserted.')
rep('CHAPTER_3_DRAFT.md',
    'A detailed view of the six phases is given as a technical overview in Appendix A (Figure 9.?ov); the full-resolution PNG and the editable Draw.io file are delivered with the report.',
    'A detailed view of the six phases is provided in Appendix A, Figure 9.?ov(a)–(c); the full-resolution PNG and the editable Draw.io file are delivered with the report.',
    'Reference to the three architecture panels.')
rep('APPENDIX_DRAFT.md', 'are not reproduced here. Available in the accompanying evidence package.',
    'are not reproduced here. These materials are available in the accompanying evidence package.', 'Sentence fragment completed.')
rep('APPENDIX_DRAFT.md',
    '''Figure 9.?ov is the detailed 86-node view of the six phases summarized in Section 3.2.2. At A4 size its labels are too small to read in print; it is included as a technical overview, and the full-resolution PNG and the editable Draw.io file (RL_ADPath_Overall_Architecture_v4) are delivered with the report.

![Figure 9.?ov: Detailed end-to-end logical architecture of RL-ADPath, from SharpHound input and dataset-wide structural survey to per-pair deep analysis, exact choke verification, evidence storage, and report output](fig:arch_overall)''',
    '''Figure 9.?ov(a)–(c) presents the detailed logical architecture in three portrait panels. The panels are derived from the same full-resolution source and preserve the connections among all six phases. Figure 9.?ov is a detailed logical architecture of RL-ADPath: (a) ingestion and dataset-wide task selection; (b) finite-horizon MDP, T2 and the comparison methods; and (c) policy hotspots, exact choke verification and result delivery. Arrows that continue on another panel are labeled “continues to panel (b)” or “From panel (a)”. It is not the physical architecture, which is Figure 3.?ph. The full PNG (`RL_ADPath_Overall_Architecture_v4.png`) and the editable Draw.io file (`RL_ADPath_Overall_Architecture_v4.drawio`) are delivered separately with the report.

![Figure 9.?ov: Detailed logical architecture of RL-ADPath](fig:arch_panels)''',
    'Appendix A.3: three portrait panels, required wording, full artifact names.')
rep('CHAPTER_4_DRAFT.md',
    '''Table 4.?dr: Demo3 deep-analysis results (T2, 200,000 episodes, Q seed 1, manifest 20261104); each block applies to one entry → target pair

| Pair (role) | Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|---|
| RLN3.SVCB (primary choke representative) | Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| | Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| | Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| | DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |
| DUNG.USER (bypass control representative) | Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| | Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| | Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| | DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |''',
    '''Table 4.?dra and Table 4.?drb give the deep-analysis results of the two representatives with the same columns and decimals (T2, 200,000 episodes, Q seed 1, manifest 20261104); each table applies to one entry → target pair.

Table 4.?dra: Demo3 deep-analysis results, primary choke representative RLN3.SVCB → Domain Admins

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 20.0437 | 0.3731 | 0.2744 | 3.553 | 0.3496 |
| Dijkstra | 2.5876 | 0.2180 | 0.3190 | 3.260 | 0.4630 |
| Myopic Greedy | 6.1413 | 0.3327 | 0.4359 | 5.339 | 0.1960 |
| DP | 21.4100 | 0.4171 | 0.3257 | 4.019 | 0.2563 |

Table 4.?drb: Demo3 deep-analysis results, bypass control representative DUNG.USER → Domain Admins

| Method | Return | P(goal) | P(detected) | E[actions] | P(stop) |
|---|---|---|---|---|---|
| Q-learning (T2) | 74.8394 | 0.8363 | 0.1323 | 2.176 | 0.0314 |
| Dijkstra | 49.8554 | 0.6255 | 0.2168 | 1.857 | 0.1577 |
| Myopic Greedy | 63.3881 | 0.7587 | 0.1935 | 2.808 | 0.0001 |
| DP | 74.8435 | 0.8365 | 0.1325 | 2.178 | 0.0310 |''',
    'Demo3 deep-analysis table split into (a) primary and (b) bypass control with identical columns and decimals (values unchanged).')
(MD.parent / 'patch_log_v34.json').write_text(json.dumps(LOG, indent=1, ensure_ascii=False), encoding='utf8')
print(len(LOG), 'changes')

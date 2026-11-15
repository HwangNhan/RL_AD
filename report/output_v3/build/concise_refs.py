"""Citation audit fixes: Chapter 1-2 claim/citation substitutions and verified reference metadata."""
import docx
import re

B = r'C:\Users\NguyenNhan\Desktop\A1\report\output\build'
orig = '\n'.join(p.text for p in docx.Document(r'C:\Users\NguyenNhan\Downloads\Active_Directory_RL_Report.docx').paragraphs)

NEW_SUBS = [
    ('for over 90% of Fortune 1000 enterprises [1, 2].', 'for approximately 90% of Fortune 1000 companies [4].'),
    ('that prioritize paths with the fewest hop counts [2, 5].', 'that prioritize paths with the fewest hop counts [4, 18].'),
    ("However, real-world enterprise AD environments inevitably undergo 'insecure drift' [3].",
     'However, real-world enterprise AD environments accumulate security exceptions and cross-tier misconfigurations over time [7].'),
    ('introduce cross-tier misconfiguration edges [2, 4].', 'introduce cross-tier misconfiguration edges [6, 7].'),
    ("'identity snowball attacks' [1, 5].", "'identity snowball attacks' [1]."),
    ('to measure path length strictly by the number of hops [5, 7].', 'to measure path length strictly by the number of hops [4, 18].'),
    ('(the risk of triggering SOC alerts) [8].', '(the risk of triggering SOC alerts) [4].'),
    ('A 2-hop path that triggers immediate EDR/SIEM detection (e.g., loud DCSync or ticket forging) is far less desirable to a stealthy attacker than a 4-hop path utilizing silent token manipulation or legitimate administrative session hijacking [6, 9].',
     'For example, a short path through a closely monitored technique can be less attractive to a careful attacker than a longer path through less monitored steps.'),
    ('producing fixes that quickly become obsolete as session states fluctuate [5, 8].', 'producing fixes that can become obsolete as session states change [6].'),
    ('Enterprise AD graphs routinely contain tens of thousands of nodes and hundreds of thousands of edges, yielding thousands of redundant shortest paths [2, 4].',
     'Enterprise AD graphs can involve tens of thousands of nodes [3], and a graph collected from a real organization with 125,444 nodes and 1,195,432 edges has been reported [7].'),
    ('in overall network vulnerability [4, 7].', 'in overall network vulnerability [7].'),
    ('which measures distance purely by hop count [2, 5].', 'which measures distance purely by hop count [4, 18].'),
    (' Subsequent industrial tools like GoodHound and PlumHound similarly prioritize vulnerabilities by counting how many shortest paths traverse a given edge, inheriting the same limitations regarding static, hop-centric assumptions [3, 7].', ''),
    ("Goel et al. developed Graph Neural Network (GNN)-approximated Dynamic Programming (GNNDP) and Deep Q-Networks (DQN) to approximate the attacker's value function [4, 6].",
     "Goel et al. approximated the attacker's dynamic program with a neural network and trained reinforcement-learning attackers with Proximal Policy Optimization (PPO) [4, 6], and later proposed a Graph Neural Network-approximated dynamic program (GNNDP) [8]."),
    ('during training [9, 10].', 'during training [9].'),
    ('proposed adaptive human-in-the-loop models (such as Adaptive Path Removal - APR and Feature-based Adaptive Connectivity Testing - F-ACT) to incorporate IT administrator feedback into edge removal workflows, using RL to minimize manual review queries [7, 8].',
     'proposed the Adaptive Path Removal (APR) model, which incorporates IT administrator feedback into edge removal workflows and minimizes the number of manual review steps [7].'),
    ('is #P-hard [4, 6].', 'is #P-hard [4, 18].'),
    ('and transient user session dynamics [2, 5, 9].', 'and transient user session dynamics [4, 6, 18].'),
]
missing = [a[:80] for a, _ in NEW_SUBS if a not in orig]
print('missing in original:', missing)

p = B + r'\ch12_fixes.py'
s = open(p, encoding='utf8').read()
# drop the superseded earlier substitutions that touch the same sentences
for old in ["    ('using RL to minimize manual review queries [7, 8].', 'using RL to minimize manual review queries [7].'),\n",
            "    ('(such as Adaptive Path Removal - APR and Feature-based Adaptive Connectivity Testing - F-ACT)',\n     '(such as Adaptive Path Removal (APR) and Feature-based Adaptive Connectivity Testing (F-ACT))'),\n",
            "    ('inheriting the same limitations regarding static, hop-centric assumptions [3, 7].',\n     'inheriting the same limitations regarding static, hop-centric assumptions.'),\n"]:
    assert old in s, old[:60]
    s = s.replace(old, '')
block = ''.join(f'    ({a!r},\n     {b!r}),\n' for a, b in NEW_SUBS)
s = s.replace('SUBS = [\n', 'SUBS = [\n' + block, 1)
s = s.replace("'• REFERENCES and APPENDICES: The academic references [1]–[24], followed by Appendix A (reproducibility '\n        'record), Appendix B (supplementary figures and interface reference) and Appendix C (source-code traceability).'",
              "'• REFERENCES and APPENDICES: The academic references [1]–[24], followed by Appendix A (reproducibility '\n        'record) and Appendix B (supplementary development results).'")
open(p, 'w', encoding='utf8').write(s)
print('ch12_fixes updated; appendix bullet updated:', 'supplementary development results' in s)

ACC = '(accessed: Nov. 13, 2026)'
CH12 = {
    1: 'J. Dunagan, A. X. Zheng, and D. R. Simon, "Heat-ray: Combating identity snowball attacks using machine learning, combinatorial optimization and attack graphs," in Proc. ACM SIGOPS 22nd Symp. Operating Systems Principles (SOSP \'09), Big Sky, MT, USA, 2009, pp. 305–320, doi: 10.1145/1629575.1629605.',
    2: 'A. Robbins, R. Vazarkar, and R. W. Schroeder, "BloodHound: Six degrees of domain admin," SpecterOps, 2016. [Online]. Available: https://github.com/SpecterOps/BloodHound ' + ACC + '.',
    3: 'M. Guo, M. Ward, A. Neumann, F. Neumann, and H. Nguyen, "Scalable edge blocking algorithms for defending Active Directory style attack graphs," in Proc. AAAI Conf. Artif. Intell., vol. 37, no. 5, 2023, pp. 5649–5656, doi: 10.1609/aaai.v37i5.25701.',
    4: 'D. Goel, M. Ward, A. Neumann, F. Neumann, H. Nguyen, and M. Guo, "Hardening Active Directory graphs via evolutionary diversity optimization-based policies," ACM Trans. Evol. Learn. Optim., vol. 5, no. 3, Art. no. 19, pp. 1–36, Aug. 2025, doi: 10.1145/3688401.',
    5: 'M. Guo, J. Li, A. Neumann, F. Neumann, and H. Nguyen, "Practical fixed-parameter algorithms for defending Active Directory style attack graphs," in Proc. AAAI Conf. Artif. Intell., vol. 36, no. 9, 2022, pp. 9360–9367, doi: 10.1609/aaai.v36i9.21167.',
    6: 'D. Goel, K. Moore, M. Guo, D. Wang, M. Kim, and S. Camtepe, "Optimizing cyber defense in dynamic Active Directories through reinforcement learning," in Computer Security – ESORICS 2024, Lecture Notes in Computer Science. Cham, Switzerland: Springer, 2024, pp. 332–352, doi: 10.1007/978-3-031-70879-4_17.',
    7: 'H. Q. Ngo, M. Guo, and H. X. Nguyen, "Adaptive wizard for removing cross-tier misconfigurations in Active Directory," in Proc. 34th Int. Joint Conf. Artif. Intell. (IJCAI-25), 2025, pp. 7661–7669, doi: 10.24963/ijcai.2025/852.',
    8: 'D. Goel, H. Ahmad, K. Moore, and M. Guo, "Co-evolutionary defence of Active Directory attack graphs via GNN-approximated dynamic programming," arXiv preprint arXiv:2505.11710v2, 2025.',
    9: 'F. Terranova, A. Lahmadi, and I. Chrisment, "Leveraging deep reinforcement learning for cyber-attack paths prediction: Formulation, generalization, and evaluation," in Proc. 27th Int. Symp. Research in Attacks, Intrusions and Defenses (RAID \'24), Padua, Italy, 2024, pp. 1–16, doi: 10.1145/3678890.3678902.',
    10: 'R. S. Sutton and A. G. Barto, Reinforcement Learning: An Introduction, 2nd ed. Cambridge, MA, USA: MIT Press, 2018.',
}
open(B + r'\refs_ch12_verified.py', 'w', encoding='utf8').write('REFS_CH12_VERIFIED = ' + repr(CH12) + '\n')

r = open(B + r'\refs_final.py', encoding='utf8').read()
R = [
    ('Available: URL to be confirmed by the authors (accessed: date to be recorded).\',\n    15',
     'Available: https://bloodhound.specterops.io/resources/edges/overview ' + ACC + '.\',\n    15'),
    ('"SharpHound data collection and permissions," SpecterOps support documentation. [Online]. Available: URL to be confirmed by the authors (accessed: date to be recorded).',
     '"SharpHound data collection and permissions," BloodHound documentation. [Online]. Available: https://bloodhound.specterops.io/collect-data/sharphound-data-permissions ' + ACC + '.'),
    ('https://attack.mitre.org/techniques/T1558/003/ (accessed: date to be recorded).', 'https://attack.mitre.org/techniques/T1558/003/ ' + ACC + '.'),
    ('Biometrics Bulletin, vol. 1, no. 6, pp. 80–83, 1945.\'', 'Biometrics Bulletin, vol. 1, no. 6, pp. 80–83, 1945, doi: 10.2307/3001968.\''),
    ('Scandinavian Journal of Statistics, vol. 6, no. 2, pp. 65–70, 1979.\'', 'Scandinavian Journal of Statistics, vol. 6, pp. 65–70, 1979, doi: 10.2307/4615733.\''),
]
for a, b in R:
    assert a in r, a[:70]
    r = r.replace(a, b)
open(B + r'\refs_final.py', 'w', encoding='utf8').write(r)
print('placeholders left in refs_final:', r.count('to be confirmed'), r.count('to be recorded'))

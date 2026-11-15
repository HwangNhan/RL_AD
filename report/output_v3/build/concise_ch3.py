"""Concision pass, Chapter 3 (no result changed)."""
import re

P = r'C:\Users\NguyenNhan\Desktop\A1\report\output\CHAPTER_3_DRAFT.md'
s = open(P, encoding='utf8').read()

NEW_331 = '''### 3.3.1. Objects and relations

BloodHound represents an Active Directory environment as a directed graph whose nodes include users, groups, computers, domains, organizational units and Group Policy Objects, while edges represent membership, privilege and session relationships [2], [14]. RL-ADPath consumes SharpHound-compatible collections [15] and converts the relevant relationships into a finite-horizon attack model.

The model distinguishes two relation classes. **Action relations**, such as GenericAll, WriteDacl, AddMember, AdminTo and HasSession, represent privileges that an attacker can exercise and therefore become MDP actions. **Supporting relations**, principally MemberOf, describe inherited group membership and determine whether an action is enabled, but are not themselves executed by the attacker [14].

Consequently, MemberOf relations are excluded from the action set, the Q-table, the shortest action distance d*, policy occupancy and choke-point candidates. They remain visible in the task graph because they explain how a principal obtains the rights required for an action.

Figure 2 illustrates this distinction on Demo1. Solid edges are modeled actions, whereas dashed MemberOf edges provide supporting privilege context. Two routes converge before the final AdminTo and HasSession actions leading to the target group.

![Figure 2: Attack-graph semantics on the Demo1 task: modeled actions and MemberOf supporting relations](fig:fig3_0_attack_graph)

'''

TABLE2 = '''Table 2: Action types of the V4 model with their enabling conditions (simplified) and effects

| Action type | Family | Enabling condition (holder in the effective set) | Effect added to the state |
|---|---|---|---|
| ADD_MEMBER | ACL | AddMember, GenericAll, GenericWrite or AddSelf on a group | (member, group) membership |
| CONTROL_OBJECT (user) | ACL | GenericAll, ForceChangePassword or AllExtendedRights on an enabled, not yet controlled user | controlled account |
| CONTROL_OBJECT (computer, LAPS) | ACL / host | ReadLAPSPassword, AllExtendedRights or GenericAll on a computer with LAPS | administered host |
| KEY_CREDENTIAL_ACCESS | ACL | AddKeyCredentialLink on an enabled user or computer | controlled account |
| GRANT_RIGHT | ACL | WriteDacl or Owns, or owner rights after ownership | GenericAll-equivalent right on the target |
| TAKE_OWNERSHIP | ACL | WriteOwner on an object not yet owned or granted | owned object |
| ADMIN_ACCESS | host | AdminTo (local administrators) | administered host |
| HOST_IDENTITY | host | administrator of an enabled computer | computer account controlled |
| SESSION_CREDENTIAL_ACCESS | host / credential | administrator of a computer on which an enabled user has a session (HasSession) | controlled account |
| KERBEROAST | Kerberos | target user enabled with a verified SPN; source is the entry account [16] | controlled account |
| CONTROL_GPO | GPO | GenericAll or GenericWrite on a GPO, or a granted GPO | controlled GPO |
| MODIFY_GPO | GPO | a controlled GPO not yet modified (restricted-groups abstraction) | modified GPO |
| GPO_APPLY_HOST | GPO | a modified GPO whose effective link scope contains an enabled computer | administered host |

A right counts when its holder is in the effective set: the controlled accounts, their membership closure, and the synthetic holder that represents rights granted by the attacker. GPO links respect blocked inheritance unless the link is enforced, and disabled links are skipped.
'''

R = [
    ('Every design element is described from the current implementation and from the locked experimental evidence of the project; Appendix A lists the reproducibility record.',
     'Every design element is described from the current implementation and from the locked experimental evidence of the project; Appendix A lists the reproducibility record. Unless otherwise indicated, figures and tables in this report were produced by the authors.'),
    ('The action model of the system generates 12 action types. They are grouped into three technique families: ACL abuse, Kerberos and host credential access, and GPO abuse. Table 2 lists each type with its family, its target and the effect it adds to the state. The enabling facts of each type are given in Table 11 (Section 4.4.2).',
     'The action model of the system generates 12 action types, grouped into three technique families: ACL abuse, Kerberos and host credential access, and GPO abuse. Table 2 lists each type with its family, its enabling condition and the effect it adds to the state.'),
    ('This is an *action mask*, a technique also used in prior RL work on attack graphs [9]: actions whose preconditions are not met are never offered to any method.',
     'This is an *action mask*: actions whose preconditions are not met are never offered to any method. Action masking has been discussed in deep RL work on attack-path prediction, where it can hinder learning when the validity of an action depends on the order in which nodes are discovered [9]. In RL-ADPath the complete action set of a task is known before training, so the mask is exact.'),
    ('In the registered model, p_f and p_d are drawn independently and uniformly from [0, 0.2] for every stable edge. This range is the “independent” setting of [18].',
     'In the registered model, p_f and p_d are drawn independently and uniformly from [0, 0.2] for every stable edge, the “independent” setting of Goel et al. [4].'),
    ('(Section 4.4.3)', '(Section 4.3.3)'),
    ('(Section 4.7.2)', '(Section 4.5.2)'),
    ('The evaluation algorithm is shown in Algorithm 4 (Section 4.8).', 'The evaluation algorithm is shown in Algorithm 4 (Section 4.6).'),
    ('Algorithm 5 (Section 4.11)', 'Algorithm 5 (Section 4.9)'),
    ('Dijkstra’s algorithm finds a path of minimum total length between two nodes in a graph with non-negative edge lengths [19].',
     'Dijkstra’s algorithm finds a path of minimum total length between two given nodes of a graph whose branch lengths are given [19].'),
]

miss = []
for a, b in R:
    if a not in s:
        miss.append(a[:80])
    s = s.replace(a, b)
# 3.3.1 block
s, n = re.subn(r'### 3\.3\.1\. Objects and relations\n.*?(?=### 3\.3\.2\.)', lambda m: NEW_331, s, flags=re.S)
assert n == 1
# Table 2 replaced by the merged table
s, n = re.subn(r'Table 2: Action types[^\n]*\n\n(?:\|[^\n]*\n)+', TABLE2, s)
assert n == 1, n
# survey statuses and evidence-layer table references (tables removed from Chapter 4)
s = re.sub(r'It assigns each pair a status \(Table 20\)\.', 'It assigns each pair a status (Section 4.7).', s)
s = s.replace('The statuses are listed in Table 20 and the implementation in Section 4.9.', 'The statuses and their implementation are described in Section 4.7.')
s = s.replace('The evidence layers produced by these controls, and the claim each layer can support, are summarized in Table 31 (Section 4.16).',
              'The measured state of these controls is reported in Section 5.14.')
open(P, 'w', encoding='utf8').write(s)
print('missing', miss)
print('left refs', re.findall(r'Table (?:11|20|31|35)\b|Section 4\.(?:4|8|11|16)\b', s))

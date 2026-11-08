"""What a state actually means for a target group (rl_final_completion_v1). Reads a state; never changes one and never trains.

Three different claims, not interchangeable:
  A  a principal the agent controls is a member of the target group (directly, nested, or by an added membership);
  B  the agent controls the target object itself, which is what goal mode OBJECT_CONTROL tests;
  C  the agent controls a Domain Controller. The target group alone says nothing about C.

OBJECT_CONTROL keeps its registered meaning, B. `member_of_target` is evaluated only from the model's own membership function, and a
principal is compared by identity (SID), never by name. C is `unsupported` unless the caller names the DC nodes.
"""
from __future__ import annotations

SEMANTICS_VERSION = 'goal-semantics-v1'


def controlled_members(base_env, ad_state, target):
    """The controlled principals, other than the target itself, that the model counts as members of `target`."""
    return sorted(p for p in ad_state.controlled_principals if p != target and base_env.is_member(p, target, state=ad_state, mode='effective'))


def classify(base_env, ad_state, target, dc_nodes=None):
    members = controlled_members(base_env, ad_state, target)
    dcs = None if dc_nodes is None else sorted(set(dc_nodes) & set(ad_state.controlled_principals))
    return {'semantics_version': SEMANTICS_VERSION, 'controls_target_object': target in ad_state.controlled_principals, 'controlled_member_of_target': bool(members), 'controlled_members': members,
            'controls_domain_controller': 'unsupported' if dc_nodes is None else bool(dcs), 'controlled_domain_controllers': dcs or [], 'ticket_for_target': target in ad_state.obtained_tickets}


def object_control_predicate(target):
    return lambda base_env, ad_state: target in ad_state.controlled_principals


def controlled_member_predicate(target):
    return lambda base_env, ad_state: bool(controlled_members(base_env, ad_state, target))


GOAL_MODE_MEANING = {
    'OBJECT_CONTROL': 'Điều khiển chính đối tượng đích. Với nhóm Domain Admins: điều khiển đối tượng nhóm, chưa có nghĩa là một tài khoản đã thành thành viên, và chưa có nghĩa là điều khiển Domain Controller.',
    'PRIVILEGE_REACHED': 'Đích nằm trong quyền hiệu lực: điều khiển đích, hoặc một principal đang điều khiển là thành viên của đích.',
    'MEMBERSHIP_REACHED': 'Principal xuất phát trở thành thành viên trực tiếp của nhóm đích.',
    'REPLICATION_REACHED': 'Điều khiển đích và đích có hành động sao chép thư mục. Chỉ áp dụng cho đích Domain.',
    'TGS_ACQUIRED': 'Lấy được vé dịch vụ của đích (Kerberoast). Không tự cấp quyền điều khiển đích.',
    'TICKET_OBTAINED': 'Lấy được vé của đích. Không tự cấp quyền điều khiển đích.',
}

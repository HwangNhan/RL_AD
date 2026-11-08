import networkx as nx
from collections import defaultdict
from rladpath.data.validator import is_builtin_placeholder
from rladpath.data.source_booleans import read_source_boolean

def is_local_administrators(group_id, computer_id):
    """True only for this computer's own RID-544 group, or the BUILTIN Administrators SID form (domain controllers).

    A group that merely ends in -544 under another prefix, or whose name contains "administrators", is not
    evidence of local admin rights."""
    if not isinstance(group_id, str) or not group_id:
        return False
    return (isinstance(computer_id, str) and group_id == f'{computer_id}-544')         or group_id == 'S-1-5-32-544' or group_id.endswith('-S-1-5-32-544')


def strict_flag(graph, object_id, properties, key):
    raw = properties.get(key, False)
    if type(raw) is bool:
        return raw
    graph.graph.setdefault('input_flag_issues', []).append({'object': object_id, 'flag': key, 'raw_type': type(raw).__name__})
    return False


def build_multigraph(loaded_data, action_model_version='a1-capabilities-v2'):
    """
    Builds a NetworkX MultiDiGraph from loaded JSON dataset.
    """
    G = nx.MultiDiGraph()
    if action_model_version not in ('a1-capabilities-v2', 'a3-capabilities-v2', 'a3-domain-auth-v1'):
        raise ValueError('Unsupported action model version')
    if action_model_version in ('a3-capabilities-v2', 'a3-domain-auth-v1'):
        G.graph['action_model_version'] = action_model_version
    id_map = {}
    
    # 1. ADD NODES
    for obj_type, objects in loaded_data.items():
        type_str = obj_type.rstrip('s').capitalize() # e.g. users -> User
        if type_str == 'Ou': type_str = 'OU'
        if type_str == 'Gpo': type_str = 'GPO'
        
        for obj in objects:
            obj_id = obj.get('ObjectIdentifier')
            if obj_id:
                if obj_id in G and is_builtin_placeholder(obj_type, obj):
                    continue
                props = obj.get('Properties', {})
                name = props.get('name', 'UNKNOWN')
                # Only a real JSON boolean sets a flag that creates an action. A missing or wrongly typed flag is False, and it is counted.
                enabled = strict_flag(G, obj_id, props, 'enabled')
                dontreqpreauth = strict_flag(G, obj_id, props, 'dontreqpreauth')
                hasspn = strict_flag(G, obj_id, props, 'hasspn')
                serviceprincipalnames = props.get('serviceprincipalnames', [])
                admincount = read_source_boolean(props, 'admincount')
                pwdneverexpires = props.get('pwdneverexpires', False)
                # Carry the source's high-value marking through. The locked target gate
                # (choke_point_targets.target_eligibility) can only recognise a `source_highvalue_object`
                # when the graph still says the source marked it; dropping it made every such target
                # invisible to task selection.
                # Canonical source boolean (source-boolean-canonicalisation-v1): true/false stay booleans, a missing value
                # is None and an invalid one ("false", 1, [], ...) is None with its TYPE recorded. Never `bool(value)`.
                highvalue = read_source_boolean(props, 'highvalue', 'HighValue')

                id_map[obj_id] = {"name": name, "type": type_str}
                G.add_node(
                    obj_id,
                    name=name,
                    type=type_str,
                    label=name,
                    enabled=enabled,
                    dontreqpreauth=dontreqpreauth,
                    hasspn=hasspn,
                    serviceprincipalnames=serviceprincipalnames,
                    admincount=admincount['value'], admincount_status=admincount['status'],
                    admincount_raw_type=admincount['raw_type'],
                    pwdneverexpires=pwdneverexpires,
                    highvalue=highvalue['value'], highvalue_status=highvalue['status'],
                    highvalue_raw_type=highvalue['raw_type']
                )
                if action_model_version in ('a3-capabilities-v2', 'a3-domain-auth-v1'):
                    G.nodes[obj_id]['domain_sid'] = props.get('domainsid')

    # 1.5 ADD VIRTUAL ATTACKER NODES
    virtual_nodes = {
        "EXTERNAL_ATTACKER": "EXTERNAL_ATTACKER_SID",
        "AUTHENTICATED_ATTACKER": "AUTHENTICATED_ATTACKER_SID"
    }
    for name, sid in virtual_nodes.items():
        id_map[sid] = {"name": name, "type": "Virtual"}
        G.add_node(sid, name=name, type="Virtual", label=name)

    # 2. MEMBEROF
    for obj in loaded_data.get('groups', []):
        group_id = obj.get('ObjectIdentifier')
        for m in obj.get('Members', []):
            m_id = m.get('ObjectIdentifier')
            if m_id and m_id in id_map:
                G.add_edge(m_id, group_id, relation="MemberOf", source="Groups.Members")
                
    for obj_type in ['users', 'computers']:
        for obj in loaded_data.get(obj_type, []):
            obj_id = obj.get('ObjectIdentifier')
            pg_sid = obj.get('PrimaryGroupSID')
            if obj_id and pg_sid and pg_sid in id_map:
                exists = False
                if G.has_edge(obj_id, pg_sid):
                    for key, edge_data in G[obj_id][pg_sid].items():
                        if edge_data.get('relation') == 'MemberOf':
                            exists = True
                            break
                if not exists:
                    G.add_edge(obj_id, pg_sid, relation="MemberOf", source="PrimaryGroupSID")

    # 3. LOCAL ADMIN
    for obj in loaded_data.get('computers', []):
        comp_id = obj.get('ObjectIdentifier')
        for lg in obj.get('LocalGroups', []):
            # Identity only: a display name can be localised, renamed or reused by another group.
            if is_local_administrators(lg.get('ObjectIdentifier'), comp_id):
                for m in lg.get('Results', []):
                    m_id = m.get('ObjectIdentifier')
                    if m_id and m_id in id_map:
                        G.add_edge(m_id, comp_id, relation="AdminTo", source="LocalGroups")

    # 4. ACL CAPABILITY
    allowed_rights = {
        "GenericAll": "DIRECT_CONTROL",
        "GenericWrite": "DIRECT_CONTROL",
        "WriteDacl": "DIRECT_CONTROL",
        "WriteOwner": "DIRECT_CONTROL",
        "Owns": "DIRECT_CONTROL",
        "AddKeyCredentialLink": "CREDENTIAL_KEY",
        "GetChanges": "DIRECTORY_REPLICATION",
        "GetChangesAll": "DIRECTORY_REPLICATION",
        "GetChangesInFilteredSet": "DIRECTORY_REPLICATION"
    }
    if action_model_version in ('a3-capabilities-v2', 'a3-domain-auth-v1'):
        allowed_rights["AddMember"] = "GROUP_MEMBERSHIP"
    
    acl_map = defaultdict(lambda: defaultdict(set))
    domain_rights = defaultdict(lambda: defaultdict(set))
    
    for obj_type, objects in loaded_data.items():
        for obj in objects:
            target_id = obj.get('ObjectIdentifier')
            for ace in obj.get('Aces', []):
                right = ace.get('RightName')
                if right in allowed_rights:
                    p_sid = ace.get('PrincipalSID')
                    if p_sid and p_sid in id_map:
                        acl_map[p_sid][target_id].add(right)
                        if obj_type == 'domains':
                            domain_rights[p_sid][target_id].add(right)

    for p_sid, targets in acl_map.items():
        for t_id, rights in targets.items():
            cats = sorted({allowed_rights[r] for r in rights})
            G.add_edge(
                p_sid, t_id,
                relation="ACLCapability",
                source="ACL",
                rights=",".join(sorted(list(rights))),
                categories=",".join(sorted(cats))
            )

    # 5. DCSYNC CAPABILITY
    for p_sid, domains in domain_rights.items():
        for d_id, rights in domains.items():
            if "GetChanges" in rights and "GetChangesAll" in rights:
                G.add_edge(
                    p_sid, d_id,
                    relation="DCSyncCapability",
                    source="ACL",
                    condition="GetChanges + GetChangesAll"
                )

    # 6. SESSIONS (HasSession)
    seen_sessions = set()
    session_fields = [
        ("Sessions", "Sessions"),
        ("PrivilegedSessions", "PrivilegedSessions"),
        ("RegistrySessions", "RegistrySessions"),
    ]
    for obj in loaded_data.get('computers', []):
        comp_id = obj.get('ObjectIdentifier')
        if not comp_id or comp_id not in id_map:
            continue
        for field_name, source_label in session_fields:
            field_data = obj.get(field_name)
            if not isinstance(field_data, dict):
                continue
            results = field_data.get('Results')
            if not isinstance(results, list):
                continue
            for sess in results:
                if not isinstance(sess, dict):
                    continue
                user_sid = sess.get('UserSID')
                res_comp_sid = sess.get('ComputerSID')
                target_comp_id = res_comp_sid if (res_comp_sid and res_comp_sid in id_map) else comp_id

                if not user_sid or not target_comp_id:
                    continue
                if user_sid not in id_map or target_comp_id not in id_map:
                    continue
                if user_sid == target_comp_id:
                    continue
                if G.nodes.get(user_sid, {}).get('type') == 'User' and not G.nodes[user_sid].get('enabled', True):
                    continue

                sess_key = (target_comp_id, user_sid, source_label)
                if sess_key in seen_sessions:
                    continue
                seen_sessions.add(sess_key)

                G.add_edge(
                    target_comp_id,
                    user_sid,
                    relation="HasSession",
                    source=source_label,
                    confidence="observed",
                    collection_status="collected"
                )

    return G

import hashlib
import json
from rladpath.domain.capabilities import supports_self_add, authenticated_user, ticket_target

def get_stable_action_id(source, target, action_type, capability, extra=None):
    """
    Creates a stable ID for an action using SHA-1 hash of its components.
    """
    if extra:
        s = f"{source}|{target}|{action_type}|{capability}|{extra}"
    else:
        s = f"{source}|{target}|{action_type}|{capability}"
    return hashlib.sha1(s.encode('utf-8')).hexdigest()

def build_action_candidates(G):
    """
    Builds the stable action candidates from the NetworkX MultiDiGraph G.
    Returns a dictionary of action_id -> action_data.
    """
    actions = {}
    action_model_version = G.graph.get('action_model_version', 'a1-capabilities-v2')
    is_a3 = action_model_version in ('a3-capabilities-v2', 'a3-domain-auth-v1')
    
    for u, v, k, d in G.edges(keys=True, data=True):
        if u == v: # skip self-loop
            continue
            
        rel = d.get('relation', '')
        t_type = G.nodes[v].get('type', 'Unknown')
        
        if rel == "AdminTo" and t_type == "Computer":
            action_type = "ADMIN_ACCESS"
            capability = "AdminTo"
            act_id = get_stable_action_id(u, v, action_type, capability)
            actions[act_id] = {
                "id": act_id,
                "type": action_type,
                "source": u,
                "target": v,
                "capability": capability
            }
        elif rel == "DCSyncCapability" and t_type == "Domain":
            action_type = "DIRECTORY_REPLICATION_ACCESS"
            capability = "GetChanges+GetChangesAll"
            act_id = get_stable_action_id(u, v, action_type, capability)
            actions[act_id] = {
                "id": act_id,
                "type": action_type,
                "source": u,
                "target": v,
                "capability": capability
            }
        elif rel == "HasSession" and t_type == "User":
            action_type = "SESSION_CREDENTIAL_ACCESS"
            capability = "HasSession"
            act_id = get_stable_action_id(u, v, action_type, capability)
            actions[act_id] = {
                "id": act_id,
                "type": action_type,
                "source": u,
                "target": v,
                "capability": capability
            }
        elif rel == "ACLCapability":
            rights = d.get('rights', '').split(',')
            for r in rights:
                if not r: continue
                if r in ["GenericAll", "GenericWrite", "WriteDacl", "WriteOwner", "Owns"]:
                    # GenericWrite alone does not establish credential recovery
                    # or full control of an arbitrary user/computer. Preserve
                    # its graph evidence without making that unsupported leap.
                    if r == 'GenericWrite' and t_type != 'Group':
                        continue
                    if t_type in ["User", "Group", "Computer"]:
                        action_type = "CONTROL_OBJECT"
                        capability = r
                        act_id = get_stable_action_id(u, v, action_type, capability)
                        actions[act_id] = {
                            "id": act_id,
                            "type": action_type,
                            "source": u,
                            "target": v,
                            "capability": capability
                        }
                elif r == "AddKeyCredentialLink":
                    if t_type in ["User", "Computer"]:
                        action_type = "KEY_CREDENTIAL_ACCESS"
                        capability = r
                        act_id = get_stable_action_id(u, v, action_type, capability)
                        actions[act_id] = {
                            "id": act_id,
                            "type": action_type,
                            "source": u,
                            "target": v,
                            "capability": capability
                        }
                elif r == "AddMember":
                    if is_a3 and t_type == "Group":
                        u_type = G.nodes.get(u, {}).get('type')
                        if u_type == 'Group':
                            v_dom = G.nodes.get(v, {}).get('domain_sid')
                            domain_users = [
                                n for n, nd in G.nodes(data=True)
                                if nd.get('type') == 'User' and nd.get('enabled', False) is True
                                and (v_dom is None or nd.get('domain_sid') is None or nd.get('domain_sid') == v_dom)
                            ]
                            for usr in sorted(domain_users):
                                action_type = "ADD_MEMBER"
                                capability = r
                                extra = f"via:{u}"
                                act_id = get_stable_action_id(usr, v, action_type, capability, extra=extra)
                                actions[act_id] = {
                                    "id": act_id,
                                    "type": action_type,
                                    "source": usr,
                                    "target": v,
                                    "capability": capability,
                                    "actor": usr,
                                    "member": usr,
                                    "permission_holder": u,
                                    "permission_mode": "via_group_membership"
                                }
                        elif supports_self_add(G, u):
                            action_type = "ADD_MEMBER"
                            capability = r
                            act_id = get_stable_action_id(u, v, action_type, capability)
                            actions[act_id] = {
                                "id": act_id,
                                "type": action_type,
                                "source": u,
                                "target": v,
                                "capability": capability,
                                "actor": u,
                                "member": u,
                                "permission_holder": u,
                                "permission_mode": "direct"
                            }
                        
    # Node-based actions (e.g. ASREP_ROAST, KERBEROAST)
    for n, d in G.nodes(data=True):
        t_type = d.get('type', 'Unknown')
        enabled = d.get('enabled', False)
        if t_type == "User" and enabled:
            # ASREP_ROAST
            if d.get('dontreqpreauth', False):
                action_type = "ASREP_ROAST"
                capability = "dontreqpreauth"
                act_id = get_stable_action_id("EXTERNAL_ATTACKER_SID", n, action_type, capability)
                actions[act_id] = {
                    "id": act_id,
                    "type": action_type,
                    "source": "EXTERNAL_ATTACKER_SID",
                    "target": n,
                    "capability": capability
                }
            # KERBEROAST
            hasspn = d.get('hasspn', False)
            spns = d.get('serviceprincipalnames', [])
            if hasspn or len(spns) > 0:
                action_type = "KERBEROAST"
                capability = "hasspn"
                act_id = get_stable_action_id("AUTHENTICATED_ATTACKER_SID", n, action_type, capability)
                actions[act_id] = {
                    "id": act_id,
                    "type": action_type,
                    "source": "AUTHENTICATED_ATTACKER_SID",
                    "target": n,
                    "capability": capability
                }
                
    if is_a3:
        users = {n:d for n,d in G.nodes(data=True) if authenticated_user(G, n)}
        for source, principal in users.items():
            for target, account in users.items():
                if source==target or principal['domain_sid']!=account['domain_sid']:continue
                if not ticket_target(G, target):continue
                aid=get_stable_action_id(source,target,'KERBEROAST','hasspn')
                actions[aid]={'id':aid,'source':source,'target':target,'type':'KERBEROAST','capability':'hasspn'}
    return actions

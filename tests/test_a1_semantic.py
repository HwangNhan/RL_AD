#!/usr/bin/env python3
"""
test_a1_semantic.py

Performs semantic diffing between A1 B0_BASELINE and the vulnerability snapshots (V1, V2, V3).
Verifies that expected security findings (actions) emerge precisely due to the snapshot changes,
and that unverified actions (like PASS_THE_HASH) remain absent.
"""

import os
import sys

# Add src to path
repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(repo_root, 'src'))

from rladpath.data.dataset_loader import load_dataset
from rladpath.graph.capability_graph import build_multigraph
from rladpath.actions.action_model import build_action_candidates

def load_graph_and_actions(snapshot_name):
    dataset_dir = os.path.join(repo_root, "datasets", "A1", snapshot_name, "json")
    data = load_dataset(dataset_dir)
    G = build_multigraph(data)
    actions = build_action_candidates(G)
    return G, actions

def test_semantic_diff():
    print("=== Loading B0_BASELINE ===")
    g_b0, act_b0 = load_graph_and_actions("B0_BASELINE")
    
    print("=== Loading V1_ASREP ===")
    g_v1, act_v1 = load_graph_and_actions("V1_ASREP")
    
    print("=== Loading V2_KERBEROAST ===")
    g_v2, act_v2 = load_graph_and_actions("V2_KERBEROAST")
    
    print("=== Loading V3_LOCAL_ADMIN ===")
    g_v3, act_v3 = load_graph_and_actions("V3_LOCAL_ADMIN")

    asrep_node = "S-1-5-21-1466586123-1960960237-480500863-1131"  # LAB.ASREP01
    svc_node = "S-1-5-21-1466586123-1960960237-480500863-1132"    # LAB.SVC01
    pth_node = "S-1-5-21-1466586123-1960960237-480500863-1133"    # LAB.PTH01
    win01 = "S-1-5-21-1466586123-1960960237-480500863-1103"       # RLAD-WIN01
    win02 = "S-1-5-21-1466586123-1960960237-480500863-1104"       # RLAD-WIN02

    # Check 1: V1 AS-REP Roasting
    # Check B0 for ASREP
    b0_asrep = any(a for a in act_b0.values() if a['type'] == 'ASREP_ROAST' and a['target'] == asrep_node)
    assert not b0_asrep, f"B0 should not have ASREP_ROAST for LAB.ASREP01"
    
    # Check V1 for ASREP
    v1_asrep = any(a for a in act_v1.values() if a['type'] == 'ASREP_ROAST' and a['target'] == asrep_node)
    assert v1_asrep, f"V1 must have ASREP_ROAST for LAB.ASREP01"
    if asrep_node in g_v1:
        n_data = g_v1.nodes[asrep_node]
        assert n_data.get('enabled') and n_data.get('dontreqpreauth'), f"V1 LAB.ASREP01 must be enabled and dontreqpreauth"

    # Check 2: V2 Kerberoasting
    # Check B0 for Kerberoast
    b0_kerb = any(a for a in act_b0.values() if a['type'] == 'KERBEROAST' and a['target'] == svc_node)
    assert not b0_kerb, f"B0 should not have KERBEROAST for LAB.SVC01"
    
    # Check V2 for Kerberoast
    v2_kerb = any(a for a in act_v2.values() if a['type'] == 'KERBEROAST' and a['target'] == svc_node)
    assert v2_kerb, f"V2 must have KERBEROAST for LAB.SVC01"
    if svc_node in g_v2:
        n_data = g_v2.nodes[svc_node]
        assert n_data.get('enabled') and (n_data.get('hasspn') or len(n_data.get('serviceprincipalnames', [])) > 0), f"V2 LAB.SVC01 must be enabled and have SPN"
        
    # Check 3: V3 Local Admin / PTH
    def has_admin_access(G, user_node, target_comp):
        if G.has_edge(user_node, target_comp):
            for k, d in G[user_node][target_comp].items():
                if d.get('relation') == 'AdminTo':
                    return True
        for u, v, d in G.edges(user_node, data=True):
            if d.get('relation') == 'MemberOf':
                if G.has_edge(v, target_comp):
                    for k2, d2 in G[v][target_comp].items():
                        if d2.get('relation') == 'AdminTo':
                            return True
        return False
        
    # Check B0 for Local Admin
    b0_admin_w1 = has_admin_access(g_b0, pth_node, win01)
    b0_admin_w2 = has_admin_access(g_b0, pth_node, win02)
    assert not (b0_admin_w1 or b0_admin_w2), f"B0 should not have AdminTo WIN01/WIN02 from LAB.PTH01"
    
    # Check V3 for Local Admin
    v3_admin_w1 = has_admin_access(g_v3, pth_node, win01)
    v3_admin_w2 = has_admin_access(g_v3, pth_node, win02)
    
    assert v3_admin_w1, f"V3 must have AdminTo WIN01 from LAB.PTH01"
    assert v3_admin_w2, f"V3 must have AdminTo WIN02 from LAB.PTH01"
    
    # Verify PTH is NOT verified (No PASS_THE_HASH action)
    v3_pth = any(a for a in act_v3.values() if a['type'] == 'PASS_THE_HASH')
    assert not v3_pth, "V3 must not incorrectly report PASS_THE_HASH as verified"

if __name__ == "__main__":
    test_semantic_diff()

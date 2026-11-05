import json,sys,copy
base=json.load(open("adsynth/experiment_params/secure_50k.json"))
# name: (sessions, permissions, nesting, perm_on_groups, tier0_limit, addmember, admin%)
V={"mid1":(2,1.5,3,3,1,15,10),"mid2":(5,4,8,8,2,20,12),"mid3":(10,10,15,15,3,25,15),"mid4":(25,30,30,30,-1,30,20)}
out=sys.argv[1]
for n,(s,p,ng,pg,t0,am,ad) in V.items():
    c=copy.deepcopy(base);c["graph_name"]=n
    for k in("Customized","Low"):
        c["perc_misconfig_sessions"][k]=s;c["perc_misconfig_permissions"][k]=p
        c["perc_misconfig_nesting_groups"][k]=ng;c["perc_misconfig_permissions_on_groups"][k]=pg
    c["misconfig_permissions_to_tier_0"]["limit"]=t0
    c["ACLs"]["ACLsProbability"]["AddMember"]=am;c["Admin"]["Admin_Percentage"]=ad
    json.dump(c,open(f"{out}/{n}.json","w"),indent=2)

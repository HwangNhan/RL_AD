"""Do do dai duong di tu User (toan bo + mau 400) toi nhom DOMAIN ADMINS.
Dung: python measure_paths.py ad_easy.jsonl ad_hard.jsonl
Moi file dung random.Random(0) rieng nen ket qua lap lai duoc."""
import json, sys, collections, random
TRAV = {"MemberOf","AdminTo","HasSession","GenericAll","GenericWrite","WriteDacl","WriteOwner","Owns",
        "AddMember","ForceChangePassword","AllExtendedRights","CanRDP","CanPSRemote","ExecuteDCOM",
        "AllowedToDelegate","AllowedToAct","SQLAdmin","ReadLAPSPassword","AddSelf"}
for fn in sys.argv[1:]:
    rng = random.Random(0)
    types, radj, da = {}, collections.defaultdict(list), []
    for l in open(fn, encoding="utf-8"):
        d = json.loads(l)
        if d["type"] == "node":
            t = d["labels"][-1]
            types[d["id"]] = "User" if t == "Compromised" else t
            if "Group" in d["labels"] and "DOMAIN ADMINS" in d["properties"].get("name", "").upper():
                da.append(d["id"])
        elif d["label"] in TRAV:
            radj[d["end"]["id"]].append(d["start"]["id"])
    dist = {t: 0 for t in da}; q = collections.deque(da)
    while q:
        u = q.popleft()
        for v in radj[u]:
            if v not in dist: dist[v] = dist[u] + 1; q.append(v)
    users = [i for i, t in types.items() if t == "User"]
    s = rng.sample(users, 400)
    ok = [dist[u] for u in s if u in dist]
    h = collections.Counter(dist[u] if u in dist else -1 for u in s)
    allu = [dist[u] for u in users if u in dist]
    ha = collections.Counter(allu)
    print(f"{fn} [TOAN BO {len(users)} User]: reach={len(allu)/len(users):.1%} mean={sum(allu)/max(len(allu),1):.2f} "
          f"max={max(allu) if allu else 0} hist={dict(sorted(ha.items()))}")
    print(f"{fn} [mau 400]: DA_groups={len(da)} reach={len(ok)/400:.0%} mean={sum(ok)/max(len(ok),1):.2f} "
          f"max={max(ok) if ok else 0} hist={dict(sorted(h.items()))}")

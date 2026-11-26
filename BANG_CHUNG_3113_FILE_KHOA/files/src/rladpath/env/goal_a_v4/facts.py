"""v4 facts adapters; ADSynth support is topology-only pending ZIP parity."""
from rladpath.env.goal_a_v3.facts import facts_from_loaded_data, research_loaded_data
from .model import GpoFacts
from .topology_ingest import topology_from_adsynth, topology_from_sharphound


def spn_users_from_loaded(loaded):
    out=set()
    for user in loaded.get('users',()):
        props=user.get('Properties') or {}; oid=user.get('ObjectIdentifier')
        raw=props.get('serviceprincipalnames')
        names=[raw] if isinstance(raw,str) else raw if isinstance(raw,(list,tuple)) else ()
        if (isinstance(oid,str) and props.get('enabled') is True
                and any(isinstance(name,str) and name.strip() for name in names)):
            out.add(oid)
    return tuple(sorted(out))


def facts_from_adsynth(path):
    loaded,report=research_loaded_data(path)
    base=facts_from_loaded_data(loaded)
    topology=topology_from_adsynth(path)
    eligible=tuple(u for u in spn_users_from_loaded(loaded) if base.types.get(u)=='User' and base.enabled.get(u) is True)
    return GpoFacts(base,topology.contains,topology.links,topology.blocked_ous,eligible),report


def facts_from_sharphound(loaded):
    base=facts_from_loaded_data(loaded)
    topology=topology_from_sharphound(loaded)
    eligible=tuple(u for u in spn_users_from_loaded(loaded) if base.types.get(u)=='User' and base.enabled.get(u) is True)
    return GpoFacts(base,topology.contains,topology.links,topology.blocked_ous,eligible)

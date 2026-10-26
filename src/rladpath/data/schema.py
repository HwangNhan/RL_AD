"""Schema checks: success returns True; invalid data raises ValueError."""
import re


def is_builtin_placeholder(obj_type, obj):
    # Empty reconciliation records for domain-scoped BUILTIN groups are expected.
    return (obj_type == 'groups'
            and re.fullmatch(r'.+-S-1-5-32-\d+', obj.get('ObjectIdentifier', '')) is not None
            and obj.get('Properties', {}).get('reconcile') is False
            and set(obj['Properties']) <= {'name', 'domain', 'domainsid', 'reconcile'}
            and not obj.get('Members') and not obj.get('Aces')
            and not obj.get('HasSIDHistory') and not obj.get('IsDeleted'))


def validate_dataset_schema(loaded_data):
    for obj_type, objects in loaded_data.items():
        context = getattr(loaded_data, 'sources', {}).get(obj_type, obj_type)
        if not isinstance(objects, list):
            raise ValueError(f'{context}: data must be a list')
        seen = {}
        for index, obj in enumerate(objects):
            where = f'{context}: {obj_type}[{index}]'
            if not isinstance(obj, dict):
                raise ValueError(f'{where}: object must be a dictionary')
            sid = obj.get('ObjectIdentifier')
            if not isinstance(sid, str) or not sid.strip():
                raise ValueError(f'{where}: ObjectIdentifier must be a nonempty string')
            if not isinstance(obj.get('Properties'), dict):
                raise ValueError(f'{where}: Properties must be a dictionary')
            for field in ('Aces', 'Members', 'LocalGroups', 'HasSIDHistory'):
                if field in obj and (not isinstance(obj[field], list)
                                     or any(not isinstance(item, dict) for item in obj[field])):
                    raise ValueError(f'{where}: {field} must be a list of dictionaries')
            spns = obj['Properties'].get('serviceprincipalnames', [])
            if not isinstance(spns, list) or any(not isinstance(item, str) for item in spns):
                raise ValueError(f'{where}: serviceprincipalnames must be a list of strings')
            for group in obj.get('LocalGroups', []):
                results = group.get('Results', [])
                if not isinstance(results, list) or any(not isinstance(item, dict) for item in results):
                    raise ValueError(f'{where}: LocalGroups.Results must be a list of dictionaries')
            if sid in seen:
                old = seen[sid]
                placeholder = is_builtin_placeholder(obj_type, old) or is_builtin_placeholder(obj_type, obj)
                compatible = all(old['Properties'].get(k) == obj['Properties'].get(k)
                                 for k in ('name', 'domain', 'domainsid'))
                if not placeholder or not compatible:
                    raise ValueError(f'{where}: abnormal duplicate ObjectIdentifier {sid}')
                if is_builtin_placeholder(obj_type, obj):
                    continue
            seen[sid] = obj
    return True

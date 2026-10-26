"""Collector facts from JSON metadata, distinct from schema and empirical calibration."""
import json


def collector_metadata(files, inventory=None):
    rows=[]
    for name,content in sorted(files.items()):
        document=json.loads(content.decode('utf-8-sig'))
        meta=document.get('meta') or {}
        version=meta.get('collectorversion')
        if version is not None and (not isinstance(version,str) or not version.strip()):
            raise ValueError('meta.collectorversion must be nonempty text or null')
        rows.append({'file':name,'member':(inventory or {}).get(name,{}).get('member',name),
                     'collectorversion':version,'schema_version':meta.get('version'),
                     'methods':meta.get('methods'),'source':'JSON meta.collectorversion'})
    known=sorted({row['collectorversion'] for row in rows if row['collectorversion'] is not None})
    status='conflict' if len(known)>1 else 'consistent' if known else 'unknown'
    return {'version':known[0] if len(known)==1 else None,'status':status,'sources':rows,
            'missing_count':sum(row['collectorversion'] is None for row in rows),
            'warnings':['Conflicting collector versions across JSON members'] if len(known)>1 else []}

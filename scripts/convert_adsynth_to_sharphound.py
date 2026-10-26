"""Convert ADSynth output graph JSON into standard SharpHound v5 ZIP for RL-ADPath.

Honest, schema-preserving conversion:
- Does NOT fabricate SPNs when missing.
- Does NOT silently convert unknown node types to User.
- Does NOT invent fake SIDs for nodes with missing ObjectIdentifiers.
- Produces a machine-readable conversion report with cryptographic provenance.
"""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path
import sys
import zipfile
from typing import Dict, Any, Optional, List


CONVERTER_VERSION = '2.2.0'  # 2.1.0 wrote wall-clock ZIP timestamps (non-deterministic archives)
ZIP_FIXED_TIME = (2026, 1, 1, 0, 0, 0)

SUPPORTED_LABEL_MAP = {
    'User': 'users',
    'Group': 'groups',
    'Computer': 'computers',
    'Domain': 'domains',
    'GPO': 'gpos',
    'OU': 'ous',
    'Container': 'containers',
}

SUPPORTED_ACL_RELATIONS = {
    'GenericAll', 'WriteDacl', 'GenericWrite', 'WriteOwner',
    'Owns', 'GetChanges', 'GetChangesAll', 'AllExtendedRights', 'AddMember',
}


def convert_adsynth_to_sharphound(
    json_path: Path,
    output_zip: Path,
    report_path: Optional[Path] = None,
    domain_override: Optional[str] = None,
    domain_sid_override: Optional[str] = None,
    overwrite: bool = False,
) -> Dict[str, Any]:
    json_path = Path(json_path)
    output_zip = Path(output_zip)
    report_path = Path(report_path) if report_path is not None else output_zip.with_name(output_zip.stem+'_conversion_report.json')
    paths = [json_path, output_zip, report_path]
    for i, first in enumerate(paths):
        for second in paths[i+1:]:
            if first.resolve() == second.resolve() or (first.exists() and second.exists() and first.samefile(second)):
                raise ValueError('Input, output ZIP and report must be distinct files')
    if report_path.exists() and not overwrite:
        raise FileExistsError('Conversion report already exists; refusing overwrite')

    if not json_path.exists():
        raise FileNotFoundError(f"Input file not found: {json_path}")

    if output_zip.exists() and not overwrite:
        raise FileExistsError(
            f"Output file already exists: {output_zip}. Set overwrite=True or use --overwrite flag."
        )

    output_zip.parent.mkdir(parents=True, exist_ok=True)

    # Compute source SHA-256 without modifying the source file
    source_bytes = json_path.read_bytes()
    source_sha256 = hashlib.sha256(source_bytes).hexdigest()

    records_by_type: Dict[str, List[Dict[str, Any]]] = {
        'users': [],
        'groups': [],
        'computers': [],
        'domains': [],
        'gpos': [],
        'ous': [],
        'containers': [],
    }

    id_to_sid: Dict[str, str] = {}
    id_to_type: Dict[str, str] = {}
    obj_by_sid: Dict[str, Dict[str, Any]] = {}

    unsupported_node_types = collections.Counter()
    unsupported_relations = collections.Counter()
    quarantined_nodes: List[Dict[str, Any]] = []
    missing_endpoints: List[Dict[str, Any]] = []
    warnings: List[str] = []
    errors: List[str] = []

    input_nodes_count = 0
    input_rels_count = 0

    # Pass 1: Parse lines and discover domain / domain SID
    detected_domain = domain_override
    detected_domain_sid = domain_sid_override
    parsed_items = []

    # Handle both JSONL and single JSON doc/array
    raw_text = source_bytes.decode('utf-8')
    try:
        loaded = json.loads(raw_text)
        if isinstance(loaded, list):
            parsed_items = loaded
        elif isinstance(loaded, dict) and 'data' in loaded:
            parsed_items = loaded['data']
        else:
            parsed_items = [loaded]
    except Exception:
        # JSON Lines
        for line in raw_text.splitlines():
            line = line.strip()
            if line:
                parsed_items.append(json.loads(line))

    names, sids = set(), set()
    for item in parsed_items:
        if item.get('type') != 'node': continue
        props = item.get('properties', {})
        domain_node = 'Domain' in item.get('labels', [])
        name = props.get('name') if domain_node else props.get('domain')
        sid = (props.get('objectid') or props.get('domainsid')) if domain_node else props.get('domainsid')
        if name: names.add(str(name).upper())
        if sid: sids.add(str(sid).upper())
        object_sid = str(props.get('objectid') or props.get('sid') or '').upper()
        match = re.fullmatch(r'(S-1-5-21-\d+-\d+-\d+)-\d+', object_sid)
        if match:
            sids.add(match.group(1))
    if len(names)>1 or len(sids)>1:
        raise ValueError('ADSynth multi-domain conversion is not supported; refusing first-domain assignment')
    if domain_override and names and domain_override.upper() not in names:
        raise ValueError('Domain override conflicts with source domain')
    if domain_sid_override and sids and domain_sid_override.upper() not in sids:
        raise ValueError('Domain SID override conflicts with source domain')

    # Scan for domain info from domain nodes or node properties
    for item in parsed_items:
        if item.get('type') == 'node':
            input_nodes_count += 1
            labels = item.get('labels', [])
            props = item.get('properties', {})
            if 'Domain' in labels:
                if not detected_domain and props.get('name'):
                    detected_domain = str(props['name']).upper()
                if not detected_domain_sid and (props.get('objectid') or props.get('domainsid')):
                    detected_domain_sid = str(props.get('objectid') or props.get('domainsid')).upper()
            if not detected_domain and props.get('domain'):
                detected_domain = str(props['domain']).upper()
            if not detected_domain_sid and props.get('domainsid'):
                detected_domain_sid = str(props['domainsid']).upper()
        elif item.get('type') == 'relationship':
            input_rels_count += 1

    if not detected_domain:
        detected_domain = 'UNKNOWN.LOCAL'
        warnings.append("Domain name not found in source; defaulted to UNKNOWN.LOCAL")

    if not detected_domain_sid:
        warnings.append("Domain SID not found in source and not provided via override.")

    # Pass 2: Process nodes
    for item in parsed_items:
        if item.get('type') != 'node':
            continue

        nid = str(item.get('id', ''))
        labels = item.get('labels', [])
        props = item.get('properties', {})

        # Determine object type from supported labels
        otype = None
        for lbl in labels:
            if lbl in SUPPORTED_LABEL_MAP:
                otype = SUPPORTED_LABEL_MAP[lbl]
                break

        if otype is None:
            label_str = ':'.join(labels) if labels else 'NoLabel'
            unsupported_node_types[label_str] += 1
            quarantined_nodes.append({
                'node_id': nid,
                'labels': labels,
                'reason': f"Unsupported node labels: {label_str}",
            })
            continue

        raw_sid = props.get('objectid') or props.get('sid')
        if not raw_sid:
            quarantined_nodes.append({
                'node_id': nid,
                'labels': labels,
                'reason': "Missing ObjectIdentifier (objectid/sid) in source properties; no fake SID synthesized",
            })
            continue

        sid = str(raw_sid).upper()
        obj_name = str(props.get('name', f'OBJ_{nid}')).upper()
        item_domain = str(props.get('domain', detected_domain)).upper()
        item_domain_sid = str(props.get('domainsid', detected_domain_sid or '')).upper()

        raw_spns = props.get('serviceprincipalnames')
        if isinstance(raw_spns, list):
            spns = [str(s) for s in raw_spns if str(s).strip()]
        elif isinstance(raw_spns, str) and raw_spns.strip():
            spns = [raw_spns.strip()]
        else:
            spns = []

        has_spn_flag = bool(props.get('hasspn', False) or len(spns) > 0)
        if has_spn_flag and not spns:
            warnings.append(
                f"Node '{obj_name}' ({sid}) has hasspn=True but serviceprincipalnames is empty in source; preserved without fabricating SPN."
            )

        bh_props = {
            'name': obj_name,
            'domain': item_domain,
            'distinguishedname': props.get('distinguishedname', ''),
            'domainsid': item_domain_sid,
            'enabled': bool(props.get('enabled', True)),
            'highvalue': bool(props.get('highvalue', False)),
            'hasspn': has_spn_flag,
            'serviceprincipalnames': spns,
            'dontreqpreauth': bool(props.get('dontreqpreauth', False)),
            'admincount': bool(props.get('admincount', False)),
            'pwdneverexpires': bool(props.get('pwdneverexpires', False)),
        }

        rec = {
            'ObjectIdentifier': sid,
            'Properties': bh_props,
            'Aces': [],
        }
        if otype == 'groups':
            rec['Members'] = []
        elif otype == 'computers':
            rec['LocalGroups'] = [{'Name': 'Administrators', 'Results': []}]
            rec['Sessions'] = {'Results': []}

        id_to_sid[nid] = sid
        id_to_type[nid] = otype
        obj_by_sid[sid] = rec
        records_by_type[otype].append(rec)

    # Pass 3: Process relationships
    converted_rels_count = 0
    for item in parsed_items:
        if item.get('type') != 'relationship':
            continue

        rel = item.get('label')
        start_obj = item.get('start', {})
        end_obj = item.get('end', {})
        src_nid = str(start_obj.get('id', ''))
        dst_nid = str(end_obj.get('id', ''))

        src_sid = id_to_sid.get(src_nid)
        dst_sid = id_to_sid.get(dst_nid)

        if not src_sid or not dst_sid:
            missing_endpoints.append({
                'relationship': rel,
                'start_id': src_nid,
                'end_id': dst_nid,
                'start_sid': src_sid,
                'end_sid': dst_sid,
                'reason': 'One or both endpoint nodes were quarantined or missing from node catalog',
            })
            continue

        if rel == 'MemberOf':
            dst_obj = obj_by_sid.get(dst_sid)
            if dst_obj and 'Members' in dst_obj:
                dst_obj['Members'].append({'ObjectIdentifier': src_sid, 'IsInherited': False})
                converted_rels_count += 1
            else:
                unsupported_relations['MemberOf_target_not_group'] += 1
        elif rel == 'AdminTo':
            dst_obj = obj_by_sid.get(dst_sid)
            if dst_obj and 'LocalGroups' in dst_obj:
                dst_obj['LocalGroups'][0]['Results'].append({'ObjectIdentifier': src_sid})
                converted_rels_count += 1
            else:
                unsupported_relations['AdminTo_target_not_computer'] += 1
        elif rel == 'HasSession':
            src_obj = obj_by_sid.get(src_sid)
            if src_obj and 'Sessions' in src_obj:
                src_obj['Sessions']['Results'].append({
                    'ComputerSID': src_sid,
                    'UserSID': dst_sid,
                })
                converted_rels_count += 1
            else:
                unsupported_relations['HasSession_source_not_computer'] += 1
        elif rel in SUPPORTED_ACL_RELATIONS:
            dst_obj = obj_by_sid.get(dst_sid)
            if dst_obj:
                dst_obj['Aces'].append({'PrincipalSID': src_sid, 'RightName': rel, 'IsInherited': False})
                converted_rels_count += 1
            else:
                unsupported_relations[f'{rel}_target_missing'] += 1
        else:
            unsupported_relations[str(rel)] += 1

    # Step 4: Write standard SharpHound v5 zip
    # Deterministic archive: sorted members, fixed timestamp, compression level and attributes,
    # so identical input and converter version always give an identical ZIP SHA-256.
    with zipfile.ZipFile(output_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for otype, records in sorted(records_by_type.items()):
            doc = {
                'data': records,
                'meta': {
                    'type': otype,
                    'count': len(records),
                    'version': 5,
                    'rladpath_provenance': {'schema_version':1, 'source_type':'synthetic_adsynth',
                        'source_sha256':source_sha256, 'generator_version':None,
                        'converter_version':CONVERTER_VERSION, 'empirical':False},
                },
            }
            info = zipfile.ZipInfo(f'20261020000000_{otype}.json', date_time=ZIP_FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            zf.writestr(info, json.dumps(doc, indent=2).encode('utf-8'), compresslevel=6)

    output_zip_sha256 = hashlib.sha256(output_zip.read_bytes()).hexdigest()

    conversion_report = {
        'source_sha256': source_sha256,
        'source_path': str(json_path),
        'source_format': 'adsynth_json_graph',
        'source_type': 'synthetic_adsynth',
        'generator_version': None,
        'converter_version': CONVERTER_VERSION,
        'input_nodes': input_nodes_count,
        'input_relationships': input_rels_count,
        'converted_objects': {k: len(v) for k, v in records_by_type.items()},
        'converted_relationships_count': converted_rels_count,
        'unsupported_relations': dict(unsupported_relations),
        'unsupported_node_types': dict(unsupported_node_types),
        'quarantined_nodes_count': len(quarantined_nodes),
        'missing_endpoints_count': len(missing_endpoints),
        'warnings': warnings,
        'errors': errors,
        'mapping_assumptions': [
            'Nodes mapped strictly by label (User, Group, Computer, Domain, GPO, OU, Container). Unknown labels quarantined.',
            'SPN service names are NOT synthesized when missing; hasspn flag is preserved honestly.',
            'ObjectIdentifier must be present in source data; synthetic SIDs are not generated.',
            'Parallel relations are preserved in Aces/Members/LocalGroups/Sessions without dropping.',
        ],
        'output_zip': str(output_zip),
        'output_zip_sha256': output_zip_sha256,
    }

    rep_file = report_path or output_zip.parent / f"{output_zip.stem}_conversion_report.json"
    rep_file.parent.mkdir(parents=True, exist_ok=True)
    rep_file.write_text(json.dumps(conversion_report, indent=2, ensure_ascii=False), encoding='utf-8')

    return conversion_report


def main():
    parser = argparse.ArgumentParser(
        description="Convert ADSynth JSON graph into honest SharpHound v5 ZIP with provenance report."
    )
    parser.add_argument('-i', '--input', required=True, type=Path, help="Input ADSynth JSON or JSONL file")
    parser.add_argument('-o', '--output', required=True, type=Path, help="Output SharpHound v5 ZIP path")
    parser.add_argument('--report', type=Path, default=None, help="Output conversion report JSON path")
    parser.add_argument('--domain', type=str, default=None, help="Domain name override")
    parser.add_argument('--domain-sid', type=str, default=None, help="Domain SID override")
    parser.add_argument('--overwrite', action='store_true', help="Allow overwriting output ZIP and report")

    args = parser.parse_args()

    try:
        report = convert_adsynth_to_sharphound(
            json_path=args.input,
            output_zip=args.output,
            report_path=args.report,
            domain_override=args.domain,
            domain_sid_override=args.domain_sid,
            overwrite=args.overwrite,
        )
        print(f"Successfully converted ADSynth graph to SharpHound v5 ZIP: {args.output}")
        print(f"Entities: {', '.join(f'{k}={v}' for k, v in report['converted_objects'].items())}")
        print(f"Converted relations: {report['converted_relationships_count']}")
        print(f"Provenance report saved to: {args.report or args.output.parent / (args.output.stem + '_conversion_report.json')}")
    except Exception as exc:
        print(f"Conversion error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()

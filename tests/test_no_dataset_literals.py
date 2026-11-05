"""GD10 anti-overfit guard (amendment `gd10-no-dataset-overfit`): production code must never name an acceptance dataset, ZIP, hash or node.

Real ZIPs are operational smoke tests. A hash may be recorded as provenance in a REPORT, but no production source may contain a dataset id, a ZIP file name, a
ZIP hash, a domain or a node name of the acceptance data, because any such literal could become a condition and turn a general algorithm into a special case.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {
    'dataset id': [r'UP_43bce4189c264c59', r'UP_b034b77e36e2486c', r'UP_ef72ff03f65c4d63', r'UP_43e41dd21ecb4860'],
    'ZIP file name': [r'20261027001812_BloodHound', r'v22_ext_2026102701', r'20261026131659_BloodHound', r'CP4REMOVED', r'ENABLED-20261026'],
    'ZIP hash': [r'9FE02214512B6CE01E9505698F6FA540BE9D2794140B60169E9D65114739668E', r'C35F66D88A14EA391DE0C36C3536DF6FA45B0A9A133B2215D62C7308BCD9BE4F',
                 r'4E046EDD88BCEA286F1B362FC04DAF42B515736F9553D67871E961186442F058'],
    'node name of the acceptance data': [r'RL1\.ENTRY', r'RLAD-WIN02', r'RLAD-WIN'],
}
# Hash-locked source that cannot be edited without an amendment. It names a registered controlled-V2.2 ZIP only inside a static, user-facing
# explanation string (never in a condition), and the registry it describes is the project's own data. Exemption is by exact file AND exact literal.
EXEMPT = {'src/rladpath/experiment_v2/controlled_v22.py': {'v22_ext_2026102701'}}
SUFFIXES = {'.py', '.ts', '.tsx', '.js', '.jsx', '.yaml', '.yml', '.json'}


def production_files():
    # Production = the backend package and the UI. `scripts/` holds historical research tools (some name old registered datasets on purpose); they are
    # reported in the GD10 checkpoint, not blocked here, because they are not on any path a user's ZIP takes.
    roots = [ROOT / 'src', ROOT / 'frontend' / 'src']
    for base in roots:
        for path in base.rglob('*'):
            parts = set(path.relative_to(ROOT).parts)
            if path.suffix in SUFFIXES and path.is_file() and not (parts & {'test', 'tests', 'node_modules', '__pycache__', 'dist'}):
                yield path


def test_no_production_source_names_an_acceptance_dataset_zip_hash_or_node():
    hits = []
    for path in production_files():
        text = path.read_text(encoding='utf-8', errors='replace')
        for kind, patterns in FORBIDDEN.items():
            for pattern in patterns:
                for match in re.finditer(pattern, text, flags=re.IGNORECASE):
                    if match.group(0).lower() in {e.lower() for e in EXEMPT.get(path.relative_to(ROOT).as_posix(), ())}:
                        continue
                    hits.append(f'{path.relative_to(ROOT).as_posix()}: {kind}: {match.group(0)}')
    assert not hits, 'dataset-specific literal in production code:\n' + '\n'.join(sorted(set(hits))[:30])


def test_the_scan_really_sees_the_production_tree():
    files = list(production_files())
    assert any(p.name == 'auto_analysis.py' for p in files) and any(p.name == 'TaskSelector.tsx' for p in files) and len(files) > 100


def test_the_scan_would_catch_a_planted_literal(tmp_path):
    planted = tmp_path / 'x.py'
    planted.write_text("if dataset_id == 'UP_43bce4189c264c59': pass", encoding='utf-8')
    text = planted.read_text(encoding='utf-8')
    assert any(re.search(p, text, flags=re.IGNORECASE) for patterns in FORBIDDEN.values() for p in patterns)


def test_production_code_has_no_comparison_against_a_sha256_literal_of_an_input():
    """A 64-hex literal compared with an input hash would be a dataset switch. Hashes of the project's own frozen configuration are the only ones allowed."""
    allowed_dirs = {'amendments', 'configs'}
    offenders = []
    for path in production_files():
        if path.suffix != '.py':
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
            if re.search(r"(source_zip_sha256|zip_sha256|sourceZipSha256)\s*(==|!=|in)\s*['\"][0-9a-fA-F]{64}", line):
                offenders.append(f'{path.relative_to(ROOT).as_posix()}:{number}')
    assert not offenders and allowed_dirs

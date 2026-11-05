"""rl_final_integration_v1: evidence manifest, thesis tables and figures from the OFFICIAL aligned sources (read-only).

    python scripts/rl_final_integration_build.py manifest     # FINAL_EVIDENCE_MANIFEST.json, integrity_before.json
    python scripts/rl_final_integration_build.py tables
    python scripts/rl_final_integration_build.py figures      # SVG + caption .md; PNG rendered separately (Edge headless)

No training, no episode, no new number: every value comes from main_benchmark.csv / traditional_group_summary.csv /
final_runs.jsonl.gz (via the aligned report). Per-method 95% intervals are the same t-interval over the 10 groups as the locked
comparison rule, computed from traditional_group_summary.csv; metrics without group values are drawn without error bars.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import statistics as st
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/review3/rl_final_integration_v1'
BA = ROOT / 'outputs/reward_reference_v2_grounded/baseline_alignment_v1'
FE = ROOT / 'outputs/reward_reference_v2_grounded/final_evaluation_v1'
T975_9 = 2.262
COLORS = {'q': '#2a78d6', 'dij': '#eb6834', 'gre': '#1baf7a'}   # validated categorical slots 1-3 (light surface)
NAMES = {'q': 'Q-learning (C5)', 'dij': 'Dijkstra ít hop', 'gre': 'Greedy topology'}
INK, INK2, MUTED, GRID, SURFACE = '#0b0b0b', '#52514e', '#898781', '#e1e0d9', '#fcfcfb'
STATUS = {'win': ('#0ca30c', '✓', 'Q thắng'), 'loss': ('#d03b3b', '✗', 'Q thua'), 'open': ('#898781', '?', 'Chưa xác nhận'),
          'na': ('#e1e0d9', '–', 'Không áp dụng')}

EVIDENCE = [  # (path, role, primary?)
    ('outputs/review3/R3_FINAL_RL_RESULTS_ALIGNED.md', 'báo cáo luận văn cuối (sau amendment)', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/main_benchmark.csv', 'benchmark chính Q / Dijkstra ít hop / Greedy topology', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/traditional_baseline_results.csv', 'kết quả baseline truyền thống theo task × manifest', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/traditional_group_summary.csv', 'tổng hợp theo 10 nhóm', 'chính'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/final_runs.jsonl.gz', 'dữ liệu Q holdout (615 run) + smoke Dyna', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/rl_strengths_traditional.csv', 'metric Q thắng (luật khóa)', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/limitations_traditional.csv', 'metric Q thua / chưa xác nhận', 'chính'),
    ('outputs/review3/R3_FINAL_RL_RESULTS.md', 'báo cáo đối chứng mạnh (probability-aware) trước amendment', 'phụ'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/AMENDMENT.md', 'lý do và thời điểm amendment', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/plan.yaml', 'plan amendment (khóa trước kết quả)', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/BASELINE_ALIGNMENT_REPORT.md', 'báo cáo amendment', 'chính'),
    ('outputs/reward_reference_v2_grounded/baseline_alignment_v1/integrity_after.json', 'integrity amendment', 'chính'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/plan.yaml', 'plan đánh giá cuối (holdout design)', 'chính'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/freeze.yaml', 'freeze phase 0', 'chính'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/FINAL_RL_REPORT.md', 'báo cáo đánh giá cuối (strong comparator)', 'phụ'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/complete_benchmark.csv', 'benchmark probability-aware', 'phụ'),
    ('outputs/reward_reference_v2_grounded/final_evaluation_v1/integrity_report.json', 'integrity đánh giá cuối', 'phụ'),
    ('configs/grounded_v2_c5_freeze.yaml', 'freeze phương pháp C5', 'chính'),
    ('configs/reward_profile_rigaki_goel_v1.yaml', 'đặc tả reward / transition', 'chính'),
    ('configs/reward_profile_rigaki_goel_v1_pilot.yaml', 'tên phương pháp + nguồn Goel', 'chính'),
    ('src/rladpath/env/reward_grounded_v2.py', 'code reward', 'chính'),
    ('src/rladpath/env/grounded_transition_v2.py', 'code transition + manifest', 'chính'),
    ('src/rladpath/env/grounded_exact_eval_v2.py', 'exact DP / evaluator', 'chính'),
    ('src/rladpath/training/grounded_q_trainer_v2.py', 'trainer C5 (bọc q_trainer_counted)', 'chính'),
    ('src/rladpath/experiment_v2/traditional_baselines_v1.py', 'Dijkstra ít hop + Greedy topology', 'chính'),
    ('src/rladpath/experiment_v2/choke_ranking_v1.py', 'occupancy ranking + counterfactual removal', 'chính'),
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest():
    import yaml
    OUT.mkdir(parents=True, exist_ok=True)
    files = []
    for rel, role, kind in EVIDENCE:
        p = ROOT / rel
        files.append({'path': rel, 'size_bytes': p.stat().st_size, 'sha256': sha(p), 'role': role, 'source': kind})
    plan = yaml.safe_load((BA / 'plan.yaml').read_text(encoding='utf-8'))
    fplan = yaml.safe_load((FE / 'plan.yaml').read_text(encoding='utf-8'))
    data = {
        'freeze_date': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'stage': 'rl_final_integration_v1',
        'final_method': 'Goal-aware filtered Q-learning (grounded-v2 C5), configs/grounded_v2_c5_freeze.yaml',
        'main_baselines': ['Traditional static fewest-hop Dijkstra', 'Traditional topology-only Greedy'],
        'strong_comparators_supplementary_only': ['Dijkstra -ln(ps) static-abort', 'Dijkstra -ln(ps) fallback', 'probability-aware Greedy', 'DP oracle'],
        'metrics': ['expected return', 'P(goal)', 'P(detected)', 'expected actions', 'cold latency', 'warm/cached latency', 'serving RAM',
                    'training time', 'choke top-3 delta_V', 'choke top-3 delta_P_goal', 'alternative-edge coverage', 'share of entries with no path to goal'],
        'holdout': {'entries': len(fplan['phase4_holdout']['entries']), 'manifests': [20261111, 20261112, 20261113], 'q_seeds': [101, 102, 103, 104, 105],
                    'groups': fplan['phase4_holdout']['group_count'], 'q_runs': 615, 'baseline_evaluations': 123},
        'amendment': {'name': 'baseline_alignment_v1', 'made_after_holdout': True, 'plan_sha256': sha(BA / 'plan.yaml'),
                      'reason': 'align baselines with the registered proposal (fewest-hop Dijkstra, topology Greedy)'},
        'q_retrained': False, 'new_episodes': False,
        'win_rule': plan['q_win_rule'],
        'files': files,
    }
    (OUT / 'FINAL_EVIDENCE_MANIFEST.json').write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    smoke = yaml.safe_load((ROOT / 'outputs/reward_reference_v2_grounded/plan_smoke_v1.yaml').read_text(encoding='utf-8'))
    before = {'taken': data['freeze_date'], 'evidence': {f['path']: f['sha256'] for f in files},
              'old_locked_dependencies': {p: sha(ROOT / p) for p in smoke['locked_dependencies']},
              'old_locked_dependencies_match_records': all(sha(ROOT / p) == s for p, s in smoke['locked_dependencies'].items())}
    (OUT / 'integrity_before.json').write_text(json.dumps(before, indent=1, ensure_ascii=False), encoding='utf-8')
    print('manifest', len(files), 'files; old deps ok', before['old_locked_dependencies_match_records'])


# ---- data --------------------------------------------------------------------------------------------------------------------
def read_csv(path):
    return list(csv.DictReader(open(path, encoding='utf-8')))


def num(s):
    s = (s or '').strip()
    if s in ('', 'n/a'):
        return None
    if s.endswith('MiB'):
        return float(s.split()[0])
    return float(s)


def benchmark():
    cached = dijkstra_cached()
    rows = {}
    for r in read_csv(BA / 'main_benchmark.csv'):
        d = {'metric': r['metric'], 'direction': r['direction'], 'q': num(r['Q_learning']), 'dij': num(r['Dijkstra_fewest_hop']),
             'gre': num(r['Greedy_topology'])}
        for side, key in (('dij', 'Dijkstra_fewest_hop'), ('gre', 'Greedy_topology')):
            d[f'win_{side}'] = r[f'winner_vs_{key}']
            d[f'diff_{side}'] = float(r[f'vs_{key}_diff_favour_Q']) if r.get(f'vs_{key}_diff_favour_Q') else None
            d[f'ci_{side}'] = json.loads(r[f'vs_{key}_ci95']) if r.get(f'vs_{key}_ci95') else None
            d[f'wtl_{side}'] = json.loads(r[f'vs_{key}_groups_WTL']) if r.get(f'vs_{key}_groups_WTL') else None
            d[f'twtl_{side}'] = json.loads(r[f'vs_{key}_tasks_WTL']) if r.get(f'vs_{key}_tasks_WTL') else None
        rows[r['metric']] = d
    rows['Warm / cached latency per decision (s)']['dij'] = cached['dijkstra_hop_cached_latency_s']
    rows['cached_ram_bytes'] = cached['dijkstra_hop_cached_serving_ram_bytes']
    return rows


def dijkstra_cached():
    """Official group aggregation (task -> manifest -> group) of the stored-path Dijkstra metrics, which main_benchmark.csv rounds to 0."""
    import yaml
    plan = yaml.safe_load((BA / 'plan.yaml').read_text(encoding='utf-8'))
    r = {(int(x['manifest_seed']), x['entry']): x for x in read_csv(BA / 'traditional_baseline_results.csv')}
    out = {}
    for col in ('dijkstra_hop_cached_latency_s', 'dijkstra_hop_cached_serving_ram_bytes'):
        out[col] = st.mean(st.mean(st.mean(float(r[(m, str(t))][col]) for t in ts) for m in plan['holdout']['manifests'])
                           for ts in plan['holdout']['groups'].values())
    return out


def convergence():
    """Exact policy return at each training checkpoint, holdout rows of final_runs.jsonl.gz, same seed -> task -> group aggregation."""
    import gzip
    import yaml
    plan = yaml.safe_load((BA / 'plan.yaml').read_text(encoding='utf-8'))
    with gzip.open(FE / 'final_runs.jsonl.gz', 'rt', encoding='utf-8') as h:
        hold = {(int(r['manifest_seed']), str(r['entry'])): r for r in map(json.loads, h) if r.get('kind') == 'hold'}
    cell = lambda r, cp: st.mean(x['convergence']['exact_return_at'][str(cp)] for x in r['seeds'].values())  # noqa: E731
    return [(cp, st.mean(st.mean(st.mean(cell(hold[(m, str(t))], cp) for t in ts) for m in plan['holdout']['manifests'])
                         for ts in plan['holdout']['groups'].values())) for cp in (1000, 5000, 10000, 25000, 50000)]


def group_ci():
    g = read_csv(BA / 'traditional_group_summary.csv')
    out = {}
    for key in ('return', 'p_goal', 'p_detected', 'expected_actions', 'choke_delta_V', 'choke_delta_P_goal', 'choke_coverage'):
        for p, col in (('q', 'q'), ('dij', 'dijkstra_hop'), ('gre', 'greedy_topo')):
            vals = [float(r[f'{col}_{key}']) for r in g]
            m = st.mean(vals)
            h = T975_9 * st.stdev(vals) / math.sqrt(len(vals))
            out[(key, p)] = (m, m - h, m + h)
    return out


def status(win):
    return 'win' if win == 'Q' else 'na' if win == 'n/a' else 'open' if win == 'no clear winner' else 'loss'


def vn(x, d=2):
    if x is None:
        return 'n/a'
    from decimal import Decimal, ROUND_HALF_UP   # half-up on the printed decimal, so 0.2075 -> 0,208 as in the aligned report
    x = float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))
    return f'{x:,.{d}f}'.replace(',', '§').replace('.', ',').replace('§', '.')


# ---- tables -------------------------------------------------------------------------------------------------------------------
TABLE_METRICS = [  # (benchmark label, Vietnamese label, decimals, unit, arrow, condition)
    ('Expected return', 'Expected return', 2, '', '↑', 'reward grounded-v2; holdout 41 entry × 3 manifest'),
    ('P(goal)', 'P(goal)', 3, '', '↑', 'như trên'),
    ('P(detected)', 'P(detected)', 3, '', '↓', 'mô hình phát hiện U(0;0,2) theo edge'),
    ('Expected actions', 'Số action kỳ vọng', 2, '', '↓', 'Q đi tiếp sau failure, không dừng chủ động'),
    ('Cold inference latency (s)', 'Cold latency (s)', 4, ' s', '↓', 'Q: nạp Q-table + quyết định đầu; Dijkstra: lập đường; Greedy: quyết định đầu'),
    ('Warm / cached latency per decision (s)', 'Warm / cached latency (µs/quyết định)', 3, ' µs', '↓', 'Q: bảng đã nạp; Dijkstra: đọc đường đã lưu; Greedy: mỗi quyết định'),
    ('Peak serving RAM, cold (bytes)', 'Serving RAM lạnh (MiB)', 2, ' MiB', '↓', 'tracemalloc; không gồm RAM train. Đường Dijkstra đã lưu = 145 byte'),
    ('Training time (s)', 'Thời gian train (s)', 1, ' s', '↓', 'Q: mỗi task × seed; baseline không cần train'),
    ('Choke top-3 delta_V', 'Choke top-3 ΔV', 2, '', '↑', 'counterfactual trên bản sao graph, budget 3 edge'),
    ('Choke top-3 delta_P_goal', 'Choke top-3 ΔP(goal)', 3, '', '↑', 'như trên'),
    ('Alternative-edge coverage', 'Alternative-edge coverage', 3, '', '↑', 'tỷ lệ occupancy tuyến tối ưu gốc nằm trên edge bị gỡ'),
    ('Share of entries with no path to goal (top-3)', 'Tỷ lệ entry mất đường tới goal', 3, '', '↑', 'sau gỡ top-3'),
]


SCALE = {'Warm / cached latency per decision (s)': (1e6, 1e6), 'Peak serving RAM, cold (bytes)': (1, 1 / 1048576)}  # (value, diff) unit factors


def win_text(d, side, dec):
    vm, dm = SCALE.get(d['metric'], (1, 1))
    w = d[f'win_{side}']
    if w == 'n/a' or d[f'diff_{side}'] is None:
        return 'n/a'
    lab = {'win': 'Q thắng', 'loss': 'Q thua', 'open': 'chưa xác nhận'}[status(w)]
    ci = d[f'ci_{side}']
    wtl = d[f'wtl_{side}']
    return f"{lab}: {vn(d[f'diff_{side}'] * dm, dec)} [{vn(ci[0] * dm, dec)}; {vn(ci[1] * dm, dec)}], {wtl[0]}/{wtl[1]}/{wtl[2]}"


def tables():
    bm = benchmark()
    t = OUT / 'tables'
    t.mkdir(parents=True, exist_ok=True)
    md = ['# Bảng benchmark chính (holdout 41 entry, 3 manifest, 10 nhóm)', '',
          'Nguồn: `baseline_alignment_v1/main_benchmark.csv`. Số = trung bình không trọng số 10 nhóm. Ô Winner: chênh lệch nghiêng về Q '
          '[KTC 95%], số nhóm Q thắng/hòa/thua. "Q thắng" chỉ khi KTC không chứa 0 và ≥ 6/10 nhóm; với chỉ số ↓ (thấp tốt), chênh lệch dương '
          'nghĩa là Q thấp hơn.', '',
          '| Metric | Q-learning | Dijkstra ít hop | Greedy topology | Winner |', '|---|---|---|---|---|']
    rows_csv = []
    for key, label, dec, unit, arrow, cond in TABLE_METRICS:
        d = bm[key]
        vm = SCALE.get(key, (1, 1))[0]
        cells = [vn(d[p] * vm if d[p] is not None else None, dec) for p in ('q', 'dij', 'gre')]
        winner = f"vs Dijkstra — {win_text(d, 'dij', dec)}<br>vs Greedy — {win_text(d, 'gre', dec)}"
        md.append(f'| {label} {arrow} | {cells[0]} | {cells[1]} | {cells[2]} | {winner} |')
        rows_csv.append({'metric': label, 'direction': arrow, 'q_learning': d['q'], 'dijkstra_fewest_hop': d['dij'], 'greedy_topology': d['gre'],
                         'unit': unit.strip(), 'winner_vs_dijkstra': status(d['win_dij']), 'diff_vs_dijkstra_favour_q': d['diff_dij'],
                         'ci95_vs_dijkstra': d['ci_dij'], 'groups_wtl_vs_dijkstra': d['wtl_dij'], 'tasks_wtl_vs_dijkstra': d['twtl_dij'],
                         'winner_vs_greedy': status(d['win_gre']), 'diff_vs_greedy_favour_q': d['diff_gre'], 'ci95_vs_greedy': d['ci_gre'],
                         'groups_wtl_vs_greedy': d['wtl_gre'], 'tasks_wtl_vs_greedy': d['twtl_gre'], 'condition': cond})
    md += ['', '**Điều kiện áp dụng từng dòng:**', ''] + [f'- **{label}:** {cond}' for _, label, _, _, _, cond in TABLE_METRICS]
    md += ['', 'Serving RAM khi Dijkstra đã lưu đường: Q 5,92 MiB so với Dijkstra 145 byte (pickle của đường, giống nhau ở 123/123 task × manifest) — Dijkstra thắng (0/0/10). '
           'Warm latency của Dijkstra (0,035 µs) là thời gian đọc một đường đã lưu; main_benchmark.csv làm tròn thành 0.']
    (t / 'TABLE_MAIN_BENCHMARK.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    with open(t / 'TABLE_MAIN_BENCHMARK.csv', 'w', encoding='utf-8', newline='') as h:
        w = csv.DictWriter(h, fieldnames=list(rows_csv[0]))
        w.writeheader()
        for r in rows_csv:
            w.writerow({k: json.dumps(v) if isinstance(v, list) else v for k, v in r.items()})

    def from_csv(name, title, intro):
        rows = read_csv(BA / name)
        lines = [f'# {title}', '', intro, '', '| Metric | Đối thủ | Q | Đối thủ | Chênh lệch nghiêng về Q | KTC 95% | Nhóm thắng/hòa/thua |', '|---|---|---|---|---|---|---|']
        for r in rows:
            lines.append(f"| {r['metric']} | {r['opponent']} | {r['Q']} | {r['opponent_value']} | {r['improvement_favour_Q']} | {r['ci95']} | {r['groups_w_t_l']} |")
        return lines
    s = from_csv('rl_strengths_traditional.csv', 'Metric Q thắng thật (holdout)', 'Nguồn: `rl_strengths_traditional.csv`. Luật: chênh lệch nghiêng về Q, '
                 'KTC 95% không chứa 0, Q tốt hơn ≥ 6/10 nhóm.')
    s += ['', 'Ghi chú: cold latency chỉ đúng khi Dijkstra phải lập đường; Q cần khoảng 40 s train mỗi task. Ba chỉ số choke của Greedy topology '
          'trùng Dijkstra ít hop vì top-3 của hai baseline trùng nhau ở 123/123 task × manifest.']
    (t / 'TABLE_RL_STRENGTHS.md').write_text('\n'.join(s) + '\n', encoding='utf-8')
    lim = from_csv('limitations_traditional.csv', 'Metric Q thua hoặc chưa xác nhận (holdout)', 'Nguồn: `limitations_traditional.csv`. Mọi dòng '
                   'không đạt luật thắng: Q thua (KTC nằm phía đối thủ) hoặc chưa xác nhận (KTC chứa 0).')
    lim += ['', 'Không được viết "Q thắng Greedy về expected return": +7,75 có KTC [−0,42; 15,92] chứa 0.']
    (t / 'TABLE_RL_LIMITATIONS.md').write_text('\n'.join(lim) + '\n', encoding='utf-8')
    (t / 'TABLE_METHOD_INFORMATION.md').write_text('\n'.join([
        '# Thông tin mỗi phương pháp được dùng khi ra quyết định', '',
        '| Phương pháp | Graph / topology | Goal | Action hợp lệ, edge đã fail | ps / pf / pd | Reward | Huấn luyện | Lập lại kế hoạch |',
        '|---|---|---|---|---|---|---|---|',
        '| Q-learning C5 (goal-aware filtered) | qua filter khả năng tới goal | có | có | không (chỉ học qua mẫu outcome) | có (mẫu reward) | 50.000 episode / task / seed | policy phản ứng theo state |',
        '| Dijkstra ít hop truyền thống | có (cost = 1) | có | không (lập một lần) | không | không | không | không (static-abort) |',
        '| Greedy topology truyền thống | có (hop tới goal) | có | có | không | không | không | chọn lại sau failure |', '',
        'Đối chứng mạnh bổ sung (không thuộc bảng chính): Dijkstra −ln(ps) và Greedy theo ps đọc ps của toàn graph; DP oracle biết toàn bộ mô hình.']) + '\n', encoding='utf-8')
    (t / 'TABLE_REWARD_OUTCOMES.md').write_text('\n'.join([
        '# Reward theo outcome (reward_profile_rigaki_goel_v1)', '',
        '| Outcome | Thành phần | Reward ròng của bước | Kết thúc episode | Nguồn |', '|---|---|---|---|---|',
        '| Action thành công (chưa tới goal) | step −1 | −1 | không | hệ số step: Rigaki et al., ICAART 2024 |',
        '| Action thất bại (failure) | step −1 | −1 | không; edge bị chặn tới hết episode | hệ số step: Rigaki; luật chặn edge: quy ước triển khai |',
        '| Tới goal | step −1 + goal +100 | **+99** | có | hệ số goal: Rigaki; giá trị ròng là suy ra |',
        '| Bị phát hiện (detection) | step −1 + detection −50 | **−51** | có | hệ số detection: Rigaki; giá trị ròng là suy ra |',
        '| Action bị mask / không thực hiện | — | 0 | — | quy ước triển khai |',
        '| Dead-end, hết horizon | không cộng thêm | 0 bổ sung | có | quy ước triển khai |', '',
        'Xác suất mỗi edge: pf, pd ~ U(0; 0,2) lấy một lần cho mỗi manifest, ps = 1 − pf − pd (Goel et al., GECCO 2022, DOI 10.1145/3512290.3528729). '
        'Đây là giả định mô phỏng chung, không phải xác suất đo được của từng kỹ thuật AD.']) + '\n', encoding='utf-8')
    choke = ['# Kết quả choke-point (counterfactual top-3, holdout)', '',
             'Mỗi phương pháp xếp hạng edge bằng occupancy chính xác của policy của nó; gỡ 3 edge trên bản sao graph; DP chính xác đo attacker tối ưu. '
             'Không có thao tác nào trên AD thật.', '',
             '| Chỉ số | Q-learning | Dijkstra ít hop | Greedy topology | Q so với Dijkstra | Q so với Greedy |', '|---|---|---|---|---|---|']
    for key, label, dec, *_ in TABLE_METRICS[8:]:
        d = bm[key]
        choke.append(f"| {label} | {vn(d['q'], dec)} | {vn(d['dij'], dec)} | {vn(d['gre'], dec)} | {win_text(d, 'dij', dec)} | {win_text(d, 'gre', dec)} |")
    choke += ['', 'Top-3 của Greedy topology trùng Dijkstra ít hop ở 123/123 task × manifest (Greedy đi đúng đường fewest-hop từ state đầu). '
              'Padding top-3: 0 ở cả hai baseline.']
    (t / 'TABLE_CHOKE_RESULTS.md').write_text('\n'.join(choke) + '\n', encoding='utf-8')
    (t / 'TABLE_PRACTICAL_TRADEOFFS.md').write_text('\n'.join([
        '# Đánh đổi thực tiễn', '',
        '| Tình huống triển khai | Phù hợp hơn | Lý do (số holdout) |', '|---|---|---|',
        '| Xác suất từng bước không biết trước, cần policy phản ứng theo failure | Q-learning | return 50,56 so với 37,79 (Dijkstra ít hop); P(goal) 0,643 so với 0,527 |',
        '| Cần xếp hạng choke point để kiểm chứng phản thực tế | Q-learning | ΔV 22,79 so với 18,30; coverage 0,538 so với 0,300 |',
        '| Ưu tiên ít bước nhất | Dijkstra ít hop | 2,42 action so với 3,53 |',
        '| Không muốn chi phí train | Dijkstra / Greedy | Q cần ≈ 40 s train mỗi task × seed |',
        '| Đường có thể lưu sẵn, cần latency/RAM tối thiểu mỗi quyết định | Dijkstra (đường đã lưu) | 0,035 µs và 145 byte |',
        '| RAM phục vụ cực thấp | Greedy topology | 0,25 MiB so với 5,92 MiB |',
        '| Xác suất từng edge đã biết đầy đủ | Dijkstra −ln(ps) (đối chứng mạnh) | return 54,07 so với Q 50,56; Q thua cả choke point |']) + '\n', encoding='utf-8')
    print('tables written')


# ---- svg helpers ----------------------------------------------------------------------------------------------------------------
FONT = "font-family=\"Segoe UI, Arial, sans-serif\""


def svg_open(w, h, title):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">',
            f'<rect width="{w}" height="{h}" fill="{SURFACE}"/>',
            f'<text x="24" y="34" {FONT} font-size="20" font-weight="600" fill="{INK}">{escape(title)}</text>']


def legend(x, y, keys=('q', 'dij', 'gre')):
    out = []
    for i, k in enumerate(keys):
        xx = x + i * 210
        out.append(f'<rect x="{xx}" y="{y - 11}" width="14" height="14" rx="3" fill="{COLORS[k]}"/>')
        out.append(f'<text x="{xx + 20}" y="{y + 1}" {FONT} font-size="14" fill="{INK2}">{escape(NAMES[k])}</text>')
    return out


def bar_panel(x0, y0, w, h, title, values, fmt, ci=None, log=False, note=None, ymax=None, tickfmt=None):
    """values: {key: v}; ci: {key: (lo, hi)} or None. Returns svg parts. Bars rounded at the data end, 2px gaps, value labels."""
    out = [f'<text x="{x0}" y="{y0 - 14}" {FONT} font-size="15" font-weight="600" fill="{INK}">{escape(title)}</text>']
    keys = [k for k in ('q', 'dij', 'gre') if values.get(k) is not None]
    vals = [values[k] for k in keys]
    hi_vals = vals + ([c[1] for c in ci.values() if c] if ci else [])
    top = ymax or (max(hi_vals) * 1.18 if not log else max(hi_vals))
    if log:
        lo_exp = math.floor(math.log10(min(v for v in vals if v > 0)))
        hi_exp = math.ceil(math.log10(top)) + 0.3
        scale = lambda v: h * (math.log10(max(v, 10 ** lo_exp)) - lo_exp) / (hi_exp - lo_exp)  # noqa: E731
        ticks = [10 ** e for e in range(lo_exp, math.ceil(hi_exp))]
    else:
        scale = lambda v: h * v / top  # noqa: E731
        step = 10 ** math.floor(math.log10(top / 4))
        for m in (1, 2, 2.5, 5, 10):
            if top / (step * m) <= 6:
                step *= m
                break
        ticks = [i * step for i in range(int(top / step) + 1)]
    base = y0 + h
    for tv in ticks:
        y = base - scale(tv)
        out.append(f'<line x1="{x0}" y1="{y:.1f}" x2="{x0 + w}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{x0 - 8}" y="{y + 4:.1f}" {FONT} font-size="12" fill="{MUTED}" text-anchor="end">{escape((tickfmt or fmt)(tv))}</text>')
    out.append(f'<line x1="{x0}" y1="{base}" x2="{x0 + w}" y2="{base}" stroke="{MUTED}" stroke-width="1"/>')
    slot = w / len(keys)
    bw = min(70, slot * 0.55)
    for i, k in enumerate(keys):
        v = values[k]
        bh = max(1.5, scale(v))
        bx = x0 + slot * i + (slot - bw) / 2
        out.append(f'<path d="M{bx:.1f},{base} V{base - bh + 4:.1f} Q{bx:.1f},{base - bh:.1f} {bx + 4:.1f},{base - bh:.1f} H{bx + bw - 4:.1f} '
                   f'Q{bx + bw:.1f},{base - bh:.1f} {bx + bw:.1f},{base - bh + 4:.1f} V{base} Z" fill="{COLORS[k]}">'
                   f'<title>{escape(NAMES[k])}: {escape(fmt(v))}</title></path>')
        label_y = base - bh - 8
        if ci and ci.get(k):
            lo, hi = ci[k]
            ylo, yhi = base - scale(lo), base - scale(hi)
            cx = bx + bw / 2
            out.append(f'<line x1="{cx:.1f}" y1="{ylo:.1f}" x2="{cx:.1f}" y2="{yhi:.1f}" stroke="{INK}" stroke-width="2"/>')
            for yy in (ylo, yhi):
                out.append(f'<line x1="{cx - 7:.1f}" y1="{yy:.1f}" x2="{cx + 7:.1f}" y2="{yy:.1f}" stroke="{INK}" stroke-width="2"/>')
            label_y = min(label_y, yhi - 8)
        out.append(f'<text x="{bx + bw / 2:.1f}" y="{label_y:.1f}" {FONT} font-size="13" font-weight="600" fill="{INK}" text-anchor="middle">{escape(fmt(v))}</text>')
        out.append(f'<text x="{bx + bw / 2:.1f}" y="{base + 20}" {FONT} font-size="13" fill="{INK2}" text-anchor="middle">{escape(NAMES[k].split(" (")[0])}</text>')
    if note:
        out.append(f'<text x="{x0}" y="{base + 42}" {FONT} font-size="12" fill="{MUTED}">{escape(note)}</text>')
    return out


def save(name, parts, caption):
    f = OUT / 'figures'
    f.mkdir(parents=True, exist_ok=True)
    (f / f'{name}.svg').write_text('\n'.join(parts + ['</svg>']), encoding='utf-8')
    (f / f'{name}.md').write_text(caption, encoding='utf-8')


def figures():
    bm = benchmark()
    ci = group_ci()
    v3 = lambda key: {k: bm[key][k] for k in ('q', 'dij', 'gre')}  # noqa: E731
    c3 = lambda key: {k: ci[(key, k)][1:] for k in ('q', 'dij', 'gre')}  # noqa: E731
    f2 = lambda x: vn(x, 2)  # noqa: E731
    f3 = lambda x: vn(x, 3)  # noqa: E731
    W, H = 900, 540
    ci_note = 'Thanh lỗi: KTC 95% của trung bình 10 nhóm (t-interval, từ traditional_group_summary.csv).'

    def cap(title, body):
        return f'# {title}\n\n{body}\n'
    # 1 expected return
    p = svg_open(W, H, 'Expected return trên holdout (cao hơn là tốt)') + legend(24, 64)
    p += bar_panel(110, 120, 720, 320, 'Expected return ↑', v3('Expected return'), f2, c3('return'), note=ci_note)
    save('fig_expected_return', p, cap('Hình: Expected return (holdout)', 'Q-learning 50,56; Dijkstra ít hop 37,79; Greedy topology 42,81. '
         'Q thắng Dijkstra ít hop (+12,77, KTC [3,92; 21,63], 10/10 nhóm). So với Greedy topology +7,75 nhưng KTC [−0,42; 15,92] chứa 0 nên '
         '**chưa xác nhận** — không được viết Q thắng Greedy về return. ' + ci_note + ' Kết luận thắng/thua dùng KTC của chênh lệch ghép cặp theo '
         'nhóm (bảng chính), không dùng mức chồng lấn thanh lỗi.'))
    # 2 goal / detection small multiples
    p = svg_open(W, H, 'P(goal) và P(detected) trên holdout') + legend(24, 64)
    p += bar_panel(90, 130, 330, 300, 'P(goal) ↑ (cao hơn là tốt)', v3('P(goal)'), f3, c3('p_goal'), ymax=1.0)
    p += bar_panel(530, 130, 330, 300, 'P(detected) ↓ (thấp hơn là tốt)', v3('P(detected)'), f3, c3('p_detected'), ymax=0.5)
    p.append(f'<text x="24" y="{H - 22}" {FONT} font-size="12" fill="{MUTED}">{escape(ci_note)}</text>')
    save('fig_goal_detection', p, cap('Hình: P(goal) và P(detected)', 'Hai panel, mỗi panel một trục riêng. P(goal): Q 0,643 > Dijkstra ít hop '
         '0,527 (Q thắng, 10/10) và Greedy 0,601 (chưa xác nhận). P(detected) **thấp hơn là tốt**: Q 0,204 < Dijkstra 0,250 (Q thắng, 9/10) và '
         '< Greedy 0,289 (Q thắng, 10/10). Không suy ra "Q kín đáo hơn mọi baseline": Dijkstra −ln(ps) (đối chứng mạnh) có 0,168.'))
    # 3 expected actions
    p = svg_open(W, H, 'Số action kỳ vọng (thấp hơn là tốt)') + legend(24, 64)
    p += bar_panel(110, 120, 720, 320, 'Expected actions ↓', v3('Expected actions'), f2, c3('expected_actions'), note=ci_note)
    save('fig_expected_actions', p, cap('Hình: Số action kỳ vọng', 'Q 3,53; Dijkstra ít hop 2,42; Greedy topology 2,82. **Q thua cả hai** '
         '(0/0/10 nhóm): Q đi tiếp sau failure và không dừng chủ động, đổi lấy return và P(goal) cao hơn Dijkstra ít hop.'))
    # 4 choke delta
    p = svg_open(W, H, 'Choke-point top-3: mức giảm attacker tối ưu (counterfactual)') + legend(24, 64)
    p += bar_panel(90, 130, 330, 300, 'ΔV ↑', v3('Choke top-3 delta_V'), f2, c3('choke_delta_V'))
    p += bar_panel(530, 130, 330, 300, 'ΔP(goal) ↑', v3('Choke top-3 delta_P_goal'), f3, c3('choke_delta_P_goal'))
    p.append(f'<text x="24" y="{H - 22}" {FONT} font-size="12" fill="{MUTED}">{escape(ci_note + " Gỡ edge trên bản sao graph; không áp dụng lên AD thật.")}</text>')
    save('fig_choke_delta', p, cap('Hình: Choke-point top-3', 'ΔV: Q 22,79 so với 18,30 (cả hai baseline; Q thắng +4,50, 8 thắng/2 hòa). '
         'ΔP(goal): 0,234 so với 0,208 (Q thắng +0,026, 6/10). Hai baseline có cùng top-3 ở 123/123 task × manifest nên cột bằng nhau. '
         'Kiểm chứng phản thực tế trên bản sao graph, không phải remediation trên AD thật. So với Dijkstra −ln(ps) (đối chứng mạnh), Q thua.\n\n'
         'Thanh lỗi từng phương pháp rộng vì mức ΔV khác nhau nhiều giữa 10 nhóm (từ 0,00 ở nhóm 3 với baseline tới 71,99 ở nhóm 2 với Q). Kết luận thắng dựa trên '
         '**chênh lệch ghép cặp** theo nhóm: ΔV +4,50 [1,93; 7,07], ΔP(goal) +0,026 [0,008; 0,045] — cả hai KTC không chứa 0. Không đọc mức chồng '
         'lấn thanh lỗi như "không khác biệt".'))
    # 5 coverage
    p = svg_open(W, H, 'Alternative-edge coverage (cao hơn là tốt)') + legend(24, 64)
    p += bar_panel(110, 120, 720, 320, 'Coverage ↑', v3('Alternative-edge coverage'), f3, c3('choke_coverage'), ymax=1.0, note=ci_note)
    save('fig_alternative_coverage', p, cap('Hình: Alternative-edge coverage', 'Tỷ lệ occupancy của tuyến tấn công tối ưu gốc nằm trên 3 edge bị gỡ. '
         'Q 0,538 so với 0,300 (Q thắng +0,238, 10/10). Lưu ý tên gọi: chỉ số đo mức trúng tuyến tối ưu, không đo số đường thay thế.'))
    # 6 latency (log, cold and warm separate panels)
    p = svg_open(W, H, 'Độ trễ suy luận (thang log, thấp hơn là tốt)') + legend(24, 64)
    lat = v3('Cold inference latency (s)')
    warm = v3('Warm / cached latency per decision (s)')
    fs = lambda x: (f'{x * 1e6:.3g} µs' if x < 1e-3 else f'{x * 1e3:.1f} ms' if x < 1 else f'{x:.2f} s').replace('.', ',')  # noqa: E731
    p += bar_panel(90, 130, 330, 300, 'Cold (khởi động lạnh) ↓', lat, fs, log=True)
    p += bar_panel(530, 130, 330, 300, 'Warm / cached (mỗi quyết định) ↓', warm, fs, log=True)
    p.append(f'<text x="24" y="{H - 22}" {FONT} font-size="12" fill="{MUTED}">Dijkstra warm = đọc đường đã lưu. Không có KTC cho từng phương pháp (chỉ có KTC chênh lệch trong bảng).</text>')
    save('fig_latency', p, cap('Hình: Độ trễ suy luận', 'Hai panel tách cold và warm/cached, thang log. Cold: Q 0,0095 s, Dijkstra ít hop 0,25 s '
         '(lập đường), Greedy 0,097 s — Q thắng Dijkstra (10/10), chưa xác nhận với Greedy. Warm/cached: Q 65 µs, Dijkstra 0,035 µs (đọc đường '
         'đã lưu), Greedy 36 ms — Dijkstra thắng Q, Q thắng Greedy (10/10). Không được viết "Q luôn nhanh hơn"; Q cần ≈ 40 s train mỗi task.'))
    # 7 serving RAM
    p = svg_open(W, H, 'RAM phục vụ (thang log, thấp hơn là tốt)') + legend(24, 64)
    ram = v3('Peak serving RAM, cold (bytes)')
    fm = lambda x: (f'{x * 1048576:.0f} B' if x < 0.01 else f'{x:.2f} MiB').replace('.', ',')  # noqa: E731
    p += bar_panel(90, 130, 330, 300, 'Lạnh (nạp / lập đường) ↓', ram, fm, log=True)
    fb = lambda b: (f'{b / 1048576:.2f} MiB' if b >= 1048576 else f'{b:.0f} B').replace('.', ',')  # noqa: E731
    sup = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')
    p += bar_panel(530, 130, 330, 300, 'Dijkstra đã lưu đường ↓ (byte)', {'q': ram['q'] * 1048576, 'dij': bm['cached_ram_bytes'], 'gre': None}, fb,
                   log=True, tickfmt=lambda b: '10' + str(round(math.log10(b))).translate(sup) + ' B')
    p.append(f'<text x="24" y="{H - 22}" {FONT} font-size="12" fill="{MUTED}">RAM phục vụ (tracemalloc); không gồm RAM train. Đường Dijkstra đã lưu = 145 byte (pickle).</text>')
    save('fig_serving_ram', p, cap('Hình: RAM phục vụ', 'Lạnh: Q 5,92 MiB, Dijkstra ít hop 17,70 MiB (lập đường), Greedy 0,25 MiB — Greedy thắng Q; '
         'so với Dijkstra chưa xác nhận (KTC chứa 0). Khi Dijkstra đã lưu đường (145 byte), Dijkstra thắng Q (0/0/10). RAM train báo cáo riêng.'))
    # 8 convergence
    conv = convergence()
    p = svg_open(W, H, 'Hội tụ của Q-learning C5 trên holdout (return chính xác của policy)')
    x0, y0, w, h = 110, 90, 720, 340
    lx = lambda e: x0 + w * (math.log10(e) - 3) / (math.log10(50000) - 3)  # noqa: E731
    ly = lambda v: y0 + h - h * (v - 30) / (60 - 30)  # noqa: E731
    for tv in range(30, 61, 5):
        p.append(f'<line x1="{x0}" y1="{ly(tv):.1f}" x2="{x0 + w}" y2="{ly(tv):.1f}" stroke="{GRID}"/>')
        p.append(f'<text x="{x0 - 8}" y="{ly(tv) + 4:.1f}" {FONT} font-size="12" fill="{MUTED}" text-anchor="end">{tv}</text>')
    for e, lab in ((1000, '1k'), (5000, '5k'), (10000, '10k'), (25000, '25k'), (50000, '50k')):
        p.append(f'<text x="{lx(e):.1f}" y="{y0 + h + 22}" {FONT} font-size="12" fill="{MUTED}" text-anchor="middle">{lab}</text>')
    for val, k, lab in ((37.79, 'dij', 'Dijkstra ít hop (cuối) 37,79'), (42.81, 'gre', 'Greedy topology (cuối) 42,81')):
        p.append(f'<line x1="{x0}" y1="{ly(val):.1f}" x2="{x0 + w}" y2="{ly(val):.1f}" stroke="{COLORS[k]}" stroke-width="2" stroke-dasharray="6 5"/>')
        p.append(f'<text x="{x0 + w - 4}" y="{ly(val) - 6:.1f}" {FONT} font-size="12" fill="{INK2}" text-anchor="end">{escape(lab)}</text>')
    pts = ' '.join(f'{lx(e):.1f},{ly(v):.1f}' for e, v in conv)
    p.append(f'<polyline points="{pts}" fill="none" stroke="{COLORS["q"]}" stroke-width="2"/>')
    for e, v in conv:
        p.append(f'<circle cx="{lx(e):.1f}" cy="{ly(v):.1f}" r="5" fill="{COLORS["q"]}" stroke="{SURFACE}" stroke-width="2"><title>{e:,} episode:'.replace(',', '.') + f' {vn(v, 1)}</title></circle>')
        p.append(f'<text x="{lx(e) + (16 if e == 1000 else 0):.1f}" y="{ly(v) + (24 if e == 1000 else -12):.1f}" {FONT} font-size="13" font-weight="600" '
                 f'fill="{INK}" text-anchor="{"start" if e == 1000 else "middle"}">{vn(v, 1)}</text>')
    p.append(f'<text x="{x0 + w / 2}" y="{y0 + h + 46}" {FONT} font-size="13" fill="{INK2}" text-anchor="middle">Số episode train (thang log)</text>')
    p.append(f'<text x="24" y="{H - 14}" {FONT} font-size="12" fill="{MUTED}">Đường liền: Q-learning C5. Đường đứt: giá trị cuối của baseline (không huấn luyện) để tham chiếu.</text>')
    save('fig_q_convergence', p, cap('Hình: Hội tụ Q-learning C5', 'Return chính xác của policy Q tại 1k / 5k / 10k / 25k / 50k episode: '
         '38,0 / 45,3 / 47,2 / 49,0 / 50,6 (trung bình holdout, nguồn final_evaluation_v1). Return vẫn tăng ở 50k (chưa bão hòa). Đường đứt là giá trị '
         'cuối của hai baseline truyền thống, chỉ để tham chiếu.'))
    # 9 win/loss matrix
    rows = TABLE_METRICS
    cw, rh = 230, 30
    Hm = 120 + rh * len(rows) + 90
    p = svg_open(W, Hm, 'Ma trận thắng / thua của Q trên holdout (luật thống kê khóa trước)')
    x0, y0 = 300, 100
    for j, head in enumerate(('so với Dijkstra ít hop', 'so với Greedy topology')):
        p.append(f'<text x="{x0 + cw * j + cw / 2}" y="{y0 - 12}" {FONT} font-size="14" font-weight="600" fill="{INK}" text-anchor="middle">{head}</text>')
    for i, (key, label, *_rest) in enumerate(rows):
        y = y0 + rh * i
        p.append(f'<text x="{x0 - 12}" y="{y + 20}" {FONT} font-size="13" fill="{INK}" text-anchor="end">{escape(label)} {_rest[2]}</text>')
        for j, side in enumerate(('dij', 'gre')):
            stt = status(bm[key][f'win_{side}'])
            color, icon, lab = STATUS[stt]
            fg = '#ffffff' if stt in ('win', 'loss') else INK
            p.append(f'<rect x="{x0 + cw * j + 2}" y="{y + 2}" width="{cw - 4}" height="{rh - 4}" rx="4" fill="{color}"><title>{escape(label)}: {lab}</title></rect>')
            p.append(f'<text x="{x0 + cw * j + cw / 2}" y="{y + 20}" {FONT} font-size="13" font-weight="600" fill="{fg}" text-anchor="middle">{icon} {lab}</text>')
    ly0 = y0 + rh * len(rows) + 34
    for i, stt in enumerate(('win', 'loss', 'open', 'na')):
        color, icon, lab = STATUS[stt]
        p.append(f'<rect x="{24 + i * 200}" y="{ly0 - 12}" width="14" height="14" rx="3" fill="{color}"/>')
        p.append(f'<text x="{44 + i * 200}" y="{ly0}" {FONT} font-size="13" fill="{INK2}">{icon} {lab}</text>')
    p.append(f'<text x="24" y="{ly0 + 28}" {FONT} font-size="12" fill="{MUTED}">Q thắng = chênh lệch nghiêng về Q, KTC 95% không chứa 0, Q tốt hơn ≥ 6/10 nhóm.</text>')
    save('fig_win_loss_matrix', p, cap('Hình: Ma trận thắng / thua', 'Mỗi ô ghi biểu tượng + nhãn (không chỉ dựa vào màu). Q thắng Dijkstra ít hop: '
         'return, P(goal), P(detected), cold latency, ΔV, ΔP(goal), coverage. Q thắng Greedy topology: P(detected), warm latency, ΔV, ΔP(goal), '
         'coverage. Q thua: số action (cả hai), training time (cả hai), warm latency và RAM khi Dijkstra lưu đường, RAM so với Greedy. Chưa xác '
         'nhận: return / P(goal) / cold latency so với Greedy, RAM lạnh so với Dijkstra, tỷ lệ mất đường tới goal.'))
    print('figures written')


CHANGED = {  # section 8+ code footprint: new files, plus the one appended registration in service.py
    'new': ['src/rladpath/api/grounded_v2_api.py', 'src/rladpath/experiment_v2/grounded_analysis_v1.py',
            'src/rladpath/experiment_v2/grounded_q_cache_v1.py', 'tests/test_grounded_v2_integration.py',
            'scripts/rl_final_integration_build.py', 'scripts/rl_final_demo_audit.py', 'scripts/rl_final_demo_run.py',
            'frontend/src/services/grounded-v2.ts', 'frontend/src/components/grounded/GroundedResultView.tsx',
            'frontend/src/pages/GroundedAnalysisPage.tsx', 'frontend/src/pages/RlFinalResultsPage.tsx',
            'frontend/src/test/grounded-v2.test.tsx', 'frontend/src/test/fixtures/grounded_v2_acl.json',
            'frontend/src/test/fixtures/rl_final_results.json'],
    'modified': ['src/rladpath/api/service.py', 'frontend/src/App.tsx', 'frontend/src/components/layout/Layout.tsx',
                 'frontend/src/test/review2-ux.test.tsx']}
PROTECTED = ['src/rladpath/evaluation/choke_point_ground_truth.py', 'src/rladpath/data/snapshot_importer.py', 'src/rladpath/api/intake.py',
             'src/rladpath/experiment_v2/v22.py', 'src/rladpath/experiment_v2/adaptive_gate.py', 'src/rladpath/planning.py',
             'src/rladpath/env/attack_path_env.py', 'src/rladpath/actions/action_model.py',
             'src/rladpath/experiment_v2/unified_v22.py', 'src/rladpath/experiment_v2/policies.py',
             'src/rladpath/experiment_v2/traditional_baselines_v1.py', 'src/rladpath/training/grounded_q_trainer_v2.py',
             'src/rladpath/training/q_trainer_counted.py', 'src/rladpath/env/grounded_transition_v2.py',
             'src/rladpath/env/grounded_exact_eval_v2.py', 'src/rladpath/experiment_v2/choke_ranking_v1.py',
             'configs/grounded_v2_c5_freeze.yaml', 'configs/reward_profile_rigaki_goel_v1.yaml']


def integrity_after(service_before=None):
    """Compare with integrity_before.json; service.py may only have gained the appended router registration."""
    before = json.loads((OUT / 'integrity_before.json').read_text(encoding='utf-8'))
    ev = {p: {'before': s, 'after': sha(ROOT / p)} for p, s in before['evidence'].items()}
    old = {p: {'before': s, 'after': sha(ROOT / p)} for p, s in before['old_locked_dependencies'].items()}
    svc = None
    if service_before:
        a, b = Path(service_before).read_bytes(), (ROOT / 'src/rladpath/api/service.py').read_bytes()
        svc = {'prefix_unchanged': b.startswith(a), 'appended': b[len(a):].decode('utf-8') if b.startswith(a) else None}
    data = {'taken': time.strftime('%Y-%m-%d %H:%M:%S %z'), 'stage': 'rl_final_integration_v1 section 8+',
            'evidence_unchanged': all(v['before'] == v['after'] for v in ev.values()),
            'evidence_changed': [p for p, v in ev.items() if v['before'] != v['after']],
            'old_locked_dependencies_unchanged': all(v['before'] == v['after'] for v in old.values()),
            'old_locked_changed': [p for p, v in old.items() if v['before'] != v['after']],
            'service_py': svc, 'protected_and_core_sources_sha256_now': {p: sha(ROOT / p) for p in PROTECTED},
            'protected_sources_edited_this_stage': [],
            'code_footprint': CHANGED, 'code_footprint_sha256': {p: sha(ROOT / p) for p in CHANGED['new'] + CHANGED['modified'] if (ROOT / p).exists()},  # A3 demo files retired 2026-11-05
            'q_retrained_on_holdout': False, 'thesis_numbers_changed': False, 'evidence': ev, 'old_locked_dependencies': old}
    (OUT / 'integrity_after.json').write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
    print({k: data[k] for k in ('evidence_unchanged', 'old_locked_dependencies_unchanged')}, svc and svc['prefix_unchanged'])


if __name__ == '__main__':
    {'manifest': manifest, 'tables': tables, 'figures': figures, 'integrity_after': integrity_after}[sys.argv[1]](*sys.argv[2:])

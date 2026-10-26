"""Machine-readable aggregation and dependency-free SVG figures for Checkpoint C."""
from __future__ import annotations

import csv, hashlib, json, math, random, statistics
from pathlib import Path
from typing import Any, Dict, Iterable, List

COLORS = {'q_learning': '#7056b0', 'bfs': '#2563eb', 'dijkstra': '#d97706'}


def source_fingerprint(paths: Iterable[Path], repository_root: Path) -> str:
    root=Path(repository_root).resolve()
    records=[(Path(p).resolve().relative_to(root).as_posix(),sha256_file(Path(p))) for p in paths]
    return hashlib.sha256(json.dumps(records,separators=(',',':')).encode()).hexdigest()


def bootstrap_mean_ci95(values: List[float], *, seed: int = 4242, iterations: int = 10000) -> Dict[str,float]:
    if not values: raise ValueError('values must not be empty')
    rng=random.Random(seed); n=len(values)
    samples=sorted(math.fsum(rng.choice(values) for _ in range(n))/n for _ in range(iterations))
    return {'mean':statistics.mean(values),'ci95_lower':samples[int(.025*iterations)],'ci95_upper':samples[int(.975*iterations)-1]}


def hierarchical_mean_ci95(matrix: Dict[int,List[float]], *, seed: int = 4242, iterations: int = 10000) -> Dict[str,float]:
    model_ids=sorted(matrix); count=len(next(iter(matrix.values())))
    rng=random.Random(seed); samples=[]
    for _ in range(iterations):
        indices=[rng.randrange(count) for _ in range(count)]
        selected=[rng.choice(model_ids) for _ in model_ids]
        samples.append(statistics.mean(math.fsum(matrix[m][i] for i in indices)/count for m in selected))
    samples.sort(); observed=statistics.mean(statistics.mean(matrix[m]) for m in model_ids)
    return {'mean':observed,'ci95_lower':samples[int(.025*iterations)],'ci95_upper':samples[int(.975*iterations)-1]}


def learned_action_rate(rows: Iterable[Dict[str,Any]]) -> float:
    rows=list(rows); learned=sum(int(r.get('learned_action_count',0)) for r in rows); fallback=sum(int(r.get('fallback_action_count',0)) for r in rows)
    return learned/(learned+fallback) if learned+fallback else 0.0


def full_convergence_gate(row: Dict[str,Any]) -> bool:
    return (row['success_rate']>=.9 and row['replay_validity']==1.0 and row['successful_training_seed_rate']>=.8
            and row['learned_action_rate']>=.95 and row['moving_mean_stable']
            and row['mean_return']>row['bfs_mean_return'] and row['mean_return']>row['dijkstra_mean_return']
            and row['ci95_vs_bfs_lower']>0 and row['ci95_vs_dijkstra_lower']>0)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def write_csv(path: Path, rows: List[Dict[str, Any]], fields: List[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else [])
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def rows_from_metrics(benchmark_id: str, training_seed: int | None, checkpoint: int, method: str,
                      metrics: Dict[str, Any], q_size: int | None, training_seconds: float) -> List[Dict[str, Any]]:
    return [{
        'benchmark_id': benchmark_id, 'training_seed': training_seed,
        'checkpoint_episode': checkpoint, 'evaluation_seed': trace['seed'], 'method': method,
        'return': metrics['returns'][i], 'success': bool(metrics['successes'][i]),
        'detection': metrics['traces'][i]['steps'] and sum(bool(s.get('detected')) for s in metrics['traces'][i]['steps']) or 0,
        'effort': sum(float(s.get('reward_breakdown', {}).get('effort_component', 0.0)) * -1.0 for s in metrics['traces'][i]['steps']),
        'execution_steps': metrics['path_lengths'][i],
        'replay_valid': bool(metrics['replay_rows'][i]['trace_valid']),
        'q_table_size': q_size, 'training_seconds': training_seconds,
        'learned_action_count': sum(s.get('selection_source') == 'learned_q' for s in metrics['traces'][i]['steps']),
        'fallback_action_count': sum(str(s.get('selection_source','')).startswith('fallback_') for s in metrics['traces'][i]['steps']),
    } for i, trace in enumerate(metrics['traces'])]


def aggregate(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[tuple, List[Dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((int(row['checkpoint_episode']), str(row['method'])), []).append(row)
    out = []
    for (checkpoint, method), group in sorted(groups.items()):
        is_q = method == 'q_learning'
        seed_ids=sorted({int(r['training_seed']) for r in group if r.get('training_seed') not in (None,'')})
        model_means = []
        by_metric = {k: [] for k in ('success','replay_valid','detection','effort','execution_steps')}
        for seed in seed_ids:
            seed_rows = [r for r in group if int(r['training_seed']) == seed]
            values = [float(r['return']) for r in seed_rows]
            model_means.append(math.fsum(values) / len(values))
            for key in by_metric:
                by_metric[key].append(statistics.mean(float(r[key]) for r in seed_rows))
        if is_q:
            return_ci=hierarchical_mean_ci95({seed:[float(r['return']) for r in group if int(r['training_seed'])==seed] for seed in seed_ids})
        else:
            unique={int(r['evaluation_seed']):r for r in group}; group=list(unique.values())
            values=[float(r['return']) for r in group]; model_means=values; return_ci=bootstrap_mean_ci95(values)
            by_metric={key:[float(r[key]) for r in group] for key in by_metric}
        def metric_ci(key):
            vals=by_metric[key]; avg=statistics.mean(vals)
            err=1.96*statistics.stdev(vals)/math.sqrt(len(vals)) if len(vals)>1 else 0.0
            return avg,avg-err,avg+err
        success,replay,detection,effort,steps=(metric_ci(k) for k in by_metric)
        out.append({
            'checkpoint_episode': checkpoint, 'method': method, 'mean_return': return_ci['mean'],
            'median_return': statistics.median(model_means),
            'std_return': statistics.stdev(model_means) if len(model_means) > 1 else 0.0,
            'std_across_training_seeds': (statistics.stdev(model_means) if len(model_means) > 1 else 0.0) if is_q else None,
            'min_return': min(model_means), 'max_return': max(model_means),
            'ci95_lower': return_ci['ci95_lower'], 'ci95_upper': return_ci['ci95_upper'],
            'success_rate': success[0], 'success_ci95_lower': success[1], 'success_ci95_upper': success[2],
            'replay_validity': replay[0], 'replay_ci95_lower': replay[1], 'replay_ci95_upper': replay[2],
            'mean_detection': detection[0], 'detection_ci95_lower': detection[1], 'detection_ci95_upper': detection[2],
            'mean_effort': effort[0], 'effort_ci95_lower': effort[1], 'effort_ci95_upper': effort[2],
            'mean_execution_steps': steps[0], 'steps_ci95_lower': steps[1], 'steps_ci95_upper': steps[2],
            'model_count': len(seed_ids) if is_q else 0,
            'unique_evaluation_seed_count': len({int(r['evaluation_seed']) for r in group}),
            'raw_row_count': len(group),
            'learned_action_rate': learned_action_rate(group) if is_q else None,
        })
    return out


def convergence_rows(aggregates: List[Dict[str, Any]], checkpoints: List[int]) -> List[Dict[str, Any]]:
    q = {int(r['checkpoint_episode']): r for r in aggregates if r['method'] == 'q_learning'}
    seed_gate = {}
    # aggregate success-rate threshold is supplemented by the per-seed gate in the runner.
    out = []
    for i, cp in enumerate(checkpoints):
        row = q[cp]; recent = [q[x]['mean_return'] for x in checkpoints[max(0, i-2):i+1]]
        stable = len(recent) == 3 and max(recent) - min(recent) <= 1.0
        out.append({'checkpoint_episode': cp, 'mean_return': row['mean_return'],
                    'success_rate': row['success_rate'], 'replay_validity': row['replay_validity'],
                    'moving_three_checkpoint_delta': max(recent)-min(recent) if len(recent)==3 else None,
                    'moving_mean_stable': stable})
    return out


def _esc(value: Any) -> str:
    return str(value).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')


def line_svg(path: Path, title: str, x_label: str, y_label: str,
             series: Dict[str, List[tuple]], *, y_zero: bool = True,
             intervals: Dict[str,List[tuple]] | None = None,
             x_intervals: Dict[str,List[tuple]] | None = None,
             vertical_markers: List[tuple] | None = None) -> None:
    width, height, left, top, right, bottom = 900, 520, 90, 55, 30, 75
    values = [y for pts in series.values() for _, y in pts]
    if intervals:
        values.extend(v for bounds in intervals.values() for _,lo,hi in bounds for v in (lo,hi))
    xs = [x for pts in series.values() for x, _ in pts]
    if x_intervals: xs.extend(v for bounds in x_intervals.values() for _,lo,hi in bounds for v in (lo,hi))
    ymin = min(0.0, min(values)) if y_zero else min(values); ymax = max(values)
    if ymax == ymin: ymax = ymin + 1
    xmin, xmax = min(xs), max(xs)
    if xmax == xmin: xmax = xmin + 1
    px=lambda x:left+(x-xmin)/(xmax-xmin)*(width-left-right)
    py=lambda y:top+(ymax-y)/(ymax-ymin)*(height-top-bottom)
    parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           '<rect width="100%" height="100%" fill="white"/>',
           f'<text x="{width/2}" y="28" text-anchor="middle" font-family="sans-serif" font-size="18">{_esc(title)}</text>',
           f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height-bottom}" stroke="#333"/>',
           f'<line x1="{left}" y1="{height-bottom}" x2="{width-right}" y2="{height-bottom}" stroke="#333"/>']
    for i in range(6):
        y=ymin+(ymax-ymin)*i/5; yy=py(y)
        parts += [f'<line x1="{left}" y1="{yy:.2f}" x2="{width-right}" y2="{yy:.2f}" stroke="#eee"/>',
                  f'<text x="{left-8}" y="{yy+4:.2f}" text-anchor="end" font-family="sans-serif" font-size="11">{y:.2f}</text>']
    for name, pts in series.items():
        color=COLORS.get(name, '#4e806b'); coords=' '.join(f'{px(x):.2f},{py(y):.2f}' for x,y in pts)
        if intervals and name in intervals:
            for x,lo,hi in intervals[name]:
                parts.append(f'<line x1="{px(x):.2f}" y1="{py(lo):.2f}" x2="{px(x):.2f}" y2="{py(hi):.2f}" stroke="{color}" stroke-width="1" opacity="0.65"/>')
        if x_intervals and name in x_intervals:
            for y,lo,hi in x_intervals[name]:
                parts.append(f'<line x1="{px(lo):.2f}" y1="{py(y):.2f}" x2="{px(hi):.2f}" y2="{py(y):.2f}" stroke="{color}" stroke-width="1" opacity="0.65"/>')
        parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3"/>')
        for x,y in pts: parts.append(f'<circle cx="{px(x):.2f}" cy="{py(y):.2f}" r="3" fill="{color}"/>')
    for x,label in vertical_markers or []:
        parts += [f'<line x1="{px(x):.2f}" y1="{top}" x2="{px(x):.2f}" y2="{height-bottom}" stroke="#b91c1c" stroke-dasharray="5 4"/>',f'<text x="{px(x)+4:.2f}" y="{top+14}" font-family="sans-serif" font-size="10">{_esc(label)}</text>']
    parts += [f'<text x="{width/2}" y="{height-20}" text-anchor="middle" font-family="sans-serif" font-size="13">{_esc(x_label)}</text>',
              f'<text transform="translate(20 {height/2}) rotate(-90)" text-anchor="middle" font-family="sans-serif" font-size="13">{_esc(y_label)}</text>']
    lx=left
    for name in series:
        color=COLORS.get(name, '#4e806b'); parts += [f'<line x1="{lx}" y1="{height-48}" x2="{lx+22}" y2="{height-48}" stroke="{color}" stroke-width="3"/>', f'<text x="{lx+27}" y="{height-44}" font-family="sans-serif" font-size="11">{_esc(name)}</text>']; lx += 165
    parts.append('</svg>'); path.parent.mkdir(parents=True,exist_ok=True); path.write_text('\n'.join(parts),encoding='utf-8')


def distribution_svg(path: Path, title: str, groups: Dict[str,List[float]], ci: Dict[str,tuple] | None = None) -> None:
    width,height,left,top,bottom=900,520,110,55,70; vals=[v for g in groups.values() for v in g]; lo=min(0,min(vals)); hi=max(vals)
    if ci: vals += [x for pair in ci.values() for x in pair]; lo=min(0,min(vals)); hi=max(vals)
    py=lambda v:top+(hi-v)/(hi-lo or 1)*(height-top-bottom); spacing=(width-left-40)/max(1,len(groups)); parts=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"><rect width="100%" height="100%" fill="white"/><text x="450" y="28" text-anchor="middle" font-family="sans-serif" font-size="18">{_esc(title)}</text>']
    for idx,(name,values) in enumerate(groups.items()):
        x=left+spacing*(idx+.5); color=COLORS.get(name,'#4e806b')
        for j,v in enumerate(values): parts.append(f'<circle cx="{x+((j%7)-3)*3}" cy="{py(v):.2f}" r="3" fill="{color}" opacity=".6"/>')
        if ci and name in ci: parts.append(f'<line x1="{x}" y1="{py(ci[name][0]):.2f}" x2="{x}" y2="{py(ci[name][1]):.2f}" stroke="{color}" stroke-width="5"/>')
        parts.append(f'<text x="{x}" y="{height-35}" text-anchor="middle" font-family="sans-serif" font-size="12">{_esc(name)}</text>')
    parts += [f'<text transform="translate(22 {height/2}) rotate(-90)" text-anchor="middle" font-family="sans-serif" font-size="13">Return / paired difference</text>','</svg>']; path.write_text('\n'.join(parts),encoding='utf-8')


def figures_from_aggregates(figures: Path, aggregates: List[Dict[str, Any]], final_rows: List[Dict[str, Any]], paired: List[Dict[str, Any]], statistical_tests: List[Dict[str,Any]], convergence_checkpoint: int | None) -> Dict[str, str]:
    by_method={m:sorted([(r['checkpoint_episode'],r['mean_return']) for r in aggregates if r['method']==m]) for m in COLORS}
    return_ci={m:sorted([(r['checkpoint_episode'],r['ci95_lower'],r['ci95_upper']) for r in aggregates if r['method']==m]) for m in COLORS}
    markers=[(0,'untrained / random fallback')]+([(convergence_checkpoint,'full convergence gate')] if convergence_checkpoint is not None else [])
    line_svg(figures/'learning_return.svg','Checkpoint C learning curve (hierarchical/bootstrap CI95)','Training episodes','Greedy evaluated mean return',by_method,intervals=return_ci,vertical_markers=markers)
    q=sorted([r for r in aggregates if r['method']=='q_learning'],key=lambda r:r['checkpoint_episode'])
    line_svg(figures/'success_replay.svg','Greedy success and replay validity (CI95)','Training episodes','Rate',{'success':[(r['checkpoint_episode'],r['success_rate']) for r in q],'replay':[(r['checkpoint_episode'],r['replay_validity']) for r in q]},intervals={'success':[(r['checkpoint_episode'],r['success_ci95_lower'],r['success_ci95_upper']) for r in q],'replay':[(r['checkpoint_episode'],r['replay_ci95_lower'],r['replay_ci95_upper']) for r in q]})
    det={m:sorted([(r['checkpoint_episode'],r['mean_detection']) for r in aggregates if r['method']==m]) for m in COLORS}
    det_ci={m:sorted([(r['checkpoint_episode'],r['detection_ci95_lower'],r['detection_ci95_upper']) for r in aggregates if r['method']==m]) for m in COLORS}
    line_svg(figures/'detection_curve.svg','Modeled detection exposure (CI95)','Training episodes','Mean modeled detection count',det,intervals=det_ci)
    final={m:[r for r in final_rows if r['method']==m] for m in {r['method'] for r in final_rows}}
    qvals=[float(r['return']) for r in final_rows if r['method']=='q_learning']; qmean=statistics.mean(qvals); qerr=1.96*statistics.stdev(qvals)/math.sqrt(len(qvals))
    distribution_svg(figures/'seed_stability.svg','Final return dot distribution across training seeds',{'q_learning':qvals},{'q_learning':(qmean-qerr,qmean+qerr)})
    stat={r['comparison']:r for r in statistical_tests}
    distribution_svg(figures/'paired_improvement.svg','Paired improvement distribution with hierarchical CI95',{'vs_bfs':[float(r['ql_minus_bfs']) for r in paired],'vs_dijkstra':[float(r['ql_minus_dijkstra']) for r in paired]},{'vs_bfs':(float(stat['q_learning_minus_bfs']['ci95_lower']),float(stat['q_learning_minus_bfs']['ci95_upper'])),'vs_dijkstra':(float(stat['q_learning_minus_dijkstra']['ci95_lower']),float(stat['q_learning_minus_dijkstra']['ci95_upper']))})
    trade={m:[(statistics.mean(float(r['mean_detection']) for r in group),statistics.mean(float(r['return']) for r in group))] for m,group in final.items()}
    final_cp=max(r['checkpoint_episode'] for r in aggregates); final_aggs={r['method']:r for r in aggregates if r['checkpoint_episode']==final_cp}
    line_svg(figures/'return_detection_tradeoff.svg','Return-detection trade-off (return and detection CI95)','Mean modeled detection count','Expected return',trade,intervals={m:[(trade[m][0][0],final_aggs[m]['ci95_lower'],final_aggs[m]['ci95_upper'])] for m in trade},x_intervals={m:[(trade[m][0][1],final_aggs[m]['detection_ci95_lower'],final_aggs[m]['detection_ci95_upper'])] for m in trade})
    sources={
        'learning_return.svg':'raw/learning_curve_data.csv',
        'success_replay.svg':'raw/learning_curve_data.csv',
        'detection_curve.svg':'raw/learning_curve_data.csv',
        'seed_stability.svg':'raw/final_comparison.csv',
        'return_detection_tradeoff.svg':'raw/final_comparison.csv',
        'paired_improvement.svg':'raw/paired_differences.csv',
    }
    return {p.name:sources[p.name] for p in figures.glob('*.svg')}

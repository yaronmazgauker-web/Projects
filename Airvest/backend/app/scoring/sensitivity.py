import numpy as np
import pandas as pd
from scipy.stats import spearmanr, kendalltau
from app.scoring.config import CATEGORY_WEIGHTS, CATEGORY_METRIC_WEIGHTS, MIN_METRIC_COVERAGE_PCT
from app.scoring.engine import score_all_airports

CATEGORIES = ('overall', *CATEGORY_WEIGHTS)

def normalize_weights(weights):
    total = sum(weights.values())
    return {k: v / total for k, v in weights.items()}

def scores(records, category):
    return {r['airport_code']: d['score'] for r in records
            if (d := (r['scoring']['overall'] if category == 'overall' else r['scoring']['categories'][category]))['status'] == 'scored'}

def ordered(values):
    return sorted(values, key=lambda k: (-values[k], k))

def compare_rankings(base, alt):
    common = sorted(base.keys() & alt.keys())
    a = pd.Series({k: base[k] for k in common}, dtype=float)
    b = pd.Series({k: alt[k] for k in common}, dtype=float)
    change = (a.rank(ascending=False, method='min') - b.rank(ascending=False, method='min')).abs()
    valid = len(common) > 1 and a.nunique() > 1 and b.nunique() > 1
    result = dict(baseline_count=len(base), scenario_count=len(alt), common_count=len(common),
                  added=sorted(alt.keys()-base.keys()), removed=sorted(base.keys()-alt.keys()),
                  spearman=float(spearmanr(a,b).statistic) if valid else None,
                  kendall=float(kendalltau(a,b).statistic) if valid else None,
                  mean_rank_change=float(change.mean()) if common else None,
                  max_rank_change=float(change.max()) if common else None)
    for k in (10,20):
        x,y=set(ordered(base)[:k]),set(ordered(alt)[:k])
        result[f'top_{k}_overlap_pct']=100*len(x&y)/len(x) if x else None
    return result

def verify_baseline(records):
    rebuilt = score_all_airports(records)
    for old,new in zip(records,rebuilt):
        assert old['scoring'] == new['scoring'], old['airport_code']
    return rebuilt

def run_analysis(records, iterations=1000, seed=42, concentration=50):
    if iterations < 1 or concentration <= 0:
        raise ValueError('Invalid simulation settings')
    if len({r['airport_code'] for r in records}) != len(records):
        raise ValueError('Duplicate airport codes')
    baseline = verify_baseline(records)
    base = {c:scores(baseline,c) for c in CATEGORIES}
    scenarios = []
    def run(name, **kwargs):
        alt=score_all_airports(records, **kwargs)
        scenarios.append(dict(name=name, parameters=kwargs, comparisons={c:compare_rankings(base[c],scores(alt,c)) for c in CATEGORIES}))
    for name, values in {'equal':(1/3,1/3,1/3),'terminal_focus':(.7,.15,.15),'airfield_focus':(.2,.6,.2),'air_service_focus':(.2,.2,.6)}.items():
        run(name,category_weights=dict(zip(CATEGORY_WEIGHTS,values)))
    for category, weights in CATEGORY_METRIC_WEIGHTS.items():
        for metric in weights:
            for factor in (.75,1.25,0):
                updated={m:w*(factor if m==metric else 1) for m,w in weights.items() if m!=metric or factor!=0}
                run(f'{category}:{metric}:{factor}',metric_weights={**CATEGORY_METRIC_WEIGHTS,category:normalize_weights(updated)})
    for threshold in (70,80,85,90,100):
        run(f'coverage_{threshold}',min_coverage_pct=threshold)
    rng=np.random.default_rng(seed)
    codes=sorted(r['airport_code'] for r in records)
    ranks=np.full((iterations,len(codes)),np.nan)
    top={c:np.zeros(len(codes),dtype=int) for c in CATEGORIES}
    category_ranks={c:np.full_like(ranks,np.nan) for c in CATEGORIES}
    relative={c:np.full_like(ranks,np.nan) for c in CATEGORIES}
    correlations=[]
    overlaps=[]
    def draw(w):
        return dict(zip(w,rng.dirichlet(np.array(list(w.values()))*concentration).tolist()))
    for i in range(iterations):
        scored=score_all_airports(records,category_weights=draw(CATEGORY_WEIGHTS),metric_weights={c:draw(w) for c,w in CATEGORY_METRIC_WEIGHTS.items()})
        for c in CATEGORIES:
            values=scores(scored,c)
            rr=pd.Series(values,dtype=float).rank(ascending=False,method='min').reindex(codes).to_numpy()
            category_ranks[c][i]=rr
            top[c] += np.isin(codes,ordered(values)[:10])
            if len(values)>1:
                relative[c][i]=(rr-1)/(len(values)-1)
        alt=scores(scored,'overall')
        ranking=pd.Series(alt,dtype=float).rank(ascending=False,method='min')
        ranks[i]=ranking.reindex(codes).to_numpy()
        comp=compare_rankings(base['overall'],alt)
        correlations.append(comp['spearman'])
        overlaps.append(comp['top_10_overlap_pct'])
    airport_results=[]
    for j,code in enumerate(codes):
        valid=ranks[:,j][np.isfinite(ranks[:,j])]
        airport_results.append(dict(airport_code=code,baseline_score=base['overall'].get(code),scored_frequency_pct=100*len(valid)/iterations,top_10_frequency_pct=100*int(top['overall'][j])/iterations,mean_rank=float(valid.mean()) if len(valid) else None,rank_std=float(valid.std()) if len(valid) else None,rank_p05=float(np.quantile(valid,.05)) if len(valid) else None,rank_p95=float(np.quantile(valid,.95)) if len(valid) else None))
    by_category={}
    for c in CATEGORIES:
        by_category[c]={}
        baseline_ranks = pd.Series(base[c], dtype=float).rank(ascending=False, method="min").to_dict()
        for j,code in enumerate(codes):
            valid=category_ranks[c][:,j]
            valid=valid[np.isfinite(valid)]
            rel=relative[c][:,j]
            rel=rel[np.isfinite(rel)]
            by_category[c][code]=dict(
                airport_code=code,
                baseline_score=base[c].get(code),
                baseline_rank=int(baseline_ranks[code]) if code in baseline_ranks else None,
                scored_frequency_pct=100*len(valid)/iterations,
                top_10_frequency_pct=100*int(top[c][j])/iterations,
                mean_rank=float(valid.mean()) if len(valid) else None,
                rank_std=float(valid.std()) if len(valid) else None,
                rank_p05=float(np.quantile(valid,.05)) if len(valid) else None,
                rank_p95=float(np.quantile(valid,.95)) if len(valid) else None,
                relative_rank_std=float(rel.std()) if len(rel)>=2 else None,
                relative_rank_observations=len(rel),
                iterations=iterations,
            )
    return dict(baseline_counts={c:len(v) for c,v in base.items()},scenarios=scenarios,monte_carlo=dict(iterations=iterations,seed=seed,concentration=concentration,mean_spearman=float(np.mean([v for v in correlations if v is not None])) if any(v is not None for v in correlations) else None,mean_top_10_overlap_pct=float(np.mean([v for v in overlaps if v is not None])) if any(v is not None for v in overlaps) else None,airports=airport_results,by_category=by_category))

from math import exp, sqrt, isfinite
from app.scoring.config import CONFIDENCE_WEIGHTS, CONFIDENCE_MODEL_VERSION, CATEGORY_WEIGHTS

CATEGORIES = ('overall', *CATEGORY_WEIGHTS)

def forecast_component(record, category, data):
    if category == 'air_service':
        return None, 'not_applicable'
    metric = ('forecast_passenger_cagr_5y_pct' if category == 'terminal'
              else 'forecast_commercial_operations_cagr_5y_pct')
    if data['metric_contributions'][metric]['effective_weight'] is None:
        return 0., 'forecast_missing'
    v = record.get('forecast_validation', {})
    if category == 'terminal' and v.get('is_validated') is True:
        a, b = v.get('airport_ape_pct'), v.get('peer_group_wape_pct')
        if all(isinstance(x,(int,float)) and isfinite(x) and x>=0 for x in (a,b)):
            return min(80.,100*exp(-(a+b)/40)), 'passenger_validation_one_year'
    return 40., 'forecast_unvalidated'

def calculate_confidence(record, category, stats):
    scoring=record['scoring']
    data=scoring['overall'] if category=='overall' else scoring['categories'][category]
    result=dict(category=category, opportunity_score=data['score'], confidence_score=None,
                confidence_level='not_available', components={}, warnings=[])
    if data['status']!='scored':
        return result
    cats=list(CATEGORY_WEIGHTS) if category=='overall' else [category]
    peer=[]; forecasts=[]; warnings=[]
    for c in cats:
        d=scoring['categories'][c]
        w=CATEGORY_WEIGHTS[c] if category=='overall' else 1.
        metrics=[m for m in d['metric_contributions'].values() if m['effective_weight'] is not None]
        peer.append((w,sum(m['effective_weight']*100*min(1,sqrt(m['peer_count']/30)) for m in metrics)/sum(m['effective_weight'] for m in metrics)))
        f,status=forecast_component(record,c,d)
        if f is not None:
            forecasts.append((w,f)); warnings.append(f'{c}: {status}')
    def avg(items):
        return sum(w*v for w,v in items)/sum(w for w,v in items)
    if stats['baseline_score'] != data['score']:
        raise ValueError('Sensitivity baseline mismatch')
    sigma=stats['relative_rank_std']; frequency=stats['scored_frequency_pct']
    if sigma is None or stats['relative_rank_observations']<2:
        result['warnings']=['Insufficient ranking stability evidence']; return result
    if not (isfinite(sigma) and 0<=sigma<=1 and isfinite(frequency) and 0<=frequency<=100):
        raise ValueError('Invalid sensitivity statistics')
    values=dict(data_coverage=data['coverage_pct'],peer_reliability=avg(peer),
                forecast_reliability=avg(forecasts) if forecasts else None,
                ranking_stability=100*exp(-5*sigma),scoring_stability=frequency)
    total=sum(w for k,w in CONFIDENCE_WEIGHTS.items() if values[k] is not None)
    for k,v in values.items():
        w=CONFIDENCE_WEIGHTS[k]/total if v is not None else 0.
        result['components'][k]=dict(score=v,weight=w,contribution=v*w if v is not None else None)
    score=round(sum(x['contribution'] or 0 for x in result['components'].values()),4)
    if data['coverage_pct']<100: warnings.append('Incomplete metric coverage')
    if frequency<100: warnings.append('Scoring eligibility varies across simulations')
    warnings.append('Heuristic evidence score; not an investment success probability')
    result.update(confidence_score=score,confidence_level='high' if score>=85 else 'moderate' if score>=70 else 'low',warnings=warnings)
    return result

def attach_confidence(records, report):
    by=report['monte_carlo']['by_category']
    codes={r['airport_code'] for r in records}
    if any(set(by[c])!=codes for c in CATEGORIES):
        raise ValueError('Sensitivity airport universe mismatch')
    return [{**r,'confidence':{'model_version':CONFIDENCE_MODEL_VERSION,
        **{c:calculate_confidence(r,c,by[c][r['airport_code']]) for c in CATEGORIES}}} for r in records]

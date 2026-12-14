"""Public, allowlisted visual data derived from executed tools, not model prose."""
import math


def number(v):
    return v if type(v) in (int, float) and math.isfinite(v) else None


def score_row(s):
    return {**{k:s.get(k) for k in ('airport_code','airport_name','confidence_level')}, **{k:number(s.get(k)) for k in ('score','coverage_pct','confidence_score','filtered_rank')}}


def build_artifacts(evidence):
    output = []
    for e in evidence:
        r = e['result']
        if not r.get('ok'): continue
        d = r.get('data', {})
        name = e['name']
        args = e.get('arguments') or {}
        a = dict(tool=name, category=d.get('category') or args.get('category','overall'), context=r.get('context'), limitations=[x for x in d.get('limitations',[]) if isinstance(x,str)])
        if name == 'rank_airports':
            a.update(kind='ranking', rows=[score_row(s) for s in d['results']], matched_count=d['matched_count'])
        elif name == 'compare_airports':
            a.update(kind='comparison', rows=[score_row(p['scores'][d['category']]) for p in d['airports']])
        elif name == 'explain_airport_score':
            s = d['scoring']; c = d['confidence']
            a.update(kind='breakdown', rows=[score_row({**d['summary'], **{k:c.get(k) for k in ('confidence_score','confidence_level')}})], contributions=[dict(label=k,value=number(v.get('contribution'))) for k,v in (s.get('metric_contributions') or s.get('category_contributions') or {}).items()])
        elif name == 'get_airport_confidence':
            c=d['confidence']; a.update(kind='confidence',rows=[score_row(dict(airport_code=d['airport_code'],score=c.get('opportunity_score'),confidence_score=c.get('confidence_score'),confidence_level=c.get('confidence_level')))])
        elif name == 'get_airport_forecast':
            points=[]
            baseline=d.get('baseline') or {}
            points.append(dict(label=f"FY{d['base_year']} ({baseline.get('data_type','FAA baseline')})",value=number(baseline.get('total_enplanements'))))
            for p in sorted(d['projections'].values(),key=lambda p:p['target_year']):
                if p.get('is_forecast'):
                    points.append(dict(label=f"FY{p['target_year']} forecast",value=number(p['total_enplanements']['target_value'])))
            a.update(kind='forecast',airport_code=d['airport_code'],points=points)
        else: continue
        if a not in output: output.append(a)
    return output

"""Expose observed month coverage without changing analytics or scores."""
TOOLS = {'get_airport_traffic','get_airport_growth','analyze_congestion','analyze_connectivity','analyze_demand'}

def describe(period, quality):
    if not isinstance(period, dict) or not isinstance(quality, dict):
        return {'status':'unknown'}
    try:
        def index(s):
            y,m = map(int,s.split('-'))
            if not 1 <= m <= 12: raise ValueError('month')
            return y*12+m-1
        start,end = index(period['start']),index(period['end'])
        if not 0 <= end-start < 60: raise ValueError('period')
        expected = [f'{i//12:04d}-{i%12+1:02d}' for i in range(start,end+1)]
        missing = quality['missing_months']
        if not isinstance(missing,list) or not set(missing)<=set(expected): raise ValueError('missing')
        available = [m for m in expected if m not in missing]
        if quality['available_months'] != len(available) or quality['expected_months'] != len(expected): raise ValueError('counts')
        return dict(status='unavailable' if not available else 'partial' if missing else 'complete', requested_period=period, available_months=available, missing_months=sorted(set(missing)), coverage_pct=round(100*len(available)/len(expected),2))
    except (KeyError,TypeError,ValueError,AttributeError):
        return {'status':'unknown','requested_period':period}

def coverage(name, result):
    if name not in TOOLS or not result.get('ok'): return None
    data = result.get('data',{})
    q = data.get('data_quality',{})
    def group(p,q):
        out={'observed_records':describe(p,q)}
        for key in ('passenger_coverage','arriving_passenger_coverage','operations_coverage','outbound_coverage'):
            if key in q: out[key]=describe(p,q[key])
        return out
    if name=='get_airport_growth':
        return dict(airport_code=data.get('airport_code'), current=group(data.get('current_period'),q.get('current',{})), previous=group(data.get('previous_period'),q.get('previous',{})), passenger_comparable=q.get('comparable'), metric_comparability=q.get('metric_comparability'))
    out=dict(airport_code=data.get('airport_code'), periods=group(data.get('period'),q))
    if name=='analyze_demand': out['growth_comparable']=q.get('growth_comparable')
    return out

def raw_notices(evidence):
    """Deterministic disclosure, not a semantic validator of prose."""
    lines=[]
    for e in evidence:
        c=coverage(e['name'],e['result'])
        if not c: continue
        for label in ('periods','current','previous'):
            for metric,p in c.get(label,{}).items():
                if p['status'] in ('partial','unavailable','unknown'):
                    period=p.get('requested_period',{}) or {}
                    line=f"{c['airport_code']} — {e['name']} / {label} / {metric}: {period.get('start','?')} to {period.get('end','?')}; {p['status']}"
                    if 'available_months' in p:
                        line+=f" ({p['coverage_pct']}%); missing: {', '.join(p['missing_months'])}."
                    if line not in lines: lines.append(line)
        if c.get('passenger_comparable') is False or c.get('growth_comparable') is False:
            line=f"{c['airport_code']} — {e['name']}: passenger growth comparison unavailable or not comparable."
            if line not in lines: lines.append(line)
    return lines


def notices(evidence):
    """Group identical coverage conditions, retaining distinct metric scopes."""
    groups = {}
    comparisons = []
    for e in evidence:
        c = coverage(e['name'], e['result'])
        if not c: continue
        for label in ('periods', 'current', 'previous'):
            for metric, p in c.get(label, {}).items():
                if p['status'] == 'complete': continue
                period = p.get('requested_period') or {}
                key = (c['airport_code'], period.get('start','?'), period.get('end','?'), p['status'], p.get('coverage_pct'), tuple(p.get('missing_months', [])))
                groups.setdefault(key, set()).add(metric.replace('_coverage','').replace('_',' '))
        if c.get('passenger_comparable') is False or c.get('growth_comparable') is False:
            line = f"{c['airport_code']}: passenger growth comparison unavailable or not comparable."
            if line not in comparisons: comparisons.append(line)
    lines = []
    for (code,start,end,status,pct,missing), metrics in groups.items():
        line = f"{code}: {start} to {end} — {status} data coverage"
        if pct is not None: line += f" ({pct:g}%)"
        if missing: line += f"; missing months: {', '.join(missing)}"
        line += f". Affected coverage: {', '.join(sorted(metrics))}."
        lines.append(line)
    return lines + comparisons

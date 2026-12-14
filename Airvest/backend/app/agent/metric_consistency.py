"""Conservative rendering for explicit-code, calendar-year traffic questions.
No claim of general natural-language verification.
"""
import re
from math import isfinite
from app.agent.coverage_guard import describe

PATTERN = re.compile(r'\s*(?:how many passengers departed from (?P<code>[A-Z0-9]{3}) in (?P<year>20\d{2})|what was the seat load factor at (?P<seat_code>[A-Z0-9]{3}) in (?P<seat_year>20\d{2}))\s*[?.]?\s*', re.I)

def render(question, evidence):
    match = PATTERN.fullmatch(question)
    if not match:
        return None
    seat = match['seat_code'] is not None
    code = (match['seat_code'] or match['code']).upper()
    year = match['seat_year'] or match['year']
    start, end = year+'-01', year+'-12'
    for e in reversed(evidence):
        if e['name'] != 'get_airport_traffic' or not e['result'].get('ok'):
            continue
        d = e['result'].get('data', {})
        p = d.get('period', {})
        if d.get('airport_code') != code or (p.get('start'), p.get('end')) != (start,end):
            continue
        q = d.get('data_quality', {})
        c = describe(p,q.get('passenger_coverage', {}))
        if c['status'] == 'unknown':
            continue
        if seat:
            outbound = describe(p,q.get('outbound_coverage', {}))
            if outbound['status'] == 'unknown' or outbound['available_months'] != c['available_months']:
                continue
        metric = 'seat load factor' if seat else 'departing passengers'
        value = d.get('seats' if seat else 'passengers', {}).get('seat_load_factor_pct' if seat else 'enplanements')
        if c['status'] == 'unavailable' or value is None:
            return f'{code}: {metric} is unavailable for {start} to {end}. Missing data is not zero. Source: BTS T-100 Segment.'
        if type(value) not in (int,float) or not isfinite(value) or value < 0 or (seat and value > 100) or (not seat and int(value)!=value):
            return f'{code}: the returned {metric} failed numeric validation; no reliable value can be reported.'
        months = c['available_months']
        period = f'{start} to {end}' if c['status']=='complete' else ', '.join(months)
        formatted = f'{value:g}%' if seat else f'{int(value):,}'
        answer = f'{code}: {formatted} {metric} for observed months {period}. '
        if c['status']=='partial':
            answer += f'Partial coverage ({c["coverage_pct"]:g}%); full-year {metric} is unavailable. '
        return answer + 'Source: BTS T-100 Segment. Monthly coverage indicates observed records, not verified reporting completeness.'
    return None

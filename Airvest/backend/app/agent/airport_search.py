"""Deterministic search over the pinned airport snapshot."""
import re
import unicodedata
from app.data.providers.state_codes import STATE_CODES

_STATES = {k.casefold(): v for k, v in STATE_CODES.items()}
_STATES.update({v.casefold(): v for v in STATE_CODES.values()})
_STATES.update({'district of columbia': 'DC', 'dc': 'DC'})


def normalize_state(value):
    if value is None:
        return None
    code = _STATES.get(' '.join(value.casefold().split()))
    if code is None:
        raise ValueError(f'Unknown US state: {value}')
    return code


def normalize_text(value):
    value = unicodedata.normalize('NFKD', str(value or '').casefold())
    return ' '.join(re.findall(r'[^\W_]+', ''.join(c for c in value if not unicodedata.combining(c))))


def normalize_query(value):
    q = normalize_text(value)
    return re.sub(r'\bairports?\b', '', q).strip() if q else q


def search(rows, query='', state=None, region_states=None, limit=10):
    state = normalize_state(state)
    q = normalize_text(query)
    nq = ' '.join(normalize_query(query).split())
    matches = []
    for p in rows:
        if state and p.get('state_code') != state:
            continue
        if region_states is not None and p.get('state_code') not in region_states:
            continue
        code, name, city, st = (normalize_text(p.get(k)) for k in ('airport_code','airport_name','city','state_code'))
        if q and q == code: priority, kind = 0, 'exact_code'
        elif q and q == name: priority, kind = 1, 'exact_name'
        elif q and q == city: priority, kind = 2, 'exact_city'
        elif nq and nq in (city, normalize_query(name)): priority, kind = 3, 'normalized_exact'
        elif nq and any(nq in v for v in (code,name,city,st)): priority, kind = 4, 'partial'
        elif not q: priority, kind = 5, 'browse'
        else: continue
        matches.append((priority, {k:p.get(k) for k in ('airport_code','airport_name','city','state_code','hub_type')} | {'match_type':kind}))
    matches.sort(key=lambda x:(x[0], x[1]['airport_code']))
    # A unique exact code is an identifier, not a substring search.
    if matches and matches[0][0] == 0:
        matches = [m for m in matches if m[0] == 0]
    count = len(matches)
    return dict(matched_count=count, results=[m[1] for m in matches[:limit]], normalized_query=nq, state=state, truncated=count>limit, ambiguous=count>1)

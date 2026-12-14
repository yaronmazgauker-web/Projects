"""Conservative geographic grounding; no model calls."""
import re
from app.agent.airport_search import normalize_state
from app.data.providers.state_codes import STATE_CODES
from app.scoring.regions import US_REGIONS, REGION_ALIASES


def geography(text):
    states = set()
    # Longest names first, so West Virginia does not imply Virginia.
    names = dict(STATE_CODES, **{'District of Columbia': 'DC'})
    remaining = text
    for name in sorted(names, key=len, reverse=True):
        pattern = r'\b' + re.escape(name) + r'\b'
        if re.search(pattern, remaining, re.I):
            states.add(names[name])
            remaining = re.sub(pattern, ' ', remaining, flags=re.I)
    for code in set(names.values()):
        if re.search(r'\b' + code + r'\b', remaining):
            states.add(code)
    regions = set()
    aliases = {**{r:r for r in US_REGIONS}, **REGION_ALIASES}
    for name in sorted(aliases, key=len, reverse=True):
        pattern = r'\b' + r'[\s_-]+'.join(map(re.escape,name.split('_'))) + r'\b'
        # Generic compass words need a geographic qualifier.
        if name in ('west','south'):
            pattern += r'(?=\s+(?:region|US|United States|states)\b|\s*[.!?]*$)'
        if re.search(pattern, remaining, re.I):
            regions.add(aliases[name])
            remaining = re.sub(pattern,' ',remaining,flags=re.I)
    return states, regions


def guard_arguments(name, args, question, history=None):
    if name not in ('search_airports','rank_airports'):
        return args.copy()
    out = args.copy()
    states, regions = geography(question)
    # Inherit only on recognizable follow-ups, from user turns, not assistant guesses.
    if not states and not regions and re.search(r'^(?:\s*(?:and\b|what about\b|how about\b|compare it\b|same\b|now\b|there\b))',question,re.I):
        for item in reversed(history or []):
            if item.get('role') == 'user':
                states, regions = geography(item.get('content',''))
                break
    out.pop('region',None)
    if len(regions)==1:
        out['region'] = next(iter(regions))
    if name == 'search_airports':
        out.pop('state',None)
        if len(states)==1:
            out['state'] = next(iter(states))
    else:
        out.pop('states',None)
        if states:
            out['states'] = sorted(states)
    return out

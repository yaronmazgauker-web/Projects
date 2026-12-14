"""Static capability catalog; not a guarantee of airport-specific data."""
import re

CATALOG = {
    'passenger_volume': ('available', r'\b(?:passenger volume|enplanements|passenger counts?)\b', 'Observed T-100 passenger counts; subject to period coverage.'),
    'seat_load_factor': ('available', r'\b(?:seat )?load factor\b', 'Observed passengers divided by available seats, when defined.'),
    'taxi_out': ('available', r'\btaxi[- ]out\b', 'BTS On-Time reporting-carrier domestic flights only.'),
    'runway_utilization': ('unavailable', r'\brunway utili[sz]ation\b', 'Runway capacity and comparable runway movements are required; T-100 operations are not runway utilization.'),
    'project_roi': ('unavailable', r'\b(?:roi|return on investment|npv|net present value|irr|internal rate of return|project profitability)\b', 'Project-specific costs, cash flows and timing are required; opportunity scores are not financial returns.'),
    'capacity': ('unavailable', r'\b(?:runway|terminal) capacity\b', 'Direct physical capacity measurements are not provided.'),
    'construction_cost': ('unavailable', r'\b(?:construction costs?|costs? (?:to|of) (?:build(?:ing)?|construct(?:ing)?|expand(?:ing)?|expansion)|capital expenditures?|capex)\b', 'Project-specific construction budgets and scope are required.'),
    'unmet_demand': ('proxy_only', r'\b(?:unmet demand|unserved (?:passengers|flights)|latent demand)\b', 'Observed load factors and route pressure are proxies; unserved passengers and flights cannot be quantified directly.'),
    'forecast': ('forecast', r'\b(?:forecast\w*|future passenger growth|projected passenger growth)\b', 'FAA TAF fiscal-year projections, not observations or guaranteed outcomes; operations forecasts are not validated.'),
}

def capabilities(question):
    return [dict(metric=k,status=s,limitation=note) for k,(s,pattern,note) in CATALOG.items() if re.search(pattern,question,re.I)]

def catalog_prompt():
    return '\n'.join(f'{k}: {s}. {note}' for k,(s,_,note) in CATALOG.items())

def notices(question):
    return [x['limitation'] for x in capabilities(question) if x['status'] in ('unavailable','proxy_only')]

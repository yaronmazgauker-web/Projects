from app.agent.airport_search import search, normalize_state
from app.agent.airport_resolution import clarification


def main():
    rows = [dict(airport_code='PDX', airport_name='Portland International Airport', city='Portland', state_code='OR'), dict(airport_code='PWM', airport_name='Portland International Jetport', city='Portland', state_code='ME'), dict(airport_code='SFO', airport_name='San Francisco International Airport', city='San Francisco', state_code='CA')]
    def codes(**kw): return [r['airport_code'] for r in search(rows, **kw)['results']]
    assert codes(query='sfo') == ['SFO']
    assert codes(query='Portland airport') == ['PDX','PWM']
    assert codes(query='Portland', state=' oregon ') == ['PDX']
    assert codes(query='Portland', state='ME') == ['PWM']
    assert codes(query='Portland', region_states={'ME'}) == ['PWM']
    assert codes(query='Portland', state='OR', region_states={'ME'}) == []
    assert codes(query='Portland International Jetport') == ['PWM']
    assert codes(query='Portland', state='CA') == []
    assert normalize_state('DC') == 'DC'
    try: normalize_state('invalid')
    except ValueError: pass
    else: raise AssertionError('Invalid state accepted')
    data = search(rows, query='Portland airport', limit=1)
    assert data['matched_count']==2 and data['truncated'] and data['ambiguous']
    assert clarification('Analyze Portland airport.', {'query':'Portland airport'}, {'ok':True,'data':data})
    assert not clarification('Compare Portland airports', {'query':'Portland airport'}, {'ok':True,'data':data})
    print('AIRPORT SEARCH TESTS PASSED')

if __name__=='__main__': main()

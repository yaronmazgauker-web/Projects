from app.agent.metric_consistency import render
from app.agent.availability import capabilities

def main():
    q='How many passengers departed from SFO in 2026?'
    missing=['2026-10','2026-11','2026-12']
    quality=dict(expected_months=12,available_months=9,missing_months=missing)
    d=dict(airport_code='SFO',period=dict(start='2026-01',end='2026-12'),passengers=dict(enplanements=19842186),data_quality=dict(passenger_coverage=quality))
    e=[dict(name='get_airport_traffic',result=dict(ok=True,data=d))]
    a=render(q,e)
    assert '19,842,186' in a and '75%' in a and 'full-year' in a and '2026-12' not in a
    assert render(q.replace('2026','2025'),e) is None
    assert render(q.replace('SFO','LAX'),e) is None
    assert render('Compare SFO and LAX',e) is None
    d['passengers']['enplanements']=None
    assert 'unavailable' in render(q,e)
    d['passengers']['enplanements']=-1
    assert 'failed numeric validation' in render(q,e)
    for text in ['How much would it cost to build a new terminal at SFO?', 'cost of building a terminal','CAPEX','construction costs']:
        assert any(x['metric']=='construction_cost' for x in capabilities(text))
    print('Metric consistency tests passed')
if __name__=='__main__': main()

from app.agent.coverage_guard import describe, coverage, notices
p=dict(start='2026-01',end='2026-12',month_count=12)
def q(missing): return dict(expected_months=12,available_months=12-len(missing),missing_months=missing)
assert describe(p,q([]))['status']=='complete'
assert describe(p,q(['2026-02']))['available_months'][1]=='2026-03'
assert describe(p,q(['2026-10','2026-11','2026-12']))['coverage_pct']==75
assert describe(p,q([f'2026-{i:02}' for i in range(1,13)]))['status']=='unavailable'
assert describe(p,{})['status']=='unknown'
r=dict(ok=True,data=dict(airport_code='SFO',period=p,data_quality={**q([]),'passenger_coverage':q(['2026-02'])}))
c=coverage('get_airport_traffic',r)
assert c['periods']['observed_records']['status']=='complete'
assert c['periods']['passenger_coverage']['status']=='partial'
assert len(notices([dict(name='get_airport_traffic',result=r)]))==1
assert coverage('rank_airports',r) is None
assert coverage('get_airport_traffic',{'ok':False}) is None
print('Coverage guard tests passed')

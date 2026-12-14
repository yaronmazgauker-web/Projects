from app.agent.availability import capabilities, notices
from app.agent.coverage_guard import notices as coverage_notices, raw_notices

def main():
    assert capabilities('What was runway utilization at LAX?')[0]['status']=='unavailable'
    assert capabilities('ROI of terminal expansion')[0]['metric']=='project_roi'
    assert capabilities('How much unmet demand?')[0]['status']=='proxy_only'
    assert capabilities('future passenger growth')[0]['status']=='forecast'
    assert not notices('seat load factor')
    assert not capabilities('Which airports are best?')
    q=dict(expected_months=2,available_months=1,missing_months=['2026-02'])
    e=[dict(name='get_airport_traffic',result=dict(ok=True,data=dict(airport_code='SFO',period=dict(start='2026-01',end='2026-02'),data_quality=dict(q,passenger_coverage=q,operations_coverage=q))))]
    assert len(raw_notices(e))==3
    assert len(coverage_notices(e))==1
    assert '2026-02' in coverage_notices(e)[0]
    print('Availability and coverage grouping tests passed')
if __name__=='__main__': main()

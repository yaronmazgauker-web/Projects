from app.agent.service import AgentService
from tests.test_agent_service import Fake, response

class Registry:
    def definitions(self): return []
    def execute(self,name,args):
        assert name == 'get_airport_traffic'
        q = dict(expected_months=12,available_months=9,missing_months=['2026-10','2026-11','2026-12'])
        return dict(ok=True,data=dict(airport_code=args['airport_code'],period=dict(start=args['start'],end=args['end']),passengers=dict(enplanements=123),seats=dict(seat_load_factor_pct=81.24),data_quality=dict(q,passenger_coverage=q,outbound_coverage=q)))

def main():
    for question,value in [('How many passengers departed from SFO in 2026?','123'),('What was the seat load factor at SFO in 2026?','81.24%')]:
        r=AgentService(Registry(),Fake([])).answer(question,debug=True)
        assert r['llm_calls']==0 and r['usage']['total_tokens']==0
        assert r['execution_path']=='deterministic_fast_path' and value in r['answer']
        assert r['draft_answer'] is None and len(r['tool_calls'])==1
    r=AgentService(Registry(),Fake([response(content='fallback')])).answer('Compare SFO and BOS')
    assert r['llm_calls']==1 and r['answer']=='fallback'
    print('FAST PATH TESTS PASSED')
if __name__=='__main__': main()

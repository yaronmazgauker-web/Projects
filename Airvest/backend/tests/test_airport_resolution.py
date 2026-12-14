from app.agent.airport_resolution import clarification
from app.agent.service import AgentService
from tests.test_agent_service import Fake, response, call, Registry
from types import SimpleNamespace as N
import json

rows = [dict(airport_code='PDX',airport_name='Portland International',city='Portland',state_code='OR'),dict(airport_code='PWM',airport_name='Portland International Jetport',city='Portland',state_code='ME')]
result = dict(ok=True,data=dict(matched_count=2,results=rows))
args = dict(query='Portland')
q = 'Analyze terminal expansion opportunities at Portland airport.'
assert clarification(q,args,result)
for text in ['Compare Portland airports','Rank airports in Portland','Analyze Portland airport in Oregon','Analyze PDX at Portland airport','Analyze Portland International Jetport']:
    assert clarification(text,args,result) is None, text
assert clarification(q,args,dict(ok=True,data=dict(matched_count=1,results=rows[:1]))) is None
class SearchRegistry(Registry):
    def execute(self,name,args):
        self.count += 1
        assert name == 'search_airports'
        return result
class NeverVerify:
    def verify(self,*args): raise AssertionError('Verifier should not run')
def main():
    registry=SearchRegistry()
    search=N(id='search',function=N(name='search_airports',arguments=json.dumps(args)))
    out=AgentService(registry,Fake([response([search,call('next')])]),verifier=NeverVerify()).answer(q,debug=True)
    assert registry.count==1
    assert out['resolution']['status']=='clarification_required'
    assert 'PDX' in out['answer'] and 'PWM' in out['answer']
    assert out['verification']['status']=='not_required'
    print('AIRPORT RESOLUTION TESTS PASSED')
if __name__=='__main__': main()

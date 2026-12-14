import json
from types import SimpleNamespace as N
from app.agent.argument_guard import guard_arguments as guard
from app.agent.service import AgentService
from tests.test_agent_service import Fake, response, Registry
from tests.test_airport_resolution import result, q


def main():
    assert guard('search_airports',{'query':'Portland','state':'OR'},q)=={'query':'Portland'}
    assert guard('search_airports',{'query':'Portland'},q[:-1]+' in Maine.')['state']=='ME'
    assert guard('rank_airports',{'region':'Northeast'},'Rank airports in New England')['region']=='new_england'
    assert guard('rank_airports',{'states':['OR']},'Rank airports in Maine')['states']==['ME']
    assert guard('search_airports',{},'What about terminal expansion?', [{'role':'user','content':'Portland in Oregon'}])['state']=='OR'
    assert 'state' not in guard('search_airports',{},q,[{'role':'assistant','content':'Oregon'}])
    class R(Registry):
        def execute(self,name,args):
            self.count+=1
            assert 'state' not in args
            return result
    c=N(id='a',function=N(name='search_airports',arguments=json.dumps({'query':'Portland','state':'OR'})))
    r=R(); out=AgentService(r,Fake([response([c])])).answer(q,debug=True)
    assert out['resolution']['status']=='clarification_required'
    assert out['tool_results'][0]['original_arguments']['state']=='OR'
    assert r.count==1
    print('ARGUMENT GUARD TESTS PASSED')
if __name__=='__main__': main()

from types import SimpleNamespace as N
from app.agent.service import AgentService

class Registry:
    def __init__(self): self.count=0
    def definitions(self): return []
    def execute(self,name,args):
        self.count+=1
        return {'ok':True,'data':{'score':73.9758}}

def response(calls=None,content=None):
    return N(usage=None,choices=[N(finish_reason='tool_calls' if calls else 'stop',message=N(tool_calls=calls,content=content))])

def call(id,args='{"airport_code":"SFO"}'):
    return N(id=id,function=N(name='get_airport_profile',arguments=args))

class Fake:
    def __init__(self, responses): self.responses=iter(responses)
    def complete(self,messages,definitions): return next(self.responses)

def main():
    registry=Registry()
    result=AgentService(registry,Fake([response([call('1'),call('2'),call('3','bad')]),response(content='SFO: 73.9758')])).answer('SFO?')
    assert registry.count==1 and len(result['tool_calls'])==3
    assert result['tool_calls'][2]['ok'] is False
    assert result['answer']=='SFO: 73.9758'
    try: AgentService(registry,Fake([response([call('1')])]),max_calls=0).answer('test')
    except RuntimeError: pass
    else: raise AssertionError('Budget not enforced')
    try: AgentService(registry,Fake([response([call('1')])]),max_rounds=1).answer('test')
    except RuntimeError: pass
    else: raise AssertionError('Round limit not enforced')
    print('ALL AGENT SERVICE TESTS PASSED')

if __name__=='__main__': main()

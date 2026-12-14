from app.agent.service import AgentService
from app.agent.verifier import Verdict
from tests.test_agent_service import Registry, Fake, response, call

class Verifier:
    def __init__(self, verdicts): self.verdicts = iter(verdicts)
    def verify(self, question, history, answer, evidence, usage):
        assert evidence[0]['result']['data']['score'] == 73.9758
        usage['prompt_tokens'] += 10
        usage['completion_tokens'] += 5
        usage['total_tokens'] += 15
        verdict = next(self.verdicts)
        if isinstance(verdict, Exception): raise verdict
        return Verdict.model_validate(verdict)

def run(verdicts, debug=True):
    registry = Registry()
    service = AgentService(registry, Fake([response([call('1')]), response(content='draft')]), verifier=Verifier(verdicts))
    result = service.answer('SFO?', debug=debug)
    assert registry.count == 1
    return result

def main():
    approve = dict(status='approved', issues=[], corrected_answer=None)
    revise = dict(status='revise', issues=['wrong value'], corrected_answer='corrected')
    insufficient = dict(status='insufficient', issues=['missing evidence'], corrected_answer=None)
    r = run([approve]); assert r['answer']=='draft' and r['usage']['total_tokens']==15
    r = run([revise, approve]); assert r['answer']=='corrected' and r['verification']['correction_applied'] and r['usage']['total_tokens']==30
    r = run([revise, revise]); assert r['answer'] not in ('draft','corrected') and not r['verification']['valid']
    r = run([insufficient]); assert r['verification']['status']=='insufficient'
    r = run([RuntimeError('mock failure')]); assert r['verification']['status']=='error' and r['answer']!='draft'
    r = run([approve], False); assert 'tool_results' not in r and 'draft_answer' not in r and 'attempts' not in r['verification']
    print('ALL VERIFIER TESTS PASSED')

if __name__=='__main__': main()

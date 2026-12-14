import os
import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone
from statistics import mean

API_URL = os.getenv('AIRVEST_EVAL_URL','http://127.0.0.1:8080/api/chat')
SCENARIOS = [
('ranking_references', ['Which airports in New England are the best candidates for terminal expansion?', 'Why is the first one ranked so high?', 'Compare it to Boston.', 'What about airfield opportunities?']),
('geographic_context', ['Rank the top 5 airports in Florida by overall opportunity score.', 'What about terminal expansion?', 'Only show small-hub airports.', 'Now do the same for California.']),
('temporal_context', ['How many passengers departed from SFO in 2025?', 'What about 2024?', 'And in 2026?', 'Compare January through September of 2026 with the same months in 2025.']),
('clarification', ['Analyze terminal expansion opportunities at Portland airport.', 'I mean the one in Maine.', 'How reliable is its score?', 'Compare it with Portland, Oregon.']),
('airport_comparison', ['Compare congestion at LAX and SNA in 2025.', 'Which one has a longer average taxi-out time?', 'What about arrival delays?', 'Repeat the congestion comparison for 2024.']),
('forecasting_context', ['What is the forecast passenger growth at SFO over the next five years?', 'What about ten years?', 'How reliable is that forecast?', 'Compare the five-year forecast with LAX.']),
('missing_data', ['How much unmet demand exists at SFO in 2025?', 'Can you give me the exact number of unserved passengers?', 'What indicators can we use instead?', 'Compare those indicators with LAX in the same year.']),
('explainability', ["What is SFO's overall investment opportunity score?", 'Which category contributes the most to that score?', 'How sensitive is its overall ranking to changes in weights?', 'Does that mean the investment is guaranteed to succeed?']),
('topic_switching', ['What was the seat load factor at BOS in 2025?', 'And in 2024?', 'Now rank the top 5 medium-hub airports for airfield investment nationally.', 'What percentage of passenger departures from ANC exceeded 3000 miles in 2025?']),
('correction_recovery', ['Compare terminal expansion opportunities at JFK and EWR.', 'Actually, replace EWR with LGA.', 'Compare their airfield scores instead.', "Now explain only JFK's airfield score."])]

def main():
    started = datetime.now(timezone.utc)
    folder = Path('tests/conversation_evaluation') / started.strftime('%Y%m%d_%H%M%S')
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'results.json'
    conversations = []
    def save():
        turns = [t for c in conversations for t in c['turns']]
        ok = [t for t in turns if t['success']]
        inp = sum(t['response'].get('usage', {}).get('prompt_tokens', 0) for t in ok)
        out = sum(t['response'].get('usage', {}).get('completion_tokens', 0) for t in ok)
        summary = dict(planned_requests=40, attempted_requests=len(turns), successful_requests=len(ok), failed_requests=len(turns)-len(ok), unattempted_requests=40-len(turns), completed_conversations=sum(len(c['turns'])==4 and all(t['success'] for t in c['turns']) for c in conversations), average_latency_seconds=mean(t['elapsed_seconds'] for t in ok) if ok else None, total_elapsed_seconds=sum(t['elapsed_seconds'] for t in turns), prompt_tokens=inp, completion_tokens=out, total_tokens=inp+out, estimated_cost_usd=(inp*.75+out*4.5)/1e6, tool_calls=sum(len(t['response'].get('tool_calls', [])) for t in ok), llm_calls=sum(t['response']['llm_calls'] for t in ok) if all(isinstance(t['response'].get('llm_calls'),int) for t in ok) else None)
        report = dict(label='airvest-conversation-v6', started_at_utc=started.isoformat(), api_url=API_URL, pricing_assumptions=dict(input_usd_per_million=.75,output_usd_per_million=4.5), summary=summary, conversations=conversations)
        tmp = path.with_suffix('.tmp'); tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8'); tmp.replace(path)
        return summary
    for i,(name,questions) in enumerate(SCENARIOS,1):
        history=[]
        c=dict(id=i,name=name,planned_questions=questions,turns=[]); conversations.append(c)
        for j,q in enumerate(questions,1):
            payload=dict(question=q,history=list(history),debug=True)
            t=dict(turn=j,request=payload,success=False,response=None,error=None,evaluation=dict(context_retention=None,argument_accuracy=None,answer_accuracy=None,limitations=None,notes=None))
            print(f'[{i}/10, turn {j}/4] {q}',flush=True)
            start=time.perf_counter()
            try:
                req=urllib.request.Request(API_URL,data=json.dumps(payload).encode('utf-8'),headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['AIRVEST_EVAL_TOKEN']},method='POST')
                with urllib.request.urlopen(req,timeout=300) as r:
                    t['http_status']=r.status; t['response']=json.loads(r.read().decode('utf-8'))
                answer=t['response'].get('answer')
                if not isinstance(answer,str) or not answer.strip(): raise ValueError('Missing answer')
                t['success']=True
                history.extend([dict(role='user',content=q),dict(role='assistant',content=answer)])
            except urllib.error.HTTPError as e:
                t.update(http_status=e.code,error=str(e),error_body=e.read().decode('utf-8',errors='replace'))
            except Exception as e:
                t['error']=str(e)
            t['elapsed_seconds']=time.perf_counter()-start
            c['turns'].append(t); save()
            print(f"{'OK' if t['success'] else 'FAILED'} | {t['elapsed_seconds']:.2f}s | {t['error'] or ''}",flush=True)
            if not t['success']:
                print('Stopping this conversation; continuing with a fresh scenario.',flush=True); break
    print(json.dumps(save(),indent=2)); print(f'Results saved to {path}')

if __name__=='__main__':
    main()

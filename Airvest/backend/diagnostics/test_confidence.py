import json
from pathlib import Path
from app.scoring.confidence import attach_confidence, CATEGORIES

def main():
    records=json.loads(Path('scoring_all.json').read_text(encoding='utf-8-sig'))
    report=json.loads(Path('sensitivity_report.json').read_text(encoding='utf-8-sig'))
    out=attach_confidence(records,report)
    assert out==attach_confidence(records,report)
    for old,new in zip(records,out):
        assert old['scoring']==new['scoring']
        for c in CATEGORIES:
            d=new['confidence'][c]; score=d['confidence_score']
            if d['opportunity_score'] is None: assert score is None
            if score is not None:
                assert 0<=score<=100
                assert abs(sum(x['weight'] for x in d['components'].values())-1)<1e-8
                assert abs(sum(x['contribution'] or 0 for x in d['components'].values())-score)<.000051
                if c=='air_service': assert d['components']['forecast_reliability']['weight']==0
    for c in CATEGORIES:
        print(c, sum(r['confidence'][c]['confidence_score'] is not None for r in out))
    Path('confidence_all.json').write_text(json.dumps(out,indent=2,allow_nan=False),encoding='utf-8')
    print('ALL CONFIDENCE TESTS PASSED')
if __name__=='__main__': main()

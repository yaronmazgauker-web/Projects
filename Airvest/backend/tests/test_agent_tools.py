import os
os.environ.setdefault('DATABASE_URL','sqlite://')
import json
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Airport
from app.pipelines.scoring_pipeline import persist_snapshot
from app.agent.tools import AgentTools
from app.agent.registry import ToolRegistry
from app.scoring.ranking import AirportRankingEngine

def main():
    root=Path(__file__).resolve().parents[1]/"data"/"snapshots"
    records=json.loads((root/'confidence_all.json').read_text(encoding='utf-8-sig'))
    report=json.loads((root/'sensitivity_report.json').read_text(encoding='utf-8-sig'))
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine,tables=[t for t in Base.metadata.sorted_tables if t.name in {'airports','analysis_runs','airport_features','airport_normalized_metrics','airport_scores','airport_sensitivity','airport_forecast_validation'}])
    with Session(engine) as db, db.begin():
        db.add_all([Airport(airport_code=r['airport_code'],name=r['airport_name'],city=r['city'],state_name=r['state_code'],state_code=r['state_code']) for r in records]); db.flush()
        run=persist_snapshot(db,records,report,'test')
    with Session(engine) as db:
        reg=ToolRegistry(AgentTools(db,run)); ranking=AirportRankingEngine(records)
        def call(name,**kw):
            result=reg.execute(name,kw); assert result['ok'],result
            json.dumps(result,allow_nan=False); return result['data']
        assert len(reg.definitions())==13
        for category in ('overall','terminal','airfield','air_service'):
            for filters in ({},{'region':'new_england'},{'min_coverage_pct':85,'min_enplanements':1000000}):
                a=call('rank_airports',category=category,**filters)['results']; b=ranking.rank_airports(category=category,**filters)['results']
                assert [(r['airport_code'],r['score']) for r in a]==[(r['airport_code'],r['score']) for r in b]
        assert call('search_airports',query='sfo')['results'][0]['airport_code']=='SFO'
        assert call('get_airport_profile',airport_code='sfo')['scores']['overall']['national_rank']==10
        assert call('get_airport_confidence',airport_code='SFO')['confidence']['confidence_score']==91.8699
        call('explain_airport_score',airport_code='SFO'); call('compare_airports',airport_codes=['LAX','SNA']); call('get_model_methodology')
        assert not reg.execute('rank_airports',{'limit':1000})['ok']
        assert not reg.execute('get_airport_profile',{'airport_code':'ZZZ'})['ok']
        assert not reg.execute('get_airport_traffic',{'airport_code':'SFO','start':'2025-01'})['ok']
        assert not reg.execute('unknown',{})['ok']
    print('ALL AGENT TOOLS SNAPSHOT TESTS PASSED')
if __name__=='__main__': main()

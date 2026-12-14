"""Isolated persistence test: no writes to the configured production database."""
import os
os.environ.setdefault('DATABASE_URL','sqlite://')
import json
from pathlib import Path
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session
from app.database import Base
from app.models import Airport, AirportScore, AnalysisRun
from app.pipelines.scoring_pipeline import persist_snapshot
from app.repositories.analytics_repository import AnalyticsRepository
from app.scoring.ranking import AirportRankingEngine

def main():
    root=Path(__file__).resolve().parents[1]/"data"/"snapshots"
    records=json.loads((root/'confidence_all.json').read_text(encoding='utf-8-sig'))
    report=json.loads((root/'sensitivity_report.json').read_text(encoding='utf-8-sig'))
    engine=create_engine('sqlite://')
    # Only tables needed for this test; raw tables are not queried.
    Base.metadata.create_all(engine,tables=[t for t in Base.metadata.sorted_tables if t.name in {'airports','analysis_runs','airport_features','airport_normalized_metrics','airport_scores','airport_sensitivity','airport_forecast_validation'}])
    with Session(engine) as db, db.begin():
        db.add_all([Airport(airport_code=r['airport_code'],name=r['airport_name'],city=r['city'],state_name=r['state_code'],state_code=r['state_code']) for r in records]); db.flush()
        run=persist_snapshot(db,records,report,'test')
    with Session(engine) as db:
        repo=AnalyticsRepository(db,run)
        assert db.scalar(select(func.count()).select_from(AirportScore))==4*len(records)
        ranking=AirportRankingEngine(records)
        for category in ('overall','terminal','airfield','air_service'):
            actual=repo.rank_airports(category)['results']; expected=ranking.rank_airports(category=category)['results']
            assert [(r['airport_code'],r['score']) for r in actual]==[(r['airport_code'],r['score']) for r in expected]
        assert repo.get_airport('SFO')['scores']['overall']['confidence']==next(r for r in records if r['airport_code']=='SFO')['confidence']['overall']
    print('ALL PERSISTENCE TESTS PASSED',len(records),'airports')
if __name__=='__main__': main()

"""Offline computation or import of an existing analysis snapshot."""
import argparse
import hashlib
import math
import json
from pathlib import Path
from sqlalchemy import select
from app.database import Base, engine, SessionLocal
from app.models import (Airport, AnalysisRun, AirportFeatures, AirportNormalizedMetric,
                        AirportScore, AirportSensitivity, AirportForecastValidation)
from app.scoring.ranking import AirportRankingEngine, VALID_CATEGORIES, get_score_data
from app.scoring.confidence import attach_confidence
from app.scoring.features import get_all_airport_features
from app.scoring.normalization import PeerGroupNormalizer
from app.scoring.engine import score_all_airports
from app.scoring.sensitivity import run_analysis


def equivalent(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equivalent(x,y) for x,y in zip(a,b))
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
    return a == b


def validate_snapshot(records, report):
    if not records or len({r['airport_code'] for r in records}) != len(records):
        raise ValueError('Empty snapshot or duplicate airports')
    for key in ('current_period', 'forecast_version', 'forecast_base_year', 'model_version'):
        if any(r[key] != records[0][key] for r in records):
            raise ValueError(f'Mixed {key}')
    if not equivalent(attach_confidence(records, report), records):
        raise ValueError('Confidence does not reproduce from supplied sensitivity report')
    json.dumps([records, report], allow_nan=False)


def persist_snapshot(db, records, report, source):
    validate_snapshot(records, report)
    ranking = AirportRankingEngine(records)
    if set(db.scalars(select(Airport.airport_code))) != {r['airport_code'] for r in records}:
        raise ValueError('Snapshot airport universe differs from database')
    first = records[0]
    mc = report['monte_carlo']
    digest = hashlib.sha256(json.dumps([records, report], sort_keys=True, allow_nan=False).encode()).hexdigest()
    run = AnalysisRun(status='running', period_start=first['current_period']['start'],
        period_end=first['current_period']['end'], forecast_version=first['forecast_version'],
        scoring_model_version=first['scoring']['model_version'], confidence_model_version=first['confidence']['model_version'],
        snapshot_hash=digest, metadata_json={'source':source, 'airport_count':len(records),
        'iterations':mc['iterations'], 'seed':mc['seed'], 'concentration':mc['concentration'],
        'baseline_counts':report['baseline_counts'], 'scenarios':report['scenarios']})
    db.add(run); db.flush()
    for r in records:
        code = r['airport_code']; keys = dict(analysis_run_id=run.id, airport_code=code)
        db.add(AirportFeatures(**keys, payload={k:v for k,v in r.items() if k not in ('normalization','scoring','confidence','forecast_validation')}))
        db.add(AirportForecastValidation(**keys, payload={'validation':r['forecast_validation']}))
        for metric, value in r['normalization']['metrics'].items():
            db.add(AirportNormalizedMetric(**keys, metric=metric, payload=value))
        for category in VALID_CATEGORIES:
            summary = ranking.get_airport_summary(code, category)
            confidence = r['confidence'][category]
            db.add(AirportScore(**keys, category=category, score=summary['score'],
                confidence_score=confidence['confidence_score'], coverage_pct=summary['coverage_pct'],
                national_rank=summary['national_rank'], peer_rank=summary['peer_rank'],
                payload={'summary':summary,'scoring':get_score_data(r,category),'confidence':confidence}))
            db.add(AirportSensitivity(**keys, category=category, payload=mc['by_category'][category][code]))
    run.status = 'completed'
    db.flush()
    return run.id


def main():
    p=argparse.ArgumentParser(); p.add_argument('mode', choices=['import','compute'])
    p.add_argument('--snapshot',default='data/snapshots/confidence_all.json'); p.add_argument('--sensitivity',default='data/snapshots/sensitivity_report.json')
    p.add_argument('--iterations',type=int,default=1000); args=p.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal.begin() as db:
        if args.mode=='import':
            records=json.loads(Path(args.snapshot).read_text(encoding='utf-8-sig'))
            report=json.loads(Path(args.sensitivity).read_text(encoding='utf-8-sig'))
        else:
            db.connection(execution_options={'isolation_level':'REPEATABLE READ'})
            features=get_all_airport_features(db)
            records=score_all_airports(PeerGroupNormalizer().fit_transform(features))
            report=run_analysis(records,iterations=args.iterations)
            records=attach_confidence(records,report)
        run_id=persist_snapshot(db,records,report,args.mode)
    print(f'Completed analysis run {run_id}')

if __name__=='__main__': main()

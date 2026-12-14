from sqlalchemy import select
from app.models import AnalysisRun, AirportScore, AirportFeatures, AirportNormalizedMetric, AirportSensitivity, AirportForecastValidation

class AnalyticsRepository:
    def __init__(self, db, run_id=None):
        self.db=db
        query=select(AnalysisRun).where(AnalysisRun.status=='completed')
        if run_id is not None: query=query.where(AnalysisRun.id==run_id)
        self.run=db.scalar(query.order_by(AnalysisRun.id.desc()).limit(1))
        if self.run is None: raise LookupError('No completed analysis run')

    def _rows(self, model, code=None):
        q=select(model).where(model.analysis_run_id==self.run.id)
        if code is not None: q=q.where(model.airport_code==code.upper())
        return list(self.db.scalars(q))

    def get_airport(self, code):
        rows=self._rows(AirportFeatures,code)
        if not rows: raise KeyError(code)
        return {'analysis_run_id':self.run.id, **rows[0].payload,
            'scores':{r.category:r.payload for r in self._rows(AirportScore,code)},
            'normalized_metrics':{r.metric:r.payload for r in self._rows(AirportNormalizedMetric,code)},
            'sensitivity':{r.category:r.payload for r in self._rows(AirportSensitivity,code)},
            'forecast_validation':self._rows(AirportForecastValidation,code)[0].payload['validation']}

    def rank_airports(self, category='overall', states=None, limit=10):
        if category not in ('overall','terminal','airfield','air_service') or not 1<=limit<=100:
            raise ValueError('Invalid category or limit')
        rows=self.db.scalars(select(AirportScore).where(AirportScore.analysis_run_id==self.run.id,
            AirportScore.category==category,AirportScore.score.is_not(None)).order_by(AirportScore.score.desc(),AirportScore.airport_code))
        states={s.upper() for s in states} if states else None
        results=[]; previous=None; rank=0
        for row in rows:
            summary=row.payload['summary']
            if states and summary['state_code'] not in states: continue
            if row.score!=previous: rank=len(results)+1; previous=row.score
            results.append({**summary,'filtered_rank':rank,'confidence_score':row.confidence_score})
        return {'analysis_run_id':self.run.id,'matched_scored_count':len(results),'results':results[:limit]}

from sqlalchemy import select
from app.agent.airport_search import search
from app.models import AirportFeatures, AirportScore
from app.repositories.analytics_repository import AnalyticsRepository
from app.scoring.regions import get_region_states
from app.scoring import config
from app.analytics.periods import Period, YearMonth
from app.analytics import traffic,growth,congestion,connectivity,demand,forecasts

class AgentTools:
    """One instance per request; completed analysis run pinned on construction."""
    def __init__(self, db, run_id=None):
        self.db=db
        self.repo=AnalyticsRepository(db,run_id)
        self.run=self.repo.run
    def context(self):
        return dict(analysis_run_id=self.run.id, period_start=self.run.period_start, period_end=self.run.period_end, forecast_version=self.run.forecast_version, scoring_model_version=self.run.scoring_model_version)
    def search_airports(self, query='', region=None, limit=10, state=None):
        states = set(get_region_states(region)) if region else None
        return search((row.payload for row in self.repo._rows(AirportFeatures)), query, state, states, limit)
    def rank_airports(self, category='overall', region=None, states=None, hub_types=None,min_enplanements=None,max_enplanements=None,min_coverage_pct=None,min_score=None,limit=10):
        allowed=set(get_region_states(region)) if region else None
        if states is not None:
            explicit={s.strip().upper() for s in states}
            allowed=explicit if allowed is None else allowed & explicit
        rows=self.db.scalars(select(AirportScore).where(AirportScore.analysis_run_id==self.run.id,AirportScore.category==category).order_by(AirportScore.score.desc(),AirportScore.airport_code))
        matched=scored=0; results=[]; previous=None; rank=0
        for row in rows:
            s=row.payload['summary']; pax=s['enplanements']
            if allowed is not None and s['state_code'] not in allowed: continue
            if hub_types is not None and s['hub_type'] not in hub_types: continue
            if min_enplanements is not None and (pax is None or pax<min_enplanements): continue
            if max_enplanements is not None and (pax is None or pax>max_enplanements): continue
            matched+=1
            if row.score is None: continue
            scored+=1
            if min_coverage_pct is not None and row.coverage_pct<min_coverage_pct: continue
            if min_score is not None and row.score<min_score: continue
            if row.score!=previous: rank=len(results)+1; previous=row.score
            c=row.payload['confidence']
            results.append({**s,'filtered_rank':rank,'confidence_score':row.confidence_score,'confidence_level':c['confidence_level']})
        return {'category':category,'matched_count':matched,'scored_count':scored,'unscored_count':matched-scored,'ranked_count':len(results),'results':results[:limit],'limitations':['Scores are relative to hub peers; not investment returns or absolute capacity.']}
    def get_airport_profile(self, airport_code):
        p=self.repo.get_airport(airport_code)
        return {k:v for k,v in p.items() if k not in ('normalized_metrics','sensitivity','scores')} | {'scores':{k:v['summary'] | {'confidence_score':v['confidence']['confidence_score']} for k,v in p['scores'].items()}}
    def explain_airport_score(self, airport_code, category='overall'):
        p=self.repo.get_airport(airport_code); s=p['scores'][category]
        return {'airport_code':airport_code,**s,'category_details':{k:v['scoring'] for k,v in p['scores'].items() if k!='overall'} if category=='overall' else None,'forecast_validation':p['forecast_validation']}
    def get_airport_confidence(self, airport_code, category='overall'):
        p=self.repo.get_airport(airport_code)
        return {'airport_code':airport_code,'confidence':p['scores'][category]['confidence'],'sensitivity':p['sensitivity'][category]}
    def compare_airports(self, airport_codes, category='overall'):
        profiles=[self.get_airport_profile(c) for c in airport_codes]
        return {'category':category,'airports':profiles,'same_peer_group':len({p['scores'][category]['hub_type'] for p in profiles})==1,'limitations':['Scores are peer-relative; compare raw features for absolute differences.']}
    def _period(self, code,start,end):
        self.repo.get_airport(code)
        def ym(s): return YearMonth(*map(int,s.split('-')))
        p=Period(ym(start or self.run.period_start),ym(end or self.run.period_end))
        if p.month_count>60: raise ValueError('Maximum period is 60 months')
        return p
    def _live(self, fn, airport_code,start=None,end=None,**kwargs):
        p=self._period(airport_code,start,end)
        return fn(self.db,airport_code,p,**kwargs)
    def get_airport_traffic(self, **kw): return self._live(traffic.get_airport_traffic,**kw)
    def get_airport_growth(self, **kw): return self._live(growth.get_airport_growth,**kw)
    def analyze_congestion(self, **kw): return self._live(congestion.get_airport_congestion,**kw)
    def analyze_demand(self, **kw): return self._live(demand.get_airport_demand,**kw)
    def analyze_connectivity(self, airport_code,start=None,end=None,top_n=10,long_haul_threshold=2500):
        p=self._period(airport_code,start,end)
        result=connectivity.get_airport_connectivity(self.db,airport_code,p,top_n=top_n)
        if long_haul_threshold!=2500: result['flight_distances']=connectivity.get_flight_distance_distribution(self.db,airport_code,p,long_haul_threshold=long_haul_threshold)
        return result
    def get_airport_forecast(self, airport_code,base_year=None,horizons=(1,5,10,20)):
        p=self.repo.get_airport(airport_code)
        result=forecasts.get_airport_forecast(self.db,airport_code,base_year=base_year if base_year is not None else p['forecast_base_year'],horizons=horizons,forecast_version=self.run.forecast_version)
        result['snapshot_forecast_validation']=p['forecast_validation']
        return result
    def get_model_methodology(self):
        if self.run.scoring_model_version!=config.SCORING_MODEL_VERSION: raise ValueError('Current configuration does not match stored model version')
        return {'category_weights':config.CATEGORY_WEIGHTS,'metric_weights':config.CATEGORY_METRIC_WEIGHTS,'normalization':config.METRIC_NORMALIZATION,'minimum_coverage_pct':config.MIN_METRIC_COVERAGE_PCT,'minimum_peer_group_size':config.MIN_PEER_GROUP_SIZE,'limitations':['Heuristic weights; not calibrated investment returns. Confidence is not a probability. Unmet demand is not directly observed.']}

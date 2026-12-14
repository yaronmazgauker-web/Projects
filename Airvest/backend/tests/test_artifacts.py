import unittest
from app.agent.artifacts import build_artifacts

class ArtifactTests(unittest.TestCase):
    def test_rank(self):
        a=build_artifacts([dict(name='rank_airports',result=dict(ok=True,data=dict(category='terminal',matched_count=2,results=[dict(airport_code='BGR',score=79.46,coverage_pct=100,confidence_score=94.96),dict(airport_code='PSM',score=None)])))])[0]
        self.assertEqual(a['rows'][0]['score'],79.46)
        self.assertIsNone(a['rows'][1]['score'])
    def test_failed(self):
        self.assertEqual(build_artifacts([dict(name='rank_airports',result=dict(ok=False))]),[])
    def test_breakdown(self):
        a=build_artifacts([dict(name='explain_airport_score',result=dict(ok=True,data=dict(summary=dict(airport_code='BGR',score=79),confidence=dict(confidence_score=95),scoring=dict(metric_contributions={'growth':dict(contribution=21)}))))])[0]
        self.assertEqual(a['contributions'][0]['value'],21)
    def test_forecast(self):
        a=build_artifacts([dict(name='get_airport_forecast',result=dict(ok=True,data=dict(airport_code='SFO',base_year=2026,baseline=dict(total_enplanements=100,data_type='estimate'),projections={'5_year':dict(target_year=2031,is_forecast=True,total_enplanements=dict(target_value=120))})))])[0]
        self.assertEqual([p['value'] for p in a['points']],[100,120])

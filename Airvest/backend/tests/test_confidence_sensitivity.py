import json, unittest
from pathlib import Path
from app.scoring.confidence import attach_confidence, CATEGORIES
from app.scoring.sensitivity import compare_rankings
class ConfidenceSensitivityTests(unittest.TestCase):
    def test_rank_stability(self):
        self.assertGreater(compare_rankings({'A':90,'B':80},{'A':90,'B':80})['spearman'],.999)
        self.assertEqual(compare_rankings({'A':90,'B':80},{'A':80,'B':90})['kendall'],-1)
    def test_confidence_snapshot(self):
        root=Path(__file__).resolve().parents[1]/'data'/'snapshots'
        records=json.loads((root/'confidence_all.json').read_text(encoding='utf-8-sig'))
        report=json.loads((root/'sensitivity_report.json').read_text(encoding='utf-8-sig'))
        out=attach_confidence(records,report)
        self.assertEqual(out,attach_confidence(records,report))
        for old,new in zip(records,out):
            self.assertEqual(old['scoring'],new['scoring'])
            for c in CATEGORIES:
                d=new['confidence'][c]; score=d['confidence_score']
                if score is not None:
                    self.assertTrue(0<=score<=100)
                    self.assertAlmostEqual(sum(x['weight'] for x in d['components'].values()),1)
                    self.assertAlmostEqual(sum(x['contribution'] or 0 for x in d['components'].values()),score,places=4)

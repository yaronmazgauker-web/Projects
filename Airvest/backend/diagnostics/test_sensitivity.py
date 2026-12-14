import argparse
import json
from pathlib import Path
from app.scoring.sensitivity import run_analysis, compare_rankings
from app.scoring.engine import score_all_airports

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',default='scoring_all.json')
    parser.add_argument('--iterations',type=int,default=1000)
    args=parser.parse_args()
    records=json.loads(Path(args.input).read_text(encoding='utf-8-sig'))
    assert compare_rankings({'A':90,'B':80},{'A':90,'B':80})['spearman'] > .999
    assert compare_rankings({'A':90},{'B':80})['common_count']==0
    assert compare_rankings({'A':90,'B':80},{'A':80,'B':90})['kendall']==-1
    report=run_analysis(records,args.iterations)
    print('Baseline reproduction passed:',report['baseline_counts'])
    for scenario in report['scenarios']:
        c=scenario['comparisons']['overall']
        print(scenario['name'], 'count=',c['scenario_count'],'rho=',c['spearman'],'top10=',c['top_10_overlap_pct'])
    Path('sensitivity_report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print('ALL SENSITIVITY TESTS PASSED')
if __name__=='__main__':
    main()

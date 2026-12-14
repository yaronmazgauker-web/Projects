"""Offline suite: no paid API calls or production database writes."""
import os, subprocess, sys
from pathlib import Path
os.environ['DATABASE_URL']='sqlite://'
os.chdir(Path(__file__).resolve().parents[1])
for p in sorted(Path('tests').glob('test_*.py')):
    module='tests.'+p.stem
    cmd=[sys.executable,'-m','unittest',module] if p.stem in {'test_security','test_artifacts','test_confidence_sensitivity'} else [sys.executable,'-m',module]
    subprocess.run(cmd,check=True)
print('Offline suite passed')

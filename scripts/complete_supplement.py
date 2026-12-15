"""Finish the dependent stages after the authorized London acquisition commits."""
import os
import subprocess
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
python = str(root / '.venv/bin/python')
source = root / 'data/raw/london/2026-09-17/reviews.csv.gz'
record = source.parent / 'download_provenance_reviews.json'
started = time.monotonic()
while not (source.is_file() and record.is_file()):
    if time.monotonic() - started > 2700:
        raise FileNotFoundError(f'London acquisition not committed: {source}')
    time.sleep(5)
commands = [
    [python, '-m', 'airbnbstudy.cli', 'audit', '--all-core'],
    [python, 'scripts/finalize_supplement.py'],
    [python, '-m', 'airbnbstudy.cross_text', '--city', 'london'],
    [python, '-m', 'airbnbstudy.cross_text', '--combine'],
    [python, 'scripts/replay_supplement.py'],
]
environment = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                   MKL_NUM_THREADS='1', MPLCONFIGDIR='/tmp/airbnb-mpl')
for command in commands:
    print('RUN ' + ' '.join(command), flush=True)
    subprocess.run(command, cwd=root, env=environment, check=True)
print('Dependent stages completed', flush=True)

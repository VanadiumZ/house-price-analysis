"""Run current frozen structured protocol and prove byte-for-byte scratch replay."""
import json
from pathlib import Path

from airbnbstudy.pipeline import run_study, verify_run

root = Path(__file__).resolve().parents[1]
output = run_study(root, None, ml=True, choice=True, quantile=True)
(root / 'reports/supplement/full_pipeline_id.txt').write_text(output.name + '\n')
print(f'Generated {output.name}; recomputing in scratch', flush=True)
qa = verify_run(root, output.name, recompute=True)
print(qa.read_text(), flush=True)
(root / 'reports/supplement/replay.json').write_text(json.dumps(json.loads(qa.read_text()), indent=2) + '\n')

"""Register completed review acquisitions without changing original raw bytes."""
import json
from pathlib import Path

import yaml

from airbnbstudy.artifacts import write_json
from airbnbstudy.config import load_cities, source_path
from airbnbstudy.ingest import file_sha256

root = Path(__file__).resolve().parents[1]
cities = load_cities(root)
records = {}
for city in ['london', 'sydney', 'bangkok', 'tokyo']:
    source = source_path(root, city, 'reviews', cities)
    record = json.loads((source.parent / 'download_provenance_reviews.json').read_text())
    assert source.is_file() and file_sha256(source) == record['sha256']
    assert record['url'] == cities[city]['files']['reviews']
    records[city] = record
write_json(root / 'reports/supplement/review_source_manifest.json', records)
config = root / 'config/approved_cities.yml'
approval = yaml.safe_load(config.read_text())
e0 = json.loads((root / 'reports/shared/source_manifest.json').read_text())
for city, record in records.items():
    assert e0[city]['reviews']['sha256'] == record['sha256']
    approval['cities'][city]['reviews_sha256'] = record['sha256']
config.write_text(yaml.safe_dump(approval, allow_unicode=True, sort_keys=False))
register = root / 'docs/source_register.md'
text = register.read_text()
if '## 2026-11-25 新增评论来源' not in text:
    text += '\n## 2026-11-25 新增评论来源\n\n'
    text += '| 城市 | 快照 | 原始评论行数 | 字节 | SHA-256 |\n|---|---|---:|---:|---|\n'
    for city in ['london', 'bangkok', 'tokyo']:
        r = records[city]
        text += f"| {city} | {r['snapshot_date']} | {r['source_rows']} | {r['bytes']} | `{r['sha256']}` |\n"
    text += '\n官方同日快照由用户补齐实验请求授权一次性取得。网络失败没有提交源文件；最后成功传输的时间与 URL 见私有下载清单及 reports/supplement/review_source_manifest.json。原始数据不可变。\n'
    register.write_text(text)
print('Four review sources verified and frozen')

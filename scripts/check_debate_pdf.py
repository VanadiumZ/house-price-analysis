"""Check rendered manuscript links, text, numerical examples, fonts and bounds."""
import json
import re
from pathlib import Path

import pandas as pd
import pymupdf
from PIL import Image, ImageDraw

from airbnbstudy.ingest import file_sha256

root = Path(__file__).resolve().parents[1]
folder = root / 'reports/latex'
source = json.loads((folder / 'source_manifest.json').read_text())
for path, expected in {**source['inputs'], **source['outputs']}.items():
    assert file_sha256(root / path) == expected, path
coef = pd.read_csv(root / 'reports/runs' / source['run_id'] / 'coefficients.csv')
price = coef.loc[coef.experiment_id.eq('E3') & coef.covariate_spec.eq('X')
                 & coef.price_policy.eq('raw') & coef.minimum_reviews.eq(0)]
preview = folder / 'previews'
preview.mkdir(exist_ok=True)
results = {}
for member in ['A', 'B']:
    stage = folder / f'member_{member}'
    path = stage / f'report_{member}.pdf'
    log = (stage / f'report_{member}.log').read_text(errors='replace')
    for forbidden in ['Missing character:', 'Overfull \\hbox', 'Overfull \\vbox', 'undefined references', 'Citation ', '! LaTeX Error']:
        assert forbidden not in log, (member, forbidden)
    doc = pymupdf.open(path)
    assert len(doc) >= 12 and len(doc.get_toc()) >= 20
    text = '\n'.join(page.get_text() for page in doc)
    compact = re.sub(r'\s+', '', text).replace('−', '-')
    for phrase in ['698,392', '83,756', '179,679', '765', '未完成', '参考文献', '复现与审阅附录']:
        assert phrase in compact, (member, phrase)
    numbers = 0
    for row in price.itertuples():
        for field in ['display_coef_P', 'display_ci_low', 'display_ci_high']:
            value = f'{getattr(row,field):+.2f}'
            assert value in compact, (member, row.city, field, value)
            numbers += 1
    pages = []
    external_links = 0
    for i, page in enumerate(doc):
        spans = [span for block in page.get_text('dict')['blocks'] if block['type'] == 0
                 for line in block['lines'] for span in line['spans'] if span['text'].strip()]
        assert spans, (member, 'empty page', i+1)
        for span in spans:
            x0, y0, x1, y1 = span['bbox']
            assert x0 >= -1 and y0 >= -1 and x1 <= page.rect.width+1 and y1 <= page.rect.height+1, (member, i+1, span)
        external_links += sum('uri' in link for link in page.get_links())
        pages.append(dict(page=i+1, text_characters=len(page.get_text()), images=len(page.get_images())))
    assert external_links >= 13
    for start in range(0, len(doc), 12):
        sheet = Image.new('RGB', (900, 4*445), '#dddddd')
        draw = ImageDraw.Draw(sheet)
        for offset in range(min(12, len(doc)-start)):
            page = doc[start+offset]
            pix = page.get_pixmap(matrix=pymupdf.Matrix(.46, .46), alpha=False)
            im = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
            x = (offset % 3)*300+(300-im.width)//2
            y = (offset // 3)*445+20
            sheet.paste(im, (x, y))
            draw.text((x, y-15), f'{member} / page {start+offset+1}', fill='black')
        sheet.save(preview / f'{member}_{start//12+1}.png')
    for i in [0, 4]:
        doc[i].get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False).save(preview / f'{member}_page_{i+1}.png')
    results[member] = dict(pages=len(doc), bookmarks=len(doc.get_toc()), external_links=external_links,
                           price_numbers_checked=numbers, missing_glyphs=0, overfull_boxes=0,
                           page_detail=pages,
                           artifacts={str(p.relative_to(root)): file_sha256(p)
                                      for p in [path, stage / f'report_{member}.tex',
                                                *sorted((stage / 'figures').iterdir())]})
(folder / 'pdf_qa.json').write_text(json.dumps(dict(status='verified',
    script_sha256=file_sha256(Path(__file__)), reports=results), ensure_ascii=False, indent=2)+'\n')
print(json.dumps({key: {k: v for k, v in value.items() if k not in ['artifacts', 'page_detail']}
                  for key, value in results.items()}, indent=2))

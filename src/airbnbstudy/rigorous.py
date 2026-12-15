"""Post-hoc workflow review; source replay, host sensitivity and text uncertainty."""

import argparse
import json
import math
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportion_confint

from .artifacts import run_output, write_csv, write_json
from .config import load_analysis, load_cities
from .econometrics import adjusted_sample, fit, result_row
from .ingest import file_sha256
from .pipeline import _inventory, _scan_privacy, verify_run
from .sample import KEY, main_sample
from .transform import silver_listings

BASE = '2203eec3bd339868a5d1'
OUTCOMES = ['price_local', 'review_scores_rating', 'review_scores_communication',
            'review_scores_value', 'review_scores_cleanliness', 'review_scores_checkin',
            'review_scores_accuracy']
LABELS = dict(zip(OUTCOMES, ['挂牌价', '总体评分', '沟通', '价值', '清洁', '入住', '准确度'], strict=True))


def host_weights(frame):
    return 1. / frame.groupby('host_id').host_id.transform('size')


def without_largest(frame):
    counts = (frame.loc[frame.host_scale.eq('P')].groupby('host_id').size()
              .rename('size').reset_index().sort_values(['size', 'host_id'], ascending=[False, True]))
    n = math.ceil(len(counts) * .01)
    excluded = counts.head(n).host_id
    return frame.loc[~frame.host_id.isin(excluded)].copy(), n


def validation_intervals(table):
    rows = []
    for row in table.to_dict('records'):
        for metric, denom in [('precision', row['true_positive_N'] + row['false_positive_N']),
                              ('recall', row['reference_positive_N'])]:
            low, high = proportion_confint(row['true_positive_N'], denom, method='wilson') if denom else (np.nan, np.nan)
            rows.append(dict(topic=row['topic'], host_scale=row['host_scale'], metric=metric,
                             successes=row['true_positive_N'], denominator=denom,
                             estimate=row['true_positive_N'] / denom if denom else np.nan,
                             ci_low=low, ci_high=high, reference='AI-assisted, reused holdout'))
    return pd.DataFrame(rows)


def sensitivity(main, config, city):
    joint = main.dropna(subset=OUTCOMES).loc[lambda x: x.price_local.gt(0)]
    rows = []
    for outcome in OUTCOMES:
        original = adjusted_sample(main, outcome, 'raw', None, 0, 'X')
        dropped, removed = without_largest(original)
        common = adjusted_sample(joint, outcome, 'raw', None, 0, 'X')
        for variant, frame, weights in [('baseline', original, None),
                                        ('equal_host', original, host_weights(original)),
                                        ('drop_top_1pct_P_hosts', dropped, None),
                                        ('joint_observed', common, None)]:
            row = result_row(frame, 'P8', outcome, 'raw', None, 0, 'X', len(main))
            row.update(city=city, variant=variant, excluded_P_hosts=removed if variant.startswith('drop') else 0)
            try:
                row.update(fit(frame, 'X', config, weights=weights), status='ok')
                if weights is not None:
                    row['method'] = 'Host-equal WLS; weights are observed cluster size inverses'
                for col in ['coef_P', 'ci_low', 'ci_high']:
                    row['display_' + col] = 100 * np.expm1(row[col]) if outcome == 'price_local' else row[col]
            except (ValueError, np.linalg.LinAlgError) as error:
                row.update(status='failed', error=str(error))
            rows.append(row)
    return pd.DataFrame(rows)


def table_md(frame, columns):
    header = '| ' + ' | '.join(columns) + ' |\n|' + '|'.join(['---'] * len(columns)) + '|\n'
    return header + '\n'.join('| ' + ' | '.join(str(x) for x in row) + ' |' for row in frame.itertuples(index=False, name=None))


def report(output, results, sources, checks, text):
    lines = ['# Airbnb 房东规模比较：全流程复审与严谨性报告', '',
             '日期：2026-11-24。来源：Inside Airbnb，四城 2026 年 9 月快照，CC BY 4.0。', '',
             '本报告将原研究、事后稳健性与文本测量证据分开。S=1、M=2–4、P≥5 均指同城可见房源数。'
             '主样本为最短住宿规则 1–3 晚的整套房源。P−S 是观察关联；并不识别公司身份或规模的因果作用。', '',
             '## 1. 数据获取与清洗复验', '',
             '逐个校验原始压缩文件 SHA-256，直接从四城 gzip 重建 Silver，逐字段比较原 Gold 中的主键、规模、'
             '结局、位置和物理控制。源文件不重复下载、不修改。原模型与新模型均使用城市内本币对数标价。', '']
    lines += [table_md(checks[['city', 'raw_N', 'main_N', 'fields_verified']], ['城市', '原始房源', '主样本', '复核字段数']), '',
              '每个结局的 N、S/M/P 数量、房东簇数、保留比例和样本 SHA 均见 sensitivity.csv。'
              '原始字段缺失率见 ../shared/quality_report.csv；分组结果覆盖见 ../shared/outcome_availability.csv。', '',
              '## 2. 原模型及新增的稳健性', '',
              '原模型 U 为未调整、L 为片区和产品调整、X 再加入物理设施、O 为共同支持重叠总体。'
              '所有区间按房东聚类。O 的原区间将估计权重视为固定，因此没有涵盖权重估计的额外不确定性。', '',
              '本轮在查看旧结果后固定三项补充：房东等权、去除每个结局 P 组最大的前 1% 房东、七个结果共同可观察。'
              '三者改变目标总体或权重，不能假定与原房源等权结果相同。84 项新增比较统一 BH；原 X 族校正保持原定义。'
              '表内区间为名义 95%，完整 q 值与失败原因在 CSV 中。', '']
    for city, group in results.groupby('city'):
        lines += [f'### {city}', '', '| 结局 | 设定 | P−S [95% CI] | 房源 / 房东 |', '|---|---|---|---|']
        for row in group.itertuples():
            val = f'{row.display_coef_P:+.3f} [{row.display_ci_low:+.3f}, {row.display_ci_high:+.3f}]' if row.status == 'ok' else '失败，见 CSV'
            lines.append(f'| {LABELS[row.outcome]} | {row.variant} | {val} | {row.N_listings} / {row.N_hosts} |')
        lines += ['', '挂牌价单位为百分比，其余为 1–5 分制的评分差。', '']
    lines += ['## 3. 文本处理、分析和验证', '',
              '悉尼原始评论 829,163 行；27 个冲突 ID 的 81 行全部隔离。按快照前 365 天过滤，'
              '清理空文本、HTML、重复文字，再识别语言。英文分析不能代表所有语言或所有住客。'
              '主题在房源内以评论数为分母聚合，然后按房东聚类；没有逐条评论星级。', '',
              '现有规则、VADER、TF-IDF 逻辑回归、线性 SVM 和词汇主题各自测量不同概念。'
              '词汇提及不是满意度，情绪不是投诉，AI 编码一致不是人类标准。'
              '原留出集仅 118 条，扩展方法复用该集合；保留其探索性结论，撤销任何“独立外部验证”的解释。', '',
              '新增分组验证区间如下。Wilson 区间只描述有限二项计数，未处理评论相关性或 AI 系统误差。'
              '零假阳性不等于总体精度 100%，小样本的召回差异不能当作已证实的组别测量偏差。', '']
    display = text.copy()
    display['interval'] = display.apply(lambda r: f'{r.estimate:.3f} [{r.ci_low:.3f}, {r.ci_high:.3f}]', axis=1)
    lines += [table_md(display[['topic', 'host_scale', 'metric', 'successes', 'denominator', 'interval']],
                       ['主题', '组别', '指标', '命中', '分母', '估计及95%区间']), '',
              '现有悉尼 E6 的噪音和维修规则差异可用于提出机制假设；清洁、入住障碍未通过原门槛，'
              '不得用未通过的分类器补出 B 的服务优势。完整主题、窗口和模型对照见原深度分析。', '',
              '## 4. 双方可立足的论据与反证', '',
              '**成员 A：** 伦敦和悉尼的沟通、价值及其他核心评分更支持 S；悉尼还有挂牌价优势。'
              '社交词汇差异仅作探索性佐证。必须承认亚洲两城 P 的较低挂牌价，以及评分缺失选择和未观察装修、住客构成。', '',
              '**成员 B：** 最有依据的主张是价格优势具有市场条件：东京和曼谷 P 的调整挂牌价较低。'
              '这支持某些市场的预算选择，并不证明规模经济机制。东京中等规模组的尾部表现是 M 的证据，不能挪给 P。'
              '现有证据不足以支持“规模化普遍更干净、入住更好或更安全”；伦敦、悉尼多项评分反而构成反证。', '',
              '双方共用完整结果表。低价与质量必须同时读；曼谷的折价不能覆盖其公开评分风险。'
              '不得为了双方各赢一半而更换阈值或只报告有利城市。', '',
              '## 5. 模型搭建和预测证据边界', '',
              '主推断用城市内固定效应与物理条件调整，保留 M。S/P 匹配单独检查共同支持、ESS、SMD 和样本损耗。'
              '主模型不自动控制 superhost、响应或同期文本，因为它们可能是过程变量。'
              '已有 Ridge 与 HistGradientBoosting 使用相同房东隔离折，迁移时剔除训练出现的账号。'
              'M0→M1 衡量规模的预测增益；M2 加入同期信息，只能解释同快照预测，不能当入住前预报。', '',
              '建议下一次研究冻结新时间快照后测试未来评分，并保留训练、调参、最终测试三级房东隔离。'
              '现有跨城结果不可解释为制度或文化的因果差异。', '',
              '## 6. 缺口与下一次数据采集协议', '',
              '本地未提供以下同快照评论，相关跨城文本阶段停止：', '',
              '- data/raw/london/2026-09-17/reviews.csv.gz',
              '- data/raw/bangkok/2026-09-22/reviews.csv.gz',
              '- data/raw/tokyo/2026-09-25/reviews.csv.gz', '',
              '后续取得官方清单对应文件后，以 --confirm 显式执行一次下载并冻结 SHA，禁止用其他日期静默替代。'
              '新评论与新快照均需单独登记采集范围、语言覆盖和进入条件。无交易数据时不估计入住率、营收、事故率。', '',
              '独立人工文本验证尚未完成：应在不含既有训练/留出房东的新样本中按 S/P、语言、长度分层抽取，'
              '盲于房东组别双人编码并仲裁。概率样本用于频率估计；罕见投诉富集样本用于诊断，不能直接混算发生率。'
              '冻结词表、模型和阈值后才打开最终测试集；按标签与组别报告 precision/recall/F1 及支持量，'
              '阳性不足继续扩大验证或降级。未通过的标签不得部署为确认性证据。', '',
              '尚未完成的进一步识别：重新估计倾向分数的房东簇 bootstrap、未观测混杂敏感性、独立未来快照测试。'
              '这些缺口不影响报告已有观察事实，但阻止将其升级为因果或普遍服务优势。', '',
              '## 7. 可复现性与来源', '',
              '运行：`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python -m airbnbstudy.rigorous`。'
              'run_manifest.json 记录来源、代码和配置 SHA；rebuild_checks.csv、sensitivity.csv、'
              'text_validation_intervals.csv 为本报告直接输入。旧报告及审计保留在 reports/runs、deep_dive 和 literature_extension。', '',
              '[Inside Airbnb 获取页](https://insideairbnb.com/get-the-data/)；'
              '[数据政策](https://insideairbnb.com/data-policies/)；'
              '[数据假设](https://insideairbnb.com/data-assumptions/)；'
              '[分组交叉验证原则](https://scikit-learn.org/stable/modules/cross_validation.html)。', '',
              '### 本轮实际核验的源文件哈希', '']
    for city, source in sources.items():
        lines.append(f"- {city} {source['listings']['snapshot_date']}: `{source['listings']['sha256']}`")
    (output / '全流程严谨报告.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def run(root, destination):
    verify_run(root, BASE)
    config, cities = load_analysis(root), load_cities(root)
    manifest = json.loads((root / 'reports/runs' / BASE / 'run_manifest.json').read_text())
    for name, expected in manifest['config_sha256'].items():
        if file_sha256(root / 'config' / name) != expected:
            raise ValueError(f'Current config differs from archived baseline: {name}')
    review_id = file_sha256(Path(__file__))[:20]
    prior = pd.read_csv(root / 'reports/runs' / BASE / 'coefficients.csv')
    tables, checks = [], []
    for city, source in manifest['sources'].items():
        fresh = silver_listings(root / source['listings']['file'], city, cities[city])
        old = pd.read_parquet(root / 'data/processed' / BASE / city / 'gold_listings_master.parquet')
        columns = [*KEY, 'host_id', 'host_scale', *OUTCOMES, 'minimum_nights', 'property_group',
                   'neighbourhood_cleansed', 'room_type', 'accommodates', 'bedrooms', 'bathrooms', 'beds']
        columns += [c for c in fresh if c.startswith('amenity_')]
        pd.testing.assert_frame_equal(fresh[columns].sort_values(KEY).reset_index(drop=True),
                                      old[columns].sort_values(KEY).reset_index(drop=True), check_dtype=False)
        main = main_sample(fresh, config)
        checks.append(dict(city=city, raw_N=len(fresh), main_N=len(main), fields_verified=len(columns)))
        results = sensitivity(main, config, city)
        anchor = prior.loc[prior.city.eq(city) & prior.covariate_spec.eq('X') & prior.price_policy.eq('raw')
                           & prior.minimum_reviews.eq(0) & prior.experiment_id.isin(['E3', 'E4'])]
        merged = results.loc[results.variant.eq('baseline')].merge(anchor, on='outcome', validate='one_to_one', suffixes=('_new', '_old'))
        if len(merged) != len(OUTCOMES):
            raise ValueError('Missing original-model anchors')
        for field in ['coef_P', 'se_P', 'N_listings', 'N_hosts']:
            np.testing.assert_allclose(merged[field + '_new'], merged[field + '_old'], rtol=1e-9, atol=1e-10)
        if not merged.sample_sha256_new.eq(merged.sample_sha256_old).all():
            raise ValueError('Anchor samples differ')
        results = results.assign(snapshot_date=cities[city]['snapshot_date'],
                                 currency=cities[city]['currency'], run_id=review_id,
                                 dataset_kind='official_local')
        tables.append(results)
        print(f'{city}: raw rebuild and seven anchors verified', flush=True)
    results = pd.concat(tables, ignore_index=True)
    mask = results.variant.ne('baseline')
    results['exploratory_q'] = np.nan
    results.loc[mask, 'exploratory_q'] = multipletests(results.loc[mask, 'p_value'].fillna(1), method='fdr_bh')[1]
    text_path = root / 'reports/shared/e6_validation_by_group.csv'
    text = validation_intervals(pd.read_csv(text_path))
    with run_output(destination) as output:
        write_csv(output / 'sensitivity.csv', results)
        write_csv(output / 'rebuild_checks.csv', pd.DataFrame(checks))
        write_csv(output / 'text_validation_intervals.csv', text)
        report(output, results, manifest['sources'], pd.DataFrame(checks), text)
        _scan_privacy(output)
        write_json(output / 'run_manifest.json', dict(
            run_id=review_id, python=sys.version.split()[0],
            packages={name: version(name) for name in manifest['packages']},
            baseline_run=BASE, sources=manifest['sources'], config_sha256=manifest['config_sha256'],
            module_sha256=file_sha256(Path(__file__)), text_input_sha256=file_sha256(text_path),
            artifacts=_inventory(output), successful_models=int(results.status.eq('ok').sum()),
            failed_models=int(results.status.eq('failed').sum()), baseline_anchors_verified=28))
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, default=Path('reports/rigorous_review'))
    args = parser.parse_args()
    destination = args.root / args.output
    if destination.exists():
        raise ValueError('Use a new --output directory to preserve prior evidence')
    print(run(args.root, destination))


if __name__ == '__main__':
    main()

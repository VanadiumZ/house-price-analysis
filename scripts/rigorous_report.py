"""Generate concise Chinese synthesis and debate briefs from verified P8 tables."""
import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

from airbnbstudy.ingest import file_sha256

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'reports/rigorous_review'
manifest = json.loads((DATA / 'run_manifest.json').read_text())
for name, sha in manifest['artifacts'].items():
    assert file_sha256(DATA / name) == sha, name
results = pd.read_csv(DATA / 'sensitivity.csv')
fig, axes = plt.subplots(1, 2, figsize=(13, 7))
variants = ['baseline', 'equal_host', 'drop_top_1pct_P_hosts', 'joint_observed']
colors = ['#475569', '#0369a1', '#c2410c', '#15803d']
for ax, outcome in zip(axes, ['price_local', 'review_scores_rating'], strict=True):
    subset = results.loc[results.outcome.eq(outcome)]
    for i, variant in enumerate(variants):
        rows = subset.loc[subset.variant.eq(variant)].sort_values('city')
        y = [k + (i - 1.5) * .15 for k in range(4)]
        ax.errorbar(rows.display_coef_P, y,
                    xerr=[rows.display_coef_P - rows.display_ci_low,
                          rows.display_ci_high - rows.display_coef_P],
                    fmt='o', color=colors[i], label=variant, capsize=3)
    ax.set_yticks(range(4), ['Bangkok', 'London', 'Sydney', 'Tokyo'])
    ax.axvline(0, color='black', linewidth=.7)
    ax.set_xlabel('P - S, percent' if outcome == 'price_local' else 'P - S, rating points')
    ax.set_title('Advertised local price' if outcome == 'price_local' else 'Overall public rating')
    ax.invert_yaxis()
fig.legend(*axes[0].get_legend_handles_labels(), loc='upper center', bbox_to_anchor=(.5, .94), ncol=4, fontsize=8)
fig.suptitle('Host weighting and selection sensitivity | nominal 95% host-cluster CIs')
fig.text(.04, .025, 'Inside Airbnb, Sep 2026 | Entire home, minimum nights 1-3 | S=1, M=2-4, P>=5\n'
         'Outcome-specific listing and host N: sensitivity.csv | Post-hoc associations, not causal effects', fontsize=9)
fig.tight_layout(rect=(0, .08, 1, .88))
figpath = ROOT / 'reports/shared/复审稳健性.png'
fig.savefig(figpath, dpi=180)
plt.close(fig)

def value(city, outcome, variant):
    r = results.loc[results.city.eq(city) & results.outcome.eq(outcome) & results.variant.eq(variant)].iloc[0]
    return f'{r.display_coef_P:+.2f} [{r.display_ci_low:+.2f}, {r.display_ci_high:+.2f}]'

lines = ['# Airbnb 房东规模比较：全流程复审总报告', '',
         '本轮完成四城原始房源重建、28 个原模型锚点复核、84 项新增敏感性、悉尼文本验证审计。'
         '报告的主要改进是检验结论依赖的分母与权重，而不是继续堆叠显著结果。'
         '本轮为看到旧结果后的探索性复审，新增 84 项统一做 BH 校正。', '',
         '## 主要发现', '',
         '**A 最坚实的论据是伦敦、悉尼公开评分的优势；B 最坚实的论据是东京、曼谷挂牌价的优势。** '
         'B 原先关于普遍标准化服务优越的假设没有得到充分支持。价格优势也不能证明规模经济，'
         '因为运营成本和实际成交价格没有被观察。', '',
         '悉尼的价格结论尤其需要修正：按房源计权和按房东计权回答不同问题。'
         '房东等权后溢价区间跨零，排除头部经营者亦如此；不能把房源层面的正价差推广到典型经营者。'
         '伦敦同样对计权方式敏感，原主模型价差区间跨零，房东等权时为负。', '',
         '| 城市 | 原 X | 房东等权 | 排除头部 1% P 房东 | 七结局共同可见 |',
         '|---|---|---|---|---|']
for city in ['sydney', 'london', 'bangkok', 'tokyo']:
    lines.append('| ' + city + ' | ' + ' | '.join(value(city, 'price_local', v) for v in variants) + ' |')
lines += ['', '表内为当地币种对数挂牌价差经指数转换的百分比及名义 95% 房东聚类区间。'
          '城市不混合原币价格。悉尼共同样本的名义区间虽高于零，新增全族 BH q 约 0.070，不能按校正后显著报告。', '',
          '![价格与评分的计权敏感性](复审稳健性.png)', '',
          '## 五个环节的审阅、改进与执行结果', '',
          '| 环节 | 审阅发现 | 本轮落实 | 保留边界 |', '|---|---|---|---|',
          '| 数据获取 | 已有四城房源，只有悉尼评论；研究计划顶部仍是下载前状态 | 检验来源及哈希，直接复用缓存，列明缺失路径 | 跨城文本及多期数据未执行 |',
          '| 数据处理 | 不同结局分母与大房东贡献不同 | 原始 gzip 重建；逐字段对照；统一结局样本；房东等权与头部剔除 | 共同可观察样本不消除缺失选择 |',
          '| 文本处理 | 冲突评论 ID、非英文与日期窗口影响样本 | 复核 81 行冲突隔离、语言与近窗分母、房源聚合 | 只有公开英文评论 |',
          '| 文本分析 | AI 参照、小样本、重复使用留出集限制可信度 | 原四主题系数独立重算；分组 precision/recall 加 Wilson 区间 | 不称人工验证，不把词汇出现当服务优势 |',
          '| 模型搭建 | 房源权重与房东权重估计目标不同；评分和价格样本不同 | 112 个模型完整发布；28 个原 X 锚点匹配；84 个新增比较全族校正 | 无因果识别；O 区间仍以权重为固定 |', '',
          '## 数据与统计方法', '',
          '四城官方房源共 179,679 条，主旅游样本 83,756 条。按 `(city, snapshot_date, listing_id)` 唯一，'
          'S=1、M=2–4、P≥5；未知规模不填成 S。主样本是整套且有效最短住宿 1–3 晚，不保证具体日期可订。'
          '挂牌价缺失、评分缺失不填零。每个模型给出 S/M/P 房源数、房东簇数、样本保留率和样本 SHA。', '',
          '基线逐城控制片区、产品、容量和物理设施，保留 M；响应、超级房东与同期文本不当作自动基线控制。'
          '房东等权对每个模型内每个账号的房源赋予倒数权重；头部剔除按每个结局内 P 组房源数排序，'
          '同规模并列按账号稳定排序，整簇剔除。共同样本要求标价、总体和五项核心评分都可观察。'
          '这些是不同目标总体的关联比较，不能互称因果效应。', '',
          '已有 U/L/X/O、低分阈值、分位数、规模档位、缺失评分范围、分组交叉验证和跨城预测结果继续保留。'
          '本轮重新执行完整结构化流水线；执行状态及实际新 run_id 以 [执行记录](../../docs/复审执行记录.md) 为准。', '',
          '## 文本证据如何解释', '',
          '悉尼原 E6 分析覆盖 8,556 套房源、3,951 位房东、126,692 条英文评论；'
          '350 条 AI 参照样本中有 88 条复标，留出为 118 条、79 位房东。'
          '复核了噪音、维修、主动沟通、正向价值四个合格规则的系数和聚类区间。'
          '噪音和维修提及在 P 较高，主动沟通与正向价值的差异区间跨零。'
          '清洁与入住规则没有通过原门槛，无法支持相关服务优劣判断。', '',
          '新增 Wilson 区间说明很小的验证分母不能提供精确的组别测量保证。'
          '例如只有少数预测阳性且没有假阳性时，精度点估计 1.00 仍有宽区间。'
          '这些区间也未包含共同 AI 偏差和评论相关性。后续 TF-IDF/SVM 扩展与词汇分析复用了同一留出集，'
          '属于回顾性比较；人工新房东盲测仍是升格为确认性文本结论的必要条件。', '',
          '## 两方论据、反驳与诚实边界', '',
          '- A：在伦敦、悉尼以沟通和价值及总体公开评分立论；价格部分明确悉尼对权重敏感。'
          '反驳 B 时引用实际评分与已通过规则的探索结果，不能推断事故或安全。',
          '- B：在东京、曼谷以挂牌价优势立论；承认曼谷价质权衡。'
          '东京 M 组的某些尾部优势仅属于 M，不能冒称 P 的标准化优势。',
          '- 共同结论：房东规模只是筛选信息；城市、具体房屋、公开评价与价格应合读。'
          '既没有全球通胜者，也没有证据证明规模本身导致体验变化。', '',
          '## 尚未完成的必要验证与数据需求', '',
          '缺少 London 2026-09-17、Bangkok 2026-09-22、Tokyo 2026-09-25 的 reviews.csv.gz，'
          '完整本地路径见技术附录。相关文本阶段停止，未编造跨城语言或投诉结果。'
          '取得数据时仅从冻结官方 URL 显式 --confirm 下载一次，验证压缩格式、CSV、快照和 SHA，再重新审计。', '',
          '独立人工验证需从未用过的房东抽样，按组别、语言、长度分层，双人盲标与仲裁；'
          '冻结候选、阈值和标签指南后才打开最终测试集。罕见主题可额外富集作分类诊断，'
          '其未经设计加权的比例不能代替总体主题率。', '',
          '倾向权重重新估计的房东簇 bootstrap、未观测混杂敏感性、独立未来快照预测尚未执行。'
          '当前不能宣布所有研究质量问题已解决。GitHub CI 也仍需远程仓库条件。', '',
          '## 可复核附件', '',
          '- [全部模型、分母、哈希和文本验证区间](../rigorous_review/全流程严谨报告.md)',
          '- [112 个模型完整 CSV](../rigorous_review/sensitivity.csv)',
          '- [数据重建检查](../rigorous_review/rebuild_checks.csv)',
          '- [文本分组区间](../rigorous_review/text_validation_intervals.csv)',
          '- [原始数据哈希登记](../../docs/source_register.md)',
          '- [运行命令、测试和失败记录](../../docs/复审执行记录.md)', '',
          '来源：Inside Airbnb. (2026). London 17 Sep, Sydney 16 Sep, Bangkok 22 Sep, Tokyo 25 Sep '
          '2026 listings; Sydney 16 Sep 2026 reviews [Data sets]. CC BY 4.0. '
          '[官方数据入口](https://insideairbnb.com/get-the-data/)。'
          '来源方要求按需下载、下载一次并署名，且说明不可售日不能区分预订与封房。'
          '[使用政策](https://insideairbnb.com/data-policies/) · [数据假设](https://insideairbnb.com/data-assumptions/)。']
reportpath = ROOT / 'reports/shared/全流程复审报告.md'
reportpath.write_text('\n'.join(lines) + '\n')
for member, title, argument in [
    ('A', '公开评分优势有市场边界', '我方最强依据是伦敦、悉尼 S 组较高的沟通、价值和总体公开评分，新增三类检验保留了总体评分方向。悉尼原挂牌溢价对房东权重和头部剔除敏感，应放弃“所有典型规模经营者都更贵”的说法。必须承认东京、曼谷的 P 组折价。'),
    ('B', '特定市场的挂牌折价，而非普遍服务优越', '我方可立足于东京、曼谷 P 组较低的调整挂牌价，三种新增检验仍保留折价。它并不直接证明规模经济机制，也不能抹去曼谷的价质权衡。伦敦和悉尼评分反证必须接受；清洁、入住文本验证不足，不能声称标准化服务已经胜出。')]:
    (ROOT / f'reports/member_{member}/复审论证.md').write_text(
        f'# 成员 {member}：{title}\n\n{argument}\n\n'
        '所有论据是观察关联，不能推出公司身份、实际订单价或事故率。双方共享模型与分母，不筛选有利结果。\n\n'
        '[共享总报告](../shared/全流程复审报告.md) · [完整技术表](../rigorous_review/全流程严谨报告.md)\n')
(ROOT / 'reports/shared/rigorous_synthesis_manifest.json').write_text(json.dumps({
    'input_manifest_sha256': file_sha256(DATA / 'run_manifest.json'),
    'script_sha256': file_sha256(Path(__file__)),
    'outputs': {str(p.relative_to(ROOT)): file_sha256(p) for p in [reportpath, figpath]},
}, indent=2) + '\n')
print(reportpath)

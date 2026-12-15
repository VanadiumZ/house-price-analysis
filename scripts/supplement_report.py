"""Render supplementary evidence and regional cases from executed aggregate outputs."""
import json
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use('Agg')
import matplotlib.pyplot as plt

from airbnbstudy.ingest import file_sha256

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/supplement'
CITIES = ['london', 'sydney', 'bangkok', 'tokyo']
NAMES = dict(london='伦敦', sydney='悉尼', bangkok='曼谷', tokyo='东京')
LABELS = {'price_local': '挂牌价', 'review_scores_rating': '总体评分',
          'review_scores_communication': '沟通', 'review_scores_value': '价值',
          'review_scores_cleanliness': '清洁', 'review_scores_checkin': '入住',
          'review_scores_accuracy': '准确度'}


def md_table(frame):
    return '| ' + ' | '.join(frame.columns) + ' |\n|' + '|'.join(['---'] * len(frame.columns)) + '|\n' + '\n'.join(
        '| ' + ' | '.join(str(x) for x in row) + ' |' for row in frame.itertuples(index=False, name=None))


def interval(row):
    if row.status != 'ok':
        return '未达门槛'
    return f'{row.display_coef_P:+.3f} [{row.display_ci_low:+.3f}, {row.display_ci_high:+.3f}]'


def main():
    region = pd.read_csv(OUT / 'structural/regional_models.csv')
    sensitivity = pd.read_csv(OUT / 'structural/omitted_confounder_grid.csv')
    boot = pd.concat([pd.read_csv(OUT / 'bootstrap' / city / 'bootstrap_summary.csv') for city in CITIES], ignore_index=True)
    text = pd.read_csv(OUT / 'text/all_topic_differences.csv')
    designs = {city: json.loads((OUT / 'text' / city / 'sampling_design.json').read_text()) for city in CITIES}
    replay = json.loads((OUT / 'replay.json').read_text())
    assert replay['recomputed'] and replay['status'] == 'verified'
    lines = ['# 缺失实验补充与城市地域案例报告', '', '2026-11-25 · Inside Airbnb 2026 年 9 月四城快照 · CC BY 4.0', '',
             '本报告补齐可由现有数据与公开官方来源执行的计算阶段：新增缺失评论、跨城抽样文本、'
             '重新估计倾向权重的房东簇 bootstrap、遗漏变量敏感性、开放程度敏感性、按事先规则选择的片区案例，以及严格重算发布核验。'
             '独立人类标注、真实交易、晚于当前快照的验证标签仍需外部资料，未伪装为完成。', '',
             '## 1. 实验台账与数据获取', '',
             'S=1、M=2–4、P≥5 是同城平台可见房源数。主样本为整套、有效最短住宿 1–3 晚；'
             '不等于某日期可订三晚，不代表公司产权。价格按本币取对数，只比较城内比例差。', '',
             f'严格复现运行 `{replay["run_id"]}` 在独立临时目录重建，并逐字节核验 {replay["artifacts_verified"]} 个产物。'
             '该重算覆盖结构化主流水线（含预测、分位数与选择情景）；本轮新增 bootstrap、文本、地域与开放程度实验'
             '另有阶段清单和独立数值审计，其中遗漏混杂/地域三个汇总表也已用最终代码逐字节复算。'
             'bootstrap 和跨城文本尚未全量第二次重跑；模型样本、来源、依赖和配置哈希均保留。', '']
    source_rows = []
    for city in CITIES:
        for record in (ROOT / 'data/raw' / city).rglob('download_provenance_reviews.json'):
            source = json.loads(record.read_text())
            source_rows.append(dict(城市=NAMES[city], 快照=source['snapshot_date'], 评论行数=source['source_rows'], SHA256=source['sha256']))
    quality = pd.read_csv(ROOT / 'reports/shared/audit_summary.csv')
    quality_rows = []
    for r in quality.itertuples():
        quality_rows.append([NAMES[r.city], r.listings_source_rows, r.listings_main_total,
                             r.listings_main_S, r.listings_main_P,
                             f'{100*r.listings_price_valid_main_S/r.listings_main_S:.1f}% / {100*r.listings_price_valid_main_P/r.listings_main_P:.1f}%',
                             int(r.reviews_quarantined_duplicate_rows), int(r.reviews_future_reviews)])
    lines += [md_table(pd.DataFrame(source_rows)), '',
              md_table(pd.DataFrame(quality_rows, columns=['城市', '房源总数', '主样本', 'S房源', 'P房源', '有价覆盖 S/P', '冲突评论隔离', '快照后评论排除'])), '',
              '压缩字节和 CSV 验证后才纳入；重复 ID 全部隔离、超出快照的未来评论排除、评论先按房源聚合。'
              '原始评论与匿名映射均在 Git 忽略目录；详细 E0 流程与字段缺失仍见质量 CSV。', '',
              '**来源质量警报：** 东京 698,392 行（源评论的 41.64%）被隔离；156,809 个重复 ID 都对应不同房源和不同内容。'
              '伦敦有 4,249 个此类 ID，悉尼有 27 个，曼谷未发现。它们不是简单的完全重复记录，不能任意保留第一行。'
              '目前未确定冲突成因；不推测为平台错误，也不通过数字修补制造有效 ID。东京文本估计只代表隔离后可保留的评论，'
              '这种来源选择不能靠后续人工标注消除。结构化挂牌价与房源评分来自独立 listings 文件，不使用这些评论行计算。'
              '[完整 ID 诊断](../supplement/review_duplicate_diagnostics.csv)。', '',
              '## 2. 房东簇 bootstrap：每次重新估计倾向评分', '',
              '每城固定 499 次，S/P 内按房东有放回抽取整簇；重复抽中的同一房东按不同抽样副本计。'
              '每次重建物理控制、逻辑倾向模型、精确层与共同支持、重叠权重；再检查原 ESS、SMD、房源及房东数门槛。'
              '七个结果同一重复共用倾向拟合，结果特定的有效样本仍独立检查。', '',
              '原点估计失败或成功重复不足 90% 时不发布区间；全部失败记录保留。'
              '这是带门槛的估计过程在重抽样下是否稳定的检验，不应将失败重复静默丢弃后自称可靠。'
              '百分位区间为探索性近似；共同支持边界非光滑、499 次的尾部 Monte Carlo 精度有限。', '']
    rows = []
    for r in boot.itertuples():
        bounds = f'[{r.display_ci_low:+.3f}, {r.display_ci_high:+.3f}]' if r.interval_status == 'exploratory' else '不发布：未达稳定性门槛'
        rows.append([NAMES[r.city], LABELS[r.outcome], int(r.N), int(r.N_hosts),
                     f'{r.display_coef:+.3f}' if r.status == 'ok' else '点估计门槛失败',
                     f'{r.draws_success}/{r.draws_requested}', bounds])
    lines += [md_table(pd.DataFrame(rows, columns=['城市', '结果', '原点N', '原点房东数', '原点P−S', '成功重复', '重估权重95%区间'])), '',
              '悉尼价格的重估权重区间跨零，而评分方向继续支持 S；东京价格折价保留。曼谷价格仅有 240/499 次重复通过门槛，评分的原点估计也未通过；伦敦价格 0/499 次通过。这些情况不能发布稳定的重叠推断，更不等于价差为零。伦敦六项评分则全部 499 次通过。', '',
              '挂牌价单位为百分比；评分为分值。不得把重新抽样的重叠总体与原全样本 X 混成一个估计。'
              '原固定权重区间仅包括结果模型误差，本轮把重估倾向与共同支持变化纳入，但仍不能控制未观察混杂。'
              '[重叠权重原始方法](https://www2.stat.duke.edu/~fl35/papers/psweight_final.pdf)。', '',
              '## 3. 遗漏变量敏感性', '',
              '对原 X 七结果残差化，令未观察 U 与规模的偏 R² 为 r_D，与结果的偏 R² 为 r_Y。'
              '偏差幅度界为 sqrt(r_Y*r_D/(1-r_D))*sqrt(SSE_Y/SSE_D)。'
              '等强度归零阈值令 r_D=r_Y，解出足以将当前点估计推至零的强度。'
              '此分析衡量点估计敏感性，不使用 iid 标准误替代房东聚类推断，也不产生“已识别因果”的证明。'
              '[Cinelli 与 Hazlett 原文](https://carloscinelli.com/files/Cinelli%20and%20Hazlett%20-%20Making%20Sense%20of%20Sensitivity.pdf)。', '']
    rv = sensitivity[['city', 'outcome', 'equal_strength_r2_to_zero']].drop_duplicates()
    rv['等强度偏R²归零阈值'] = rv.equal_strength_r2_to_zero.map(lambda x: f'{100*x:.2f}%')
    rv['城市'] = rv.city.map(NAMES)
    rv['结果'] = rv.outcome.map(LABELS)
    lines += [md_table(rv[['城市', '结果', '等强度偏R²归零阈值']]), '',
              '例如伦敦主模型的价差很接近零，极弱的遗漏关联即可改变其点估计；'
              '伦敦与悉尼总体评分需要更强的等强度关联才能归零。'
              '未观察装修、街道微区位、住客构成是否达到这些强度并没有从数据中识别。', '',
              '## 4. 跨城文本：抽样、语言选择与外部测量', '',
              '每城 S/P 各随机选至多 600 套有近 365 日有效评论的主样本房源，再每套固定随机顺序抽最多 20 条去重评论。'
              '语言覆盖用两阶段入样概率的倒数加权估计，下面的比例是隔离冲突 ID 后该主样本可保留评论总体的估计，不是全市普查。'
              '分类只用冻结的否定感知英语规则，不在新城市数据上调参。', '']
    counts = []
    for city in CITIES:
        langs = pd.read_csv(OUT / 'text' / city / 'language_estimates.csv')
        for arm in ['S', 'P']:
            english = langs.loc[langs.host_scale.eq(arm) & langs.language.eq('en'), 'estimated_share'].sum()
            counts.append([NAMES[city], arm, designs[city]['sampled_listings_by_arm'][arm],
                           int(langs.loc[langs.host_scale.eq(arm), 'sampled_reviews'].sum()), f'{100*english:.2f}%'])
    lines += [md_table(pd.DataFrame(counts, columns=['城市', '组别', '抽样房源', '抽样评论', '加权英文占比估计'])), '',
              '英文评论在房源内聚合，回归控制原物理和位置变量，并加平均文本长度、评论距快照天数。'
              '同时计算至少 1/5 条样本英文评论的情景。四城×13主题×2种分母共 104 个比较一起做 BH，失败保留 p=1 槽位。'
              '采样造成的主题测量变异及语言识别误差未全部进入回归区间；新城市仍缺独立人类验证，所有主题均属探索。', '']
    selected = text.loc[text.minimum_sampled_english.eq(1) & text.outcome.isin(['personal_communication', 'positive_value', 'noise', 'maintenance_issue'])].copy()
    selected['城市'] = selected.city.map(NAMES)
    selected['主题'] = selected.outcome
    selected['P−S及名义95%区间（百分点）'] = selected.apply(interval, axis=1)
    selected['探索q'] = selected.exploratory_q.map(lambda x: f'{x:.4g}')
    lines += [md_table(selected[['城市', '主题', 'P−S及名义95%区间（百分点）', 'N_listings', 'N_hosts', '探索q']]), '',
              '新增样本没有呈现跨城一致的个性化沟通或正面价值提及差异；不能因为研究动机强调“个人化服务”就把这些空结果改写成支持。'
              '悉尼维修问题规则在至少 1 条英文评论口径下测得 P 提及较高，但尚缺新的独立人类验证，仍不能升级为真实故障风险比较。', '',
              '阳性提及不是事故率；无提及也不是无问题。不能把未通过原门槛的清洁、入住规则当成已验证服务指标。'
              '全部 13 主题和失败模型在 all_topic_differences.csv，不只报告上表四项。', '',
              f'新盲标包合计 {sum(d["human_packet_N"] for d in designs.values())} 条，排除旧参照样本所有房东，'
              '双人表标签留空；详见独立人工验证交接。它们是待完成的外部质量条件，不算人工实验结果。', '',
              '## 5. 地域案例：先看城内事实，再用当地文献解释', '',
              '![区域挂牌价与区间](../supplement/regional_price.png)', '',
              '按主样本房源量事先选每城前三个片区，并对七结果用同一 X 调整；全部 84 个比较一起 BH，失败保留。'
              '这些是统计区域案例，不是访谈或个人经营者故事；没有编造房东身份或评论引语。片区不是依据显著性挑出。地理字段是数据提供者的清洗名称，未自动映射当前法规边界。', '']
    for city in CITIES:
        data = region.loc[region.city.eq(city) & region.outcome.isin(['price_local', 'review_scores_rating'])].copy()
        data['片区'] = data.neighbourhood
        data['结果'] = data.outcome.map(LABELS)
        data['P−S [95%区间]'] = data.apply(interval, axis=1)
        data['q'] = data.exploratory_q.map(lambda x: f'{x:.4g}')
        lines += [f'### {NAMES[city]}', '', md_table(data[['片区', '结果', 'P−S [95%区间]', 'N_listings', 'N_hosts', 'q']]), '']
        if city == 'london':
            lines += ['Westminster、Kensington and Chelsea、Camden 的调整价差区间都跨零，而总体评分方向支持 S。'
                      '这说明全市原始挂牌溢价不能直接解释为普遍规模溢价。Quattrone 等研究将伦敦房源与人口普查及酒店分布关联，'
                      '提示供给与区位的社会经济结构需一起看；旧数据不能替代本轮快照。'
                      '[论文](https://arxiv.org/abs/1602.02238)。', '',
                      '2026 年 6 月英国议会答复确认，符合 council-tax 等条件的住宅有每年最多 90 晚的规划豁免，超出需规划许可。'
                      '这可能影响偶发和持续经营者进入观察样本的方式；本研究没有许可匹配与实际出租日数，不能判定 P 违法或估计规则效应。'
                      '[同期官方答复](https://questions-statements.parliament.uk/written-questions/detail/2026-06-22/11673/)。', '']
        elif city == 'sydney':
            lines += ['Sydney 与 Waverley 的总体评分支持 S；Waverley 价格名义区间虽为正，多重校正后不够稳健。'
                      'Pittwater 因 P 房东数不足而拒绝推断，不能用表面差异补结论。Thackway 等研究显示悉尼 Airbnb 活动与住房市场存在空间异质性；'
                      '其研究对象是住宅销售价格，不能搬作本研究夜间标价的效应。'
                      '[研究](https://doi.org/10.3390/ijgi11010065)。', '',
                      'NSW 框架区分房东同住与非同住，Greater Sydney 非同住通常受 180 日上限，连续至少 21 日的预订另有计日规则。'
                      '因此短住整套筛选对应一个制度相关的子市场，但不等于已核实法律分类。Pittwater 等数据地域名称需先与当前行政边界对应，'
                      '才能做更细政策匹配。不能把 Byron Shire 的规则套在悉尼。'
                      '[政府框架](https://www.planning.nsw.gov.au/sites/default/files/2024-02/stra-legislative-framework-faq.pdf)。', '']
        elif city == 'bangkok':
            lines += ['全市挂牌折价在 Vadhana 和 Khlong Toei 的单独比较中区间跨零；Huai Khwang 的比较因支持门槛失败。'
                      '全市平均关系不应当作每个旅游片区都存在的折价。Khotcharee 与 Fukushima 对内城旅游区的研究指出公寓与共管公寓转换机制不同，'
                      '且轨交邻近与转换并非统一关系；因此物业治理与片区结构是待检验机制，而非直接归因于旅客文化。'
                      '[研究](https://doi.org/10.14398/urpr.10.243)。', '',
                      '泰国 2023 年皇家公报规定，小规模住宿例外涉及不超过 8 房、30 人，以及官方检查和受理等条件。'
                      '这些条件按住宿场所定义，与本研究账号 P≥5 不是同一单位。没有逐套许可和建筑资料，不能推断平台房源是否合法，'
                      '也不能用不确定的合法性解释所见低价。'
                      '[公报原文第1–2页](https://ratchakitcha.soc.go.th/documents/140A052N0000000001200.pdf)。', '']
        else:
            lines += ['Shinjuku Ku、Sumida Ku、Taito Ku 的挂牌折价在探索性校正后保留，但总体评分没有同样一致的方向：'
                      '新宿点估计为正且区间跨零，不能将全市小幅评分差简单推广到每个区。馬場与藤賀的研究指出东京各区的土地用途和实施限制不同，'
                      '支持逐区检验。'
                      '[研究](https://doi.org/10.3130/aijt.29.1537)。', '',
                      '日本届出住宅路径按年最多 180 日，不能把这一上限施加给所有旅馆业许可住宿；新宿住居专用地域又有星期一中午至星期五中午的实施限制。'
                      '两种制度层级都可能改变观察到的房屋组合，单一城市固定效应无法解释全部选择。本文没有土地用途或许可证匹配，'
                      '不把制度背景写成已识别的降价原因。'
                      '[国家制度](https://www.mlit.go.jp/kankocho/minpaku/overview/minpaku/law1_en.html) · '
                      '[新宿官方规则](https://www.city.shinjuku.lg.jp/kenkou/eisei03_002086.html)。', '']
    available = pd.read_csv(OUT / 'availability/models.csv')
    aflow = pd.read_csv(OUT / 'availability/sample_flow.csv')
    av = available.loc[available.outcome.isin(['price_local', 'review_scores_rating'])].copy()
    av['城市'] = av.city.map(NAMES)
    av['开放日数至少'] = av.minimum_availability_days
    av['结果'] = av.outcome.map(LABELS)
    av['P−S [95%区间]'] = av.apply(interval, axis=1)
    av['q'] = av.exploratory_q.map(lambda x: f'{x:.4g}')
    lines += ['## 6. E11：开放程度敏感性与跨时间缺口', '',
              '使用已取得的 listings.availability_365，先检查是否为 0–365 的整数，再分别保留至少 1 日和至少 90 日开放的主样本房源。'
              '四城×七结果×两个阈值共 56 个 X 模型，统一探索性 BH。开放日数是平台导出字段，既不是实际入住日数，也不能确认连续三晚可订。'
              '按开放程度筛选会改变目标总体并可能引入需求或经营策略相关选择，不作为主模型的自动“校正”。', '',
              md_table(aflow.rename(columns={'city': '城市', 'host_scale': '组别', 'source_missing': '原字段缺失',
                                           'invalid_nonmissing': '非法非缺失', 'valid': '有效', 'positive': '至少1日',
                                           'at_least_90': '至少90日'})), '',
              md_table(av[['城市', '开放日数至少', '结果', 'P−S [95%区间]', 'N_listings', 'N_hosts', 'q']]), '',
              '[全部 56 个模型](../supplement/availability/models.csv)；'
              '伦敦价差仍跨零，东京与曼谷挂牌折价仍保留；悉尼在这两个 X 子样本的挂牌溢价为正。'
              '这一结果与悉尼重叠 bootstrap 区间跨零并不矛盾：子样本、权重和不确定性处理不同，不能用前者覆盖后者。'
              '这完成 E11 的开放程度补充，不代替尚缺未来标签的时间验证。', '',
              '## 7. 双方论据的最终适用范围', '',
              '**A 可以坚持：** 伦敦、悉尼的公开评分优势在多种口径下得到支持，部分主要片区也出现相同方向。'
              '必须收窄悉尼“典型规模房东更贵”的表述，并承认亚洲市场的挂牌折价。', '',
              '**B 可以坚持：** 东京多个主要片区的挂牌折价提供更具体的预算选择证据；曼谷全市折价具有地域限制。'
              '曼谷重叠 bootstrap 的稳定性门槛没有通过，不能把全市 X 折价冒称已由稳健匹配确认。不能据此证明规模经济机制，更不能声称规模化普遍更清洁、更安全或入住更顺畅。', '',
              '本轮 bootstrap 若门槛未通过，必须把它当作重叠比较不稳定的证据；不能用已经得到的主回归显著性掩盖。'
              '独立人工验证未完成前，新增跨城主题仍只用于提出解释线索。', '',
              '## 8. 文档、复算与外部条件', '',
              f'- [本轮结构化主模型完整结果](../evidence/{replay["run_id"]}/coefficients.csv)：528 个槽位，含 63 个明确记录的失败。',
              f'- [本轮预测指标](../evidence/{replay["run_id"]}/ml_metrics.csv)：按房东划分；同快照预测不是未来预测。',
              '- [上一轮 112 个样本和权重敏感性模型](../rigorous_review/sensitivity.csv)',
              '- [四城全部来源 SHA 登记](../../docs/source_register.md)',
              '- [补充实验独立审计](../supplement/audit.json)',
              '- [详细执行记录](../../docs/补充实验执行记录.md)',
              '- [文献检索与证据映射](../../docs/地域文献检索记录.md)',
              '- [新人工验证操作指南](../../docs/独立人工验证交接.md)',
              '- [区域模型完整表](../supplement/structural/regional_models.csv)',
              '- [遗漏变量网格](../supplement/structural/omitted_confounder_grid.csv)',
              '- [全部文本模型与失败记录](../supplement/text/all_topic_differences.csv)', '',
              '真正未来评分预测仍缺晚于 2026 年 9 月的已核验官方快照；四城获取页本次未提供更晚的已验证链接。'
              '交易数据、住客未留言体验、独立人工标签以及 GitHub 远程 CI 也未得到。'
              '这些外部条件不能通过补跑代码制造出来。报告将计算完成与识别/验证完成分开。', '',
              '数据引用：Inside Airbnb. (2026). London 17 September, Sydney 16 September, Bangkok 22 September, Tokyo 25 September 2026 listings and reviews [Data sets]. CC BY 4.0. [官方获取页](https://insideairbnb.com/get-the-data/)。各压缩文件的确切 SHA、URL、字节与行数见来源清单。']
    path = ROOT / 'reports/shared/补充实验与地域案例报告.md'
    path.write_text('\n'.join(lines) + '\n')
    for member, argument in [
        ('A', '伦敦、悉尼的公开评分差异以及主要片区结果，是我方较有支撑的论据。悉尼重估倾向权重后的价格区间跨零，因此价格优势必须收窄。不能把公开评分、英文主题或社交词汇解释成真实事故率或所有旅客体验。'),
        ('B', '东京的挂牌折价在主要片区及重估权重 bootstrap 中保留，是我方可立足的预算论据。曼谷全市 X 折价不能直接推广到各片区；其重叠 bootstrap 不稳定，必须公开承认。现有数据没有证明规模化普遍更清洁、入住更好或更安全。')]:
        (ROOT / f'reports/member_{member}/补充实验论证.md').write_text(
            f'# 成员 {member}：补充实验后的论证\n\n{argument}\n\n'
            '当地法规与住房市场文献提供可能的选择机制，而不是由四城横截面识别出的政策效果。'
            '不得根据账号房源数推断许可、产权或违法状态。独立人工标签尚未完成，跨城主题只作探索。\n\n'
            '[共同报告与全部反证](../shared/补充实验与地域案例报告.md) · '
            '[地域文献证据表](../../docs/地域文献检索记录.md) · '
            '[执行与失败记录](../../docs/补充实验执行记录.md)\n')
    # Scientific figures generated only from actual estimates.
    fig, ax = plt.subplots(figsize=(10, 7))
    price = region.loc[region.outcome.eq('price_local')].reset_index(drop=True)
    for i, r in price.iterrows():
        if r.status == 'ok':
            ax.errorbar(r.display_coef_P, i, xerr=[[r.display_coef_P-r.display_ci_low], [r.display_ci_high-r.display_coef_P]], fmt='o', color='#0369a1', capsize=3)
        else:
            ax.text(0, i, 'support gate failed', fontsize=8, color='#991b1b')
    labels = price.apply(lambda r: f'{r.city}: {r.neighbourhood} (N={r.N_listings}, H={r.N_hosts})', axis=1)
    ax.set_yticks(range(len(price)), labels)
    ax.axvline(0, color='black', linewidth=.7)
    ax.invert_yaxis()
    ax.set_xlabel('P - S advertised price, percent; nominal host-cluster 95% CI')
    ax.set_title('Top three sample-size neighbourhoods per city | Inside Airbnb Sep 2026')
    fig.text(.02, .015, 'S=1, M=2-4, P>=5 | Entire home, minimum nights 1-3 | X-adjusted associations\n'
             'Snapshots: London Sep 17; Sydney Sep 16; Bangkok Sep 22; Tokyo Sep 25, 2026. N=listings; H=hosts.', fontsize=8)
    fig.tight_layout(rect=(0, .08, 1, 1))
    fig.savefig(OUT / 'regional_price.png', dpi=180)
    plt.close(fig)
    # Keep published tables separate from the pipeline's atomic run directory.
    from shutil import copyfile
    export = ROOT / 'reports/evidence' / replay['run_id']
    export.mkdir(parents=True, exist_ok=True)
    tables = [export / name for name in ('coefficients.csv', 'ml_metrics.csv')]
    for table in tables:
        copyfile(ROOT / 'reports/runs' / replay['run_id'] / table.name, table)
    artifacts = {str(p.relative_to(ROOT)): file_sha256(p) for p in [*tables, path, OUT / 'regional_price.png',
                 ROOT / 'reports/member_A/补充实验论证.md', ROOT / 'reports/member_B/补充实验论证.md']}
    inputs = {str(p.relative_to(ROOT)): file_sha256(p) for p in OUT.rglob('*.csv')}
    inputs.update({str(p.relative_to(ROOT)): file_sha256(p) for p in [OUT / 'replay.json', OUT / 'audit.json',
                  OUT / 'logs/release_audit.json', ROOT / 'reports/shared/audit_summary.csv',
                  ROOT / 'docs/地域文献检索记录.md', ROOT / 'docs/补充实验执行记录.md']})
    (OUT / 'report_manifest.json').write_text(json.dumps(dict(script_sha256=file_sha256(Path(__file__)),
        inputs=inputs, outputs=artifacts), indent=2) + '\n')
    print(path)


if __name__ == '__main__':
    main()

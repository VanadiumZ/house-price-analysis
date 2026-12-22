# house-price-analysis · Airbnb 房东规模、挂牌价与住客评分

同一城市里，经营多套房源的房东标价更低吗？公开评分也更高吗？本项目使用 Inside Airbnb 2026 年 9 月的四城快照，研究短租市场。价格指房源展示的每晚价格，无法推算住宅售价或含税费的实际订单金额。

**东京和曼谷的多房源组挂牌价较低。悉尼的价差取决于如何计权，伦敦的区间跨零。** 悉尼和伦敦的单房源组总体评分更高。这些都是横截面关联。

[实验与局限](docs/experiments.md) · [待办清单](TODO.md) · [成员 A 报告](reports/latex/member_A/report_A.pdf) · [成员 B 报告](reports/latex/member_B/report_B.pdf)

## 同事接手指南

**只读结果或复核表格时，直接打开下列文件即可，无需下载原始数据。** [公开资料目录](reports/evidence/) 约 4.6 MB，保留汇总数据、图表和运行记录。下表前三行使用主运行 `5756c6c846da46642f21`。

| 想核对的问题 | 从这里开始 |
|---|---|
| 样本如何从 179,679 条筛到 83,756 条？ | [样本流](reports/evidence/5756c6c846da46642f21/e0/sample_flow.csv) · [字段缺失](reports/evidence/5756c6c846da46642f21/e0/quality_report.csv) · [分组覆盖率](reports/evidence/5756c6c846da46642f21/e0/outcome_availability.csv) |
| 各城模型得出了什么结果？ | [共享摘要](reports/evidence/5756c6c846da46642f21/shared_report.md) · [A 中间报告](reports/evidence/5756c6c846da46642f21/member_A/report.md) · [B 中间报告](reports/evidence/5756c6c846da46642f21/member_B/report.md) · [跨城比较](reports/evidence/5756c6c846da46642f21/cross_city.csv) |
| 哪些估计失败了，如何复核？ | [63 项失败明细](reports/evidence/5756c6c846da46642f21/model_failures.json) · [运行配置和产物哈希](reports/evidence/5756c6c846da46642f21/run_manifest.json) · [原运行复算记录](reports/evidence/5756c6c846da46642f21/qa.json) |
| 换口径后结论是否稳定？ | [深度分析与图表](reports/shared/深度分析与图表.md) · [文献检索与方法复验](reports/shared/文献检索与方法复验.md) |

主运行下的 [曼谷](reports/evidence/5756c6c846da46642f21/bangkok/)、[伦敦](reports/evidence/5756c6c846da46642f21/london/)、[悉尼](reports/evidence/5756c6c846da46642f21/sydney/) 和 [东京](reports/evidence/5756c6c846da46642f21/tokyo/) 目录各有房源与房东占比、平衡诊断、分位数和情景表。深度分析引用[早期四城运行](reports/evidence/2203eec3bd339868a5d1/)，悉尼英文评论的代理标注仅供探索，仍需独立人工验证。

如需重跑，请先对照[四城来源清单和 SHA-256](reports/evidence/source_manifest.json) 核验本地快照，再按下文操作。主运行只建模房源数据，E0 审计也统计了评论覆盖。公开副本只含选定产物，运行清单记录的是完整本地目录。原始文件、逐条记录、私有样本键、标注与密钥均留在本地。参见[中间实验删减建议与依赖](docs/experiment-retention.md)。

## 四城结果

179,679 条房源中，83,756 条为最短入住要求 1–3 晚的整套房源。按同城可见房源数划分 S（1 套）、M（2–4 套）、P（至少 5 套）。该指标无法识别产权或公司身份，也无法确认具体日期可订。

| 城市与快照 | 主样本 | 有价模型房源 / 房东 | P 相对 S 的调整价差（95% 区间） |
|---|---:|---:|---:|
| 悉尼 09-16 · AUD | 12,257 | 11,113 / 5,018 | +6.24% [+1.71%, +10.98%] |
| 伦敦 09-17 · GBP | 45,799 | 32,256 / 14,871 | +0.31% [−2.02%, +2.69%] |
| 曼谷 09-22 · THB | 10,518 | 10,114 / 2,892 | −11.18% [−16.03%, −6.05%] |
| 东京 09-25 · JPY | 15,182 | 14,540 / 5,230 | −8.58% [−11.39%, −5.68%] |

按房源等权，分城拟合本币对数价格，控制片区和房屋特征，按房东聚类。表中为 [E3 主模型](reports/evidence/5756c6c846da46642f21/coefficients.csv) 的 X 规格，保留 M 组。改为房东等权后，悉尼价差变为 −0.44%（−3.49% 至 +2.71%）。

![四城挂牌价与评分在不同计权和样本规则下的比较](reports/shared/复审稳健性.png)

## 阅读与复核

- [全流程复审](reports/shared/全流程复审报告.md) 对照房东等权、剔除头部房东和共同样本。
- [补充实验](reports/shared/补充实验与地域案例报告.md) 给出重抽样区间、片区案例、评论冲突及未通过的模型。
- [研究计划](RESEARCH_PLAN.md)、[代码簿](docs/codebook.md) 和 [决策记录](docs/decisions.md) 说明研究口径及其变化。
- [TeX 构建说明](reports/latex/README.md) 提供源码包和排版步骤。历史报告中的部分运行链接依赖本地缓存，公开主表位于 [reports/evidence](reports/evidence/)。

## 安装和验证

```bash
uv sync --locked --extra dev --extra nlp
make test
make lint
uv run airbnbstudy --help
uv run airbnbstudy doctor
```

建议使用与 CI 一致的 Python 3.12。测试生成标有 synthetic 的临时夹具，CI 只使用这些夹具。

## 使用真实快照复现

根据 [来源登记](docs/source_register.md) 核对日期和 SHA-256。将官方 listings.csv.gz 和 reviews.csv.gz 放在 `data/raw/<city>/<snapshot_date>/`。如果已经获得明确下载授权，可针对清单中的城市和文件运行一次 `uv run airbnbstudy download --city london --kind listings --confirm`。命令验证 gzip/CSV 并记录行数、字节数和 SHA-256，已有源文件直接复用。

```bash
uv run airbnbstudy audit --all-core
uv run airbnbstudy select-cities
```

审查 `reports/shared/` 内的字段质量、筛选流、S/P 支持、分组覆盖与城市候选表。当前四城房源及评论的批准决策和原始文件哈希已记录于 [城市批准配置](config/approved_cities.yml)。直接复用缓存；不重新下载。新增城市或快照需先核实官方 URL、取得授权、审计并冻结哈希。

```bash
uv run airbnbstudy run
uv run airbnbstudy run --ml --choice --quantile
# 将 RUN_ID 替换为上一条命令输出的运行编号
uv run airbnbstudy qa --run-id RUN_ID --recompute
```

`run` 输出本次内容寻址目录 `reports/runs/<run-id>/`，包括 E0 表、U/L/X/O 系数与失败明细、平衡诊断、图以及共享和两份成员报告。使用 `--city` 可指定批准市场子集。私有 Parquet 和样本键保存在 `data/processed/<run-id>/`。重跑会校验来源与产物哈希。加 `--with-reviews` 需要所选城市已批准同快照评论；可与 `--city` 配合单独运行。

## 人工验证评论

E6 使用 `--with-reviews` 运行生成的私有表。密钥仅首次创建，后续复用。密钥随机生成并存放于忽略的私有目录，供准备和评估使用同一密钥。

```bash
python -c 'import secrets; from pathlib import Path; Path("data/interim/nlp-key").open("xb").write(secrets.token_bytes(32))'
uv run --extra nlp airbnbstudy nlp-prepare --run-id RUN_ID --city london --key-file data/interim/nlp-key
uv run --extra nlp airbnbstudy nlp-evaluate --run-id RUN_ID --city london --key-file data/interim/nlp-key \
  --labels data/interim/reconciled.csv --coder-a data/interim/coder_a.csv --coder-b data/interim/coder_b.csv
```

中间环节按 [标注指南](docs/nlp_label_guide.md) 完成双人标注与仲裁。验证后生成各主题指标和经验证主题的房源级占比对照。

## 来源与解释

来源为 Inside Airbnb 城市快照，CC BY 4.0。每个真实运行记录确切城市、日期、URL 和原始压缩文件名。原始数据、标注和个人数据只保存在本地忽略路径。挂牌价、公开评分和主题比例描述平台可观察信息，适用范围见研究计划和运行报告。 [Inside Airbnb 数据入口](https://insideairbnb.com/get-the-data/) · [数据使用政策](https://insideairbnb.com/data-policies/)

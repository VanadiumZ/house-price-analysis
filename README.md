# Airbnb 房东经营规模与住宿体验

用 Inside Airbnb 城市快照复现一项观察性比较。研究按平台可见房源数划分 S=1、M=2–4、P≥5；主样本为最短住宿规则兼容三晚的整套房源。挂牌价格以城市当地货币分析。

## 2026 年 9 月四城实证

本地已核验 179,679 条官方房源和 83,756 条短住主样本。悉尼为主城；其余三城使用同一模型口径。报告表明规模与挂牌价的关系因市场而异。悉尼与伦敦的五项核心评分均为 S 组较高。

- [成员 A 挂牌价、价值和沟通](reports/member_A/分析报告.md)
- [成员 B 清洁、入住、准确度和公开低分](reports/member_B/分析报告.md)
- [共享研究报告、数据与方法](reports/shared/研究报告.md)
- [双方深度分析与图表证据](reports/shared/深度分析与图表.md)
- [文献检索与方法复验](reports/shared/文献检索与方法复验.md)
- [悉尼评论文本分析，AI 辅助标注](reports/shared/悉尼评论文本分析.md)

- [中文执行记录](docs/执行记录.md)
- [城市选择与冻结](docs/city_selection.md)
- [代码簿](docs/codebook.md)
- [研究计划](Airbnb_Host_Research_Plan.md)
- [验收清单](Airbnb_CODEX_TASKS.md)

## 安装和验证

```bash
uv sync --locked --extra dev --extra nlp
make test
make lint
uv run airbnbstudy --help
uv run airbnbstudy doctor
```

推荐 Python 3.11 或 3.12。测试生成标有 synthetic 的临时夹具，CI 只使用这些夹具。

## 审计和运行

将官方 gzip 放在 `data/raw/<city>/<snapshot_date>/`。如果已经获得明确下载授权，可针对清单中的城市和文件运行一次 `uv run airbnbstudy download --city london --kind listings --confirm`。命令验证 gzip/CSV 并记录行数、字节数和 SHA-256，已有源文件直接复用。

```bash
uv run airbnbstudy audit --all-core
uv run airbnbstudy select-cities
```

审查 `reports/shared/` 内的字段质量、筛选流、S/P 支持、分组覆盖与城市候选表。当前运行的批准决策和原始文件哈希已经记录于 [城市批准配置](config/approved_cities.yml)。如确需评论，另行授权指定城市评论的下载，或取得本地评论文件后执行 `uv run --extra nlp airbnbstudy audit --city london --review-language`，再冻结评论哈希。

```bash
uv run airbnbstudy run
uv run airbnbstudy run --ml --choice --quantile
uv run airbnbstudy qa --run-id RUN_ID --recompute
```

`run` 输出本次内容寻址目录 `reports/runs/<run-id>/`，包括 E0 表、U/L/X/O 系数与失败明细、平衡诊断、图以及共享和两份成员报告。使用 `--city` 可指定批准市场子集。私有 Parquet 和样本键保存在 `data/processed/<run-id>/`。重跑会校验来源与产物哈希。加 `--with-reviews` 需要所选城市已批准同快照评论；可与 `--city` 配合单独运行。

## 人工验证评论

E6 使用 `--with-reviews` 运行生成的私有表。本地密码随机生成并存放于忽略的私有目录，供准备和评估使用同一密钥。

```bash
python -c 'import secrets; from pathlib import Path; Path("data/interim/nlp-key").write_bytes(secrets.token_bytes(32))'
uv run --extra nlp airbnbstudy nlp-prepare --run-id RUN_ID --city london --key-file data/interim/nlp-key
uv run --extra nlp airbnbstudy nlp-evaluate --run-id RUN_ID --city london --key-file data/interim/nlp-key \
  --labels data/interim/reconciled.csv --coder-a data/interim/coder_a.csv --coder-b data/interim/coder_b.csv
```

中间环节按 [标注指南](docs/nlp_label_guide.md) 完成双人标注与仲裁。验证后生成各主题指标和经验证主题的房源级占比对照。

## 来源与解释

来源为 Inside Airbnb 城市快照，CC BY 4.0。每个真实运行记录确切城市、日期、URL 和原始压缩文件名。原始数据、标注和个人数据只保存在本地忽略路径。挂牌价、公开评分和主题比例描述平台可观察信息，适用范围见研究计划和运行报告。 [Inside Airbnb 数据入口](https://insideairbnb.com/get-the-data/) · [数据使用政策](https://insideairbnb.com/data-policies/)

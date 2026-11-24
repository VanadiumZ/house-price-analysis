# Decision log / 方法更改记录

Every change from RESEARCH_PLAN.md must record: UTC timestamp, proposer, old definition, new definition, reason **before observing the target result where possible**, affected sample estimand, tests and affected outputs.

| Date | ID | Decision | Rationale | Affected outcomes | Approval |
|---|---|---|---|---|---|
| 2026-11-21 | D000 | Initial design S=1 / M=2-4 / P>=5, four-city E0, noncausal estimates | User proposal | All | Pending empirical audit |

## 执行阶段的细节

以下规则在没有观测任何正式系数或样本结果的情况下确定。正式启用前随 E0 一起审核。

| ID | 决定 | 原因及估计目标 | 验证和产出 |
|---|---|---|---|
| D001 | E0 对每个结果分别检查 S/P 支持、有效 N、房东数和覆盖率；在 YAML 显式冻结来源、配置和结果 | 各城及结果的可分析分母不同。E0 失败的结果只用于质量描述。 | `outcome_availability.csv`、双城合成测试 |
| D002 | 评分有效范围使用 1–5，夜数使用正整数；异常保留源列并审计 | 早期脚手架接受任意数值评分和非正最短夜数。修正后分析样本对应有效导出值。 | `quality_report.csv`、畸形夹具 |
| D003 | X 要求位置、产品、容量可用，其余物理变量使用样本中位数和缺失指示 | 允许保留结构字段较少的城市。估计是已观察主要物理条件的结局样本上的调整关联。 | U/L/X 模型逐行保留 N、筛选率和样本身份 |
| D004 | 每城市的五个核心 X 评分作为一族做 BH；未估出的预注册假设在校正时以 p=1 保留槽位 | 固定测试族的大小，以避免可估结果较少的城市得到宽松校正。 | `coefficients.csv` 中的 FDR 列 |
| D005 | 重叠加权先保留 S/P 精确层，再取层内共同倾向分数范围；对各结果复核 ESS 和平衡 | O 估计重叠总体。区间按房东聚类并将倾向权重视为固定；估计权重带来的额外变异不包括在内。 | E8 前后 SMD、保留层、分数、ESS 和失败说明 |
| D006 | E6 以 0.50 为 TF-IDF 分类阈值，英语规则基线优先用于通过验证的标签 | 推断限于具备经验证英文近窗评论的房源。主样本外或其它语言的体验仍未知。 | 人工标注指南、留出样本指标、模型门槛 |
| D007 | ML 划分使用可见 host_id 全局分组，迁移测试也剔除训练中出现的 ID | 比 city:host_id 更保守，避免同一可见账号跨城市泄漏。M2 描述同快照信息的增益。 | `ml_folds_private.parquet`、城市迁移和配对误差 |
| D008 | 城市定量运行与可选 E6 独立版本化。统计报告保存所有方向和失败行 | 真实回归依赖冻结 E0，文本依赖人工金标与双编码。 | 运行清单和 SHA-256、三份中文报告 |

| D009 | E0 后以两个规模组、八项结果的最低观察率选主城，四个通过门槛的城市均纳入 | 冻结前只查看 E0 可用性与样本量，悉尼的最低覆盖率在四城最高；各城 estimand 仍按同一城市内口径估计。 | `docs/city_selection.md` 与 `config/approved_cities.yml` |
| D010 | E8 倾向模型加入粗产品类型哑变量，保留原来的精确层和冻结门槛 | 初次实测四城权重诊断均因产品类型不平衡失败。粗产品类型是预定的物理协变量，原倾向模型遗漏该项。修复以平衡为依据，保留失败记录；未使用结局系数选择变量。 | `reports/shared/重叠诊断记录.md`、各城 `balance_post.csv` |
| D011 | 同一快照内重复出现的评论 ID 全部隔离；原始评论仍计入质量盘点 | 悉尼原始表 829,163 条中 27 个 ID 各有三条不同记录，关联无法唯一确立。隔离 81 条，不任择一条归属，不影响四城房源表和主样本。 | `audit_summary.csv`、Silver 评论表、跨块重复键测试 |
| D012 | E9 的非线性回归从 ExtraTrees 改为方案中列出的 HistGradientBoosting | 四城跨折和城市迁移的 ExtraTrees 任务在写出任何 ML 指标前终止（退出 143）。直方图树以原生类别分裂替代稀疏独热树；数值项在训练折内以中位数及缺失指示处理，保留全缺字段的固定空值口径。岭回归、结局、分折、特征与评估设计维持。 | `ml.py`、正式 E9 指标 |

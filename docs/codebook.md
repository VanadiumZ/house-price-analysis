# 代码簿

来源字段以 Inside Airbnb 对应快照的实际 E0 列清单为准。不同城市的字段存在性、原始空值率和解析异常记录于 `quality_report.csv`。

## 表和键

| 表 | 主键和粒度 | 文件位置 |
|---|---|---|
| 原始详细房源 | 单城市、快照、源 `id` | `data/raw/<city>/<date>/listings.csv.gz` |
| 原始详细评论 | 单城市、快照、源 `id`，每房源可有多条 | `data/raw/<city>/<date>/reviews.csv.gz` |
| Silver 房源 | `city, snapshot_date, listing_id` | `data/processed/<run>/<city>/silver_listings.parquet` |
| Silver 房东 | `city, snapshot_date, host_id` | 同目录 `silver_hosts.parquet` |
| Silver 评论 | `city, snapshot_date, review_id` | 同目录 `silver_reviews.parquet` |
| Gold 评论聚合 | `city, snapshot_date, listing_id` | 同目录 `gold_reviews_listing.parquet` |
| Gold 房源 | `city, snapshot_date, listing_id` | 同目录 `gold_listings_master.parquet` |

Parquet、标注表、样本键和个体倾向分数留在私有目录。发布目录使用汇总表，图表以同一模型表生成。Gold 评论聚合先按房源计数，再检查一对一连接与合并前后行数；冗余或空主键立即报错。

## 派生字段

| 字段 | 口径 |
|---|---|
| `listing_id`、`host_id`、`review_id` | 字符串，保留导出 ID 的精度。空房源或评论主键、重复主键触发错误。缺房东 ID 的房源留在描述分母。 |
| `host_scale` | `calculated_host_listings_count` 的正整数映射 S=1、M=2–4、P≥5。非法及缺失留作 unknown。同一房东出现在多个标签时保留逐房源标签，唯一房东份额将该房东列入 unknown。 |
| `price_raw`、`price_local` | 保留原标价。解析合法数字及分组分隔符，源字段货币符号是格式，货币取城市配置。零可解析但价格模型只用正值。 |
| `minimum_nights` | 正整数。审计依次记录全体、整套、夜数有效、最多三晚。该规则只使用基础最短夜数。 |
| `review_scores_*` | 严格数值，1–5 有效；缺失和越界单独审计。每个结局独立筛选，源值保存在 `*_raw`。 |
| `property_group` | 固定粗分组 serviced、hotel、apartment、house、guest、other。原类型保留。 |
| 容量、卧室、床位、卫浴 | 容量为正，其他数量允许零；卫浴缺失时尝试解析数量及明确 half-bath。 |
| `amenity_*` | 固定字典，JSON 数组优先、列表字面量备用。合法空列表表示无命中，无法解释的原字符串产生缺失与解析错误标志。自助入住只作服务过程属性。 |
| 过程变量 | 响应率百分数转比例，superhost 与 instant bookable 的 t/f 字段转 0/1。模型 X 和 E8 不使用过程变量。 |
| `recent`、`text_recent` | 评论日期满足 `(snapshot−365天, snapshot]`。非空评论计入文本流。有审核过的评论原料时，无匹配记录的房源计 0。完全没有评论原料时，相关字段保持缺失。 |
| `n_recent_reviews`、`n_recent_text` | 前者为近窗内评论数，后者为同期非空文本数。后续 E6 的处理还按房源去除重复文本并筛选验证语言，分母不同。 |

## 样本与统计输出

- `audit_summary.csv` 与 `sample_flow.csv` 提供逐城主样本和分组分母。`outcome_availability.csv` 的 `observed_N` 来自主样本，`support_N` 还要求可聚类房东及对应结果的共同支持。`stratum_overlap.csv` 提供片区、房型和产品类型细分。
- `U/L/X/O` 分别表示未调整、片区及产品调整、进一步调整物理条件、S/P 重叠加权。每个模型分母包含有效结果、已知规模及可聚类房东；L/X 还要求位置及产品，X 要求有效容量。其他物理字段按所用样本中位数填补，缺失指示进入设计矩阵。全缺失列变常数，舍去不可识别的控制列。
- `coefficients.csv` 每行包含城市、快照、口径、N 与房东簇，P/S 集群标准误和区间。存在 M 时同时报告相对 S 的对照。低分 GLM 以平均预测概率差为结果，分离或失败记录诊断并尝试聚类线性概率模型。价格系数用 `100 × expm1(β)` 展示。
- `sample_sha256` 根据排序后的模型样本键计算。私有 `model_samples_private.parquet` 可按该哈希找回样本。失败记录中的样本哈希标记模型尝试的筛选分母。
- `run_manifest.json` 记录来源、阶段文件、配置、代码、依赖、随机种子和产物 SHA-256。选择类结果只在同城同片区、同粗房型及同容量内比较。

**评论 ID 冲突审计。** Bronze 的源行数及字段盘点包括全部原始记录。任何在同一快照重复出现的评论 ID 全部隔离；Silver 的评论 ID 唯一。近窗计数使用可唯一归属的记录。审计分别报告 `reviews_quarantined_duplicate_ids`、`reviews_quarantined_duplicate_rows` 和 `reviews_usable_review_rows`。

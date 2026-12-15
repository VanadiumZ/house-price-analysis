# Airbnb 房东经营规模与住宿体验：可复现研究计划（Codex 执行版）

> **英文题目**：*Personalized Hospitality or Professional Service? Price, Quality, and Guest Experience across Airbnb Host Types*  
> **版本**：2026-11-21 / Plan v1.0；依据用户提供的《Airbnb 出境旅行住宿选择》17 页 proposal，辅以 2026-11-21 对官方数据入口、数据政策、研究文献、GitHub Repo 和 Codex 文档的公开核查。  
> **当前执行状态（2026-11-25 更新）**：已取得并审计四城房源及四城评论；补齐权重重估 bootstrap、遗漏混杂、跨城探索性文本、地域案例及 E11 开放程度敏感性。原方案保留作为研究协议；实际结果、来源质量问题和未完成人工/未来验证见 `reports/shared/补充实验与地域案例报告.md` 与 `docs/补充实验执行记录.md`。
> **决策原则**：先冻结研究问题和分析口径 → 数据审计决定可用研究样本 → 定量检验 → 文本验证 → 稳健性与跨城比较 → 双方分别报告。所有失败必须记录，不能用虚构数据、伪回归或占位图代替。

---

## 0. Executive summary 与不可违反的研究约束

**核心问题**：同一城市、相近片区、相同住宿类型和近似容量的 Airbnb 房源中，单房源经营者（`S`）与规模化经营者（`P`）的标价、总体评价、细分服务评分与可观察的负面评论有何差异？何种旅行需求下哪种类型更合适？这些发现能否跨城市保持？

**竞争观点**：

- **成员 A（个人化/性价比）**：单房源经营者可能有更好的沟通、当地帮助与更高的价值评分；规模化可能推高标价、降低人情味。
- **成员 B（流程标准化/可靠性）**：规模化经营者可能在清洁度、入住便利、描述准确度和体验一致性上占优，减少公开评价中可观察的服务失误。
- **共同可证伪结论**：规模化在某些维度有优势、单房源在另一些维度有优势；或者同类房源调整后差异接近于零；或者不同城市方向相反。双方必须共享一套标签、样本和审计事实，不能各自筛选有利样本。

**本研究的 estimand（估计目标）**：在可比房源（common support）上，**具有相似可观测房源特征条件下**，P 相对 S 的观测结果差异，及其 95% 置信区间；对 M（2–4 套）另行报告。该统计差异**不自动代表经营规模的因果效应**。

**不可夸大的事项**：`calculated_host_listings_count` 是平台可见房源数代理，不等于真实产权主体、工商法人或“连锁公寓”身份；`price` 是平台导出展示标价，不是实际三晚订单总价；评分和评论只来自公开反馈，不能推出真实事故率、取消率、真实入住/成交率和实际营收；日历不可售≠已订出。无订单级数据，不进行真实客户选择效用估计。

**交付定义**：一套可从固定源文件再现的 ETL + 分析流水线，成员 A/B 两份独立报告，共享 E0/E1/E2/E8/E10 证据，研究质量报告、回归表、匹配平衡图、NLP 人工验证报告、最终展示图和方法局限表。

## 1. 研究问题、理论机制、假设与分析单元

### 1.1 研究问题 Q1—Q12

| 类别 | 编号 | 检验内容 | 主要输出 |
|---|---|---|---|
| 市场结构 | Q1 | 各城 S/M/P 房东份额与房源份额有何不同 | 市场结构图（分母区分） |
| 可比性 | Q2 | S 与 P 的片区、房型、容量、设施构成是否不同 | Balance plot / SMD |
| 价格 | Q3 | 相似房源中 P 标价是否高于 S | 对数价格回归 / 溢价区间 |
| 总体质量 | Q4 | 经调整后的总体评分是否不同 | 评分回归和选择性审计 |
| A 机制 | Q5 | S 是否在沟通、价值、当地帮助上占优 | 评分维度 + 正向文本主题 |
| B 机制 | Q6 | P 是否在清洁、入住、准确度上占优 | 评分维度 + 负面主题 |
| 过程变量 | Q7 | 即时预订、响应率、超级房东状态与差异有何关联 | 分层机制描述（非因果中介结论） |
| 评论内容 | Q8 | 清洁、沟通、噪音、钥匙、额外收费等抱怨是否不同 | 人工验证后的主题频率 |
| 体验尾部 | Q9 | 公开低分房源/高负面评论占比是否不同 | 低评分概率差和分布 |
| 异质性 | Q10 | 价差和质量差是否随预算、住房类型、片区改变 | 交互项/分层结果 |
| 跨城市 | Q11 | 英国、澳大利亚、泰国、日本的方向与幅度是否一致 | 城市森林图与样本条件表 |
| 旅客情景 | Q12 | 预算优先、沟通优先、卫生优先时选择如何变化 | 条件性 Pareto/情景卡 |

### 1.2 提前锁定的主要假设

- **H-A1**：相同可观察房屋条件下，S 的 `review_scores_communication` 与 `review_scores_value` 高于 P；A 为主要检验两个维度。
- **H-A2**：P 的展示标价更高；这是竞争假设而非先验事实，亦可能因规模经济而反转。
- **H-B1**：P 的 `review_scores_cleanliness`、`review_scores_checkin`、`review_scores_accuracy` 较高；B 为主要检验三个维度。
- **H-B2**：P 的**可观察公开评论**中，清洁与入住相关的抱怨占比及低分尾部较低；相反方向也应认真报告。
- **H-C1**：控制住房组成和精细位置后，原始组间差异绝对值可能缩小。
- **H-C2**：城市与市场子类型之间存在异质性，不能预设某组全球通胜。

统计假设以双侧检验为主，报告估计值、置信区间、有效样本量和经济意义，不能仅按 `p<0.05` 决策。核心评分指标族实施 Benjamini–Hochberg FDR；探索性结果单列。

### 1.3 分析单位与抽样框

1. **主单位**：一个 `(city, snapshot_date, listing_id)` 的房源。`host_id` 在城市内建立簇 ID `city:host_id`，用于标准误、划分训练/测试集、抽样和 bootstrap。
2. **房东**：在同城的 `host_id` 去重后计数；绝不能把“房源占比”写为“房东占比”。全平台同时经营多个城市的房东可能导致相关性，但四城资料不足以确认共同主体；跨城去重仅做记录与敏感性。
3. **评论**：一条 `(city, snapshot_date, listing_id, review_id)` 评论；同一条评论只在分析中的*一张*快照出现，主横截面每城唯一日期。按评论日期限制过去 365 天，评论窗口终点按城市快照日期，不按执行机器的今天。
4. **日历**：每房源每天一行；可选、不进入基线。把评论、日历先聚合至 listing 粒度，才并入房源主表；合并前后必须验证行数与唯一性。

## 2. 官方数据源与获取 SOP

### 2.1 真实下载入口（2026-11-21 官方页面已核对）

| 城市 | 快照 | `listings.csv.gz` | `reviews.csv.gz` | 优先级 |
|---|---|---|---|---|
| London | 2026-09-17 | [详细房源](https://data.insideairbnb.com/united-kingdom/england/london/2026-09-17/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/united-kingdom/england/london/2026-09-17/data/reviews.csv.gz) | P0 |
| Sydney | 2026-09-16 | [详细房源](https://data.insideairbnb.com/australia/nsw/sydney/2026-09-16/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/australia/nsw/sydney/2026-09-16/data/reviews.csv.gz) | P1 |
| Bangkok | 2026-09-22 | [详细房源](https://data.insideairbnb.com/thailand/central-thailand/bangkok/2026-09-22/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/thailand/central-thailand/bangkok/2026-09-22/data/reviews.csv.gz) | P1 |
| Tokyo | 2026-09-25 | [详细房源](https://data.insideairbnb.com/japan/kant%C5%8D/tokyo/2026-09-25/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/japan/kant%C5%8D/tokyo/2026-09-25/data/reviews.csv.gz) | P1 |
| Paris（备用） | 2026-09-16 | [详细房源](https://data.insideairbnb.com/france/ile-de-france/paris/2026-09-16/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/france/ile-de-france/paris/2026-09-16/data/reviews.csv.gz) | P2 |
| Taipei（备用） | 2026-09-28 | [详细房源](https://data.insideairbnb.com/taiwan/northern-taiwan/taipei/2026-09-28/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/taiwan/northern-taiwan/taipei/2026-09-28/data/reviews.csv.gz) | P2 |
| Los Angeles（备用） | 2026-09-14 | [详细房源](https://data.insideairbnb.com/united-states/ca/los-angeles/2026-09-14/data/listings.csv.gz) | [详细评论](https://data.insideairbnb.com/united-states/ca/los-angeles/2026-09-14/data/reviews.csv.gz) | P2 |

这些是**官方网页所指向的静态文件 URL**；尚未完成实际传输、CSV 解码与内容质量审计。官方下载页面也提供 `listings.csv`（摘要版），以及可选的 `calendar.csv.gz`、`neighbourhoods.csv`、`neighbourhoods.geojson`，需要时从**同一快照**下载；不得把摘要版当作详细房源数据使用。完整网页：<https://insideairbnb.com/get-the-data/>。

**官方定义和政策**：

- [Inside Airbnb Data Dictionary 4.3](https://docs.google.com/spreadsheets/d/1iWCNJcSutYqpULSQHlNyGInUvHg2BoUGoNRIGa6Szc4/edit)：字段定义；2026 实际字段以 E0 为准。
- [Data Assumptions](https://insideairbnb.com/data-assumptions/)：地理点经过模糊；日历不可售≠已预订；评论/入住建模需要未经验证的外部假设。
- [Data Policies](https://insideairbnb.com/data-policies/)：仅下载所需、下载一次后离线重用、避免抓取网页、尊重 CC BY 4.0 和署名要求；不在公共 Repo 中重发布整份源数据。
- [Data request](https://insideairbnb.com/get-the-data/)：如需更久以前的历史快照，向官方申请，不假设免费多年面板已经可用。

### 2.2 数据下载和完整性控制（命令层）

使用 `config/cities.yml` 作为**唯一来源登记表**。`download` 任务必须：① 只从 manifest 中列出的官方 URL 获取；② 文件已经存在且通过 gzip/CSV 初步验证则跳过；③ 在 `.part` 文件下载后原子重命名；④ 记录文件 SHA-256、字节数、URL、快照、UTC 下载时间、内容格式、许可证与首次行数；⑤ 不自动重下载错误文件，不覆盖有差异的本地源文件；⑥ 发生 403/404/速率限制时停止并记录，不绕过访问限制。

原始文件布局：`data/raw/{city}/{snapshot_date}/listings.csv.gz` 与 `reviews.csv.gz`；其他输入同目录。四城合并前检查 schema，定义**城市别名**、原生货币（GBP/AUD/THB/JPY），不进行隐式 USD 化。

### 2.3 数据字段字典（优先审计）

| 主题 | 关键字段 | 派生变量 | 主要警告 |
|---|---|---|---|
| 主键 | `id`, `host_id`, `last_scraped` | `listing_key`, `host_key` | `id` 与 `host_id` 不同含义；键强制字符串 |
| 规模 | `calculated_host_listings_count`, `host_total_listings_count` | S/M/P、`log1p(host_count)` | 数量为代理；不可据此称企业法人 |
| 产品 | `room_type`, `property_type` | 整套/独立房间；服务式公寓旗标 | Hotel room 必须单列/排除 |
| 容量 | `accommodates`, `bedrooms`, `beds`, `bathrooms_text` | 容量段、卧室、卫生间 | `bathrooms` 可能为空；不要从缺失值推断 0 |
| 设施 | `amenities` | 设施数量与预定设施二元指标 | JSON-like 文本，需要稳健解析 |
| 空间 | `neighbourhood_cleansed`, `latitude`, `longitude` | 片区 FE、区域内邻近匹配 | 平台坐标可有约 150 米模糊，不能指认建筑门牌 |
| 价格 | `price` | `price_local`, `log_price` | 导出 `$` 可为技术符号，本地币；无订单费/税费 |
| 综合反馈 | `review_scores_rating`, `number_of_reviews` | 低评分指标与可观测评分标记 | 无评分不能当 0；评论数非入住量 |
| 分维反馈 | `review_scores_value`, `_communication`, `_cleanliness`, `_checkin`, `_accuracy`, `_location` | 服务维度 | 多指标校正，分母逐项记录 |
| 响应/信誉 | `instant_bookable`, `host_response_rate`, `host_response_time`, `host_is_superhost` | 机制/过程变量 | 可能处于“房东规模 → 服务过程 → 评价”路径上 |
| 三晚规则 | `minimum_nights` | `short_stay_eligible_proxy` | 仅基础规则兼容；不保证具体日期可订 |
| 评论 | `listing_id`, `id`, `date`, `comments`, `reviewer_id` | 文本主题和负面比例 | 评论表没有单条评论星级；只输出匿名汇总 |
| 可选日历 | `listing_id`, `date`, `available`, `price` | 开放日数、价格可用性 | 不可售包含房东主动封房；不推算入住率 |

**数据类型规范**：`id`/`host_id`/`review_id` 当字符串；`price` 保留 `price_raw` 原文并解析数字，像 `1,299.00`、`£100.00`、`$120.00` 应可处理；解析失败保留缺失原因。百分率字段将 `"96%"` 转 0.96 而非 96；`t/f` 和 `True/False` 统一。缺失、非法、超范围分别记账，不能一概填充。

### 2.4 E0 审计与城市进入条件

必须先输出城市×字段**是否存在**、类型、缺失率、零值/异常值率、样本流、S/M/P 分布、有效价格与评分覆盖、过去 365 日的评论非空量、各组有效 host 簇数。先全房源审计，再主旅游样本审计，再共同支持审计。

**建议的预置工程阈值（是本研究自定的可行性门槛，不是官方标准）**：作为某一结果变量的主分析城市，S/P 各至少 100 个有效房源、各至少 30 个不同房东，缺失结果变量组别覆盖率分别至少 25%，分层后两类房源均有有效重叠。匹配/加权后各组有效样本量（ESS）尽量 ≥80，主要协变量的绝对标准化均值差（SMD）争取低于 0.10。低于门槛时仍可**报告描述统计**，不能强行产出看似精确的回归结论；必须根据样本量、标准误和可比性作实际判断。文本分析另设最小人工有效标注与正负样本门槛。

**不可提前宣布 London 必定为最终主城**；先完成四城 E0，小结中明确主城、次城和备选城取舍及理由。

## 3. 样本冻结（Analysis Protocol）

### 3.1 主样本

- 主要旅游问题：`room_type == 'Entire home/apt'`，`minimum_nights <= 3` 且该条件非缺失；这是**基础规则兼容三晚**的代理筛选，不意味着已核实日历可订。
- `property_type` 含 Hotel/Serviced apartment 等按照 E0 审计构造标记；主回归预置排除 Hotel room，服务式公寓分别执行**保留**和**排除**敏感性，而不任意隐性删除。
- S=`calculated_host_listings_count == 1`；M=`2...4`；P=`>=5`。字段缺失、零、非整数 → `host_scale = unknown`，不随意转成 S。
- 房价模型仅在 `price_local > 0` 且解析成功的样本估计；评分模型仅在该结果评分非空的样本估计；文本仅在近 365 天有有效评论的样本估计。**各模型的真实 N 可不同，必须随表输出**。
- 跨城市分析统一过滤逻辑，但城市等级/地理/法律差异写入解释，并先跑城市内模型再横向并列。

### 3.2 锁定的稳健性网格

| 维度 | 主设定 | 稳健性 |
|---|---|---|
| 规模阈值 | S=1，M=2–4，P≥5 | P≥2、3、10；连续 `log(1+count)`，明确基准组 |
| 产品 | Entire home/apt | Private room 独立样本；排除酒店与服务式公寓 |
| 夜数 | `minimum_nights<=3` | ≤7；无夜数限制（分开解读） |
| 位置 | 片区 FE | 城市内粗精度地理邻近 + 片区匹配 |
| 价差 | 正的标价，取自然对数 | 1%/99% 截尾或缩尾；分位数回归 |
| 评分 | 有效评分 | 评论数≥5、≥10；模型前报告观测与缺失 |
| 评论 | 近 365 日，英语先行 | 180 日；多语言（验证通过后） |
| 比较 | 回归调整 | 精确分层、overlap weighting / 最近邻 |
| 误差 | host-level cluster SE | host-level cluster bootstrap；小簇慎用渐近置信区间 |

### 3.3 需要提前记录的选择偏差

1. **价格缺失选择**：按 S/M/P、城市、片区、房型报告 `Pr(price observed)`；不要把有价房源结论自动外推全体房源。
2. **评分缺失选择**：评分来自有过评价的房源及其住客；首次上市、低交易率、短期下架可能不进入样本。额外比较**有无评分**的组构成。
3. **评论选择/语言选择**：提出评论的人、使用英语的人不能代表全体旅客。英语样本分析必须附语言分布表。
4. **平台观察窗口**：快照中的累计评分和最近 12 月评论不是同一个时间窗口；E4 与 E6 的比较应标注时间差，不能自称“同时期一一对应”。
5. **专业经营者识别误差**：同一主体可能使用多个 host_id；不同产权房源可能共用管理账户。对房东简介抽样做匿名人工复核，只能报告代理指标可能的误分类方向。

## 4. 数据工程与表结构（按优先次序）

### 4.1 四层数据架构

```text
Official gzip snapshots
   ↓  ingest + provenance + SHA256 + schema probe
Bronze: raw file register (immutable files in data/raw)
   ↓  parse + type cast + explicit missingness + validators
Silver: listings_clean.parquet / reviews_clean.parquet (city/snapshot partitions)
   ↓  host labels + sample flags + review aggregates (1 row / listing)
Gold: listings_master.parquet + reviews_features.parquet + model_samples
   ↓  E1–E10 econometric/NLP/ML pipelines
Reports: audit CSV/JSON, model tables, PNG/SVG, narrative, run manifest
```

DuckDB + Parquet 为核心（或 pandas / PyArrow / Polars 按可读性选型）；约百万级评论用 SQL/chunks 处理，不要求把全部原始评论一次加载内存。一个阶段失败不得留下名为“成功”的部分结果；输出写临时路径后原子提交。

### 4.2 逻辑表和约束

| 表名 | 主键 | 行粒度 | 检验 |
|---|---|---|---|
| `bronze_source_manifest` | city,date,file | 源文件 | SHA256、来源、大小、下载状态 |
| `silver_listings` | city,date,listing_id | 1 行/房源 | 非空 ID、唯一、主键有效 |
| `silver_reviews` | city,date,review_id | 1 行/原始评论 | 重复 review_id 审计；date≤snapshot |
| `silver_hosts` | city,date,host_id | 1 行/房东 | 多房源 host 分类口径一致 |
| `gold_reviews_listing` | city,date,listing_id | 1 行/房源 | 近 12 月评论数、负面主题数/率 |
| `gold_listings_master` | city,date,listing_id | 1 行/房源 | merge 后行数不变，关系 `many_to_one` |
| `analysis_price` 等 | city,date,listing_id | 每结果 1 行/有效房源 | 每层过滤计数、样本 ID 清单/hash |

**关键禁止事项**：绝不能直接将 `listings` left join `reviews` 再 left join `calendar` 并把结果当作房源表；会出现评论数×日历行数的笛卡尔爆炸。所有 joins 先聚合并使用 `validate='one_to_one'` 等断言；异常时停止。

### 4.3 清洗政策

- 价格 `price_raw` 与 `price_local` 双列留存；解析函数单测包括 `$1,250.00`/`£120.00`/空值/`0`/`-50`/异常字符串。货币通过城市元数据确定；**不跨国比较原币数值**。
- 房屋设施：`amenities` 尝试 `json.loads`、合理 fallback、解析失败打 `amenities_parse_error`；预定 8–12 种具体设施，避免把所有设施数等同于质量。
- `bathrooms_text` 的 Half-bath、Shared bath 等信息可能影响解释，保留原值与解析值；不确定则缺失。
- `review_scores_*` 不在清洗中强制填 0；评分外取值需审计而不是删行后不记录。不同字段单位依实际快照核对。
- `min_nights` 缺失不当作 0；`host_total_listings_count` 只能用于校验或另建敏感性分类，不能偷偷替换主口径。
- `neighbourhood_cleansed` 空值编码为单独 `Unknown` 只供描述，不可把 Unknown 不加审查地作为正常空间比较单元。
- 文本保留语言代码、文字长度、处理状态、推断模型版本；不要在公开表中暴露姓名、个人主页或逐条原评论。
- 所有产出包含 `source_snapshot`, `git_commit`（若可得）, `code_version`, `config_sha256`, `random_seed`。

## 5. 计量研究方法：从可比性到条件关联

### 5.1 核心回归 E3/E4

在每个城市分别估计：

\[
Y_{ic}=\alpha+\beta_P\mathbb 1(P_i)+\beta_M\mathbb 1(M_i)+\gamma'X_i+\delta_{n(i)}+\varepsilon_i,
\]

其中 $X$ 的主集合包括容量、卧室数、卫生间/床位（质量允许时）、预定设施类别与 `property_type` 的粗类别，片区固定效应 $\delta_{n(i)}$ 约束位置。跨城合并以城市×片区 FE，不能共享重名片区 FE。一个城市的样本量大不应让跨城汇总掩盖其他城市异质性。

**四层模型呈现**：

1. `U`：组间原始差异（无 X），先给出观测事实。
2. `L`：片区 FE + `property_type`（或房型）固定效应。
3. `X`：在 L 基础上加入物理条件和设施；**主模型**。
4. `O`：E8 共同支持样本/重加权调整；解释为 overlap population 差异。

**SE**：按 `city:host_id` 聚类；单城即 `host_id`。给出房东簇数；簇数很少时限制推断、报告 bootstrap 或不做显著性判断。不要使用把每条评论当独立观测的普通 OLS SE。

**价格**：$Y=\log(price_{local})$，展示百分比差 $100(\exp(\hat\beta_P)-1)\%$，对应区间通过同一变换得到；这是对数条件均值的组间差异解释，不能未经额外假设直接称为原币平均标价涨幅。价格分位数回归为敏感性，不强行声称与 OLS 系数是同一 estimand。

**评分**：总体、value、communication、cleanliness、checkin、accuracy 分别回归；辅以 location 作为非核心维度。报告每维 N、缺失比例、分布和上限堆积。结果用同一固定效应与协变量核心集合；**绝不以总体评分作细分评分回归的前定控制**。

**机制变量**：`host_response_rate`, `host_is_superhost`, `instant_bookable` 可用于专门的过程性差异分析；它们可能受经营规模影响，不能为了“控制充分”机械加入主回归，从而截断感兴趣机制。仅在补充模型里标明“条件化于可能中介”且不赋予因果解释。

### 5.2 E5 低分尾部与一致性

预置低评分阈值 $t\in\{4.5,4.7,4.8\}$，定义 $L_i(t)=1\{review\_scores\_rating_i<t\}$，阈值全部报告，不能查看结果后选唯一最显著阈值。`Logit` 或 Binomial GLM + FE（数值稳定性优先），并用平均边际概率差（percentage points）展示，不仅仅报告 odds ratio。若完美分离、FE 稀疏则回退 LPM + cluster SE 并记录。特别报告各组评分观察率、评论量分布和 n≥5/10 的敏感性。

“服务一致性”仅指评分分布离散、残差离散、低分和**公开反馈**负面占比；并非安全性或事故率。可以报告按组条件残差绝对偏差的分布，但要标记探索性。

### 5.3 E8 匹配与共同支持（强制）

**匹配人群**只对 S vs P，M 不混入处理或对照。首选精确分层 `city × neighbourhood × room_type`，再对容量、卧室、卫浴、主要设施做倾向评分重叠加权或距离匹配。跨城市不可匹配。发生小层缺失对照类型时剔除该层并列出丢失样本。

倾向分数 $e(X_i)=\Pr(P_i=1\mid X_i)$，使用基本房屋物理属性和位置，使用训练/拟合稳定的模型；在被保留的共同支持区域，对 P 赋权 $1-e(X)$、对 S 赋权 $e(X)$（overlap weights），在各组规范化用于结果对比。报告 $e(X)$ 分布、极端概率比例、两组 ESS 与加权后 SMD。若采用最近邻匹配，记录是否放回、caliper、平衡情况以及被舍弃比例。

**统计限制**：重加权可能改变 estimand 为 overlap population；不应和全样本 OLS 无条件拼成一个“单一平均因果效应”。结果不满意时先报告比较失败，不能多次调整直到估计显著。标准误可使用房东簇 bootstrap，重抽时重新估计倾向分数，并说明计算成本。不能声称已处理未观测的产品装修/住客结构等差异。

### 5.4 E10 跨城市与 E7 旅游决策

每城市固定相同模型和房东定义，输出 `β_P(c)` + CI + N + 有效簇数 + 评分/价格缺失；画 city forest plot。条件允许才合并 $P\times city$ 交互模型；若城市研究数量少，不进行冒充精确的文化或制度解释。`log(price)` 城市内可比较相对价格差，英镑/澳元/泰铢/日元不能取算术平均；等级评分需核对同一量纲。

选择情景按同城、同片区、同住房类型、相近容量构造备选集合。输出 **Pareto 条件占优**：在可比候选中“标价不高且相关评分不低”才可称某房源在**观察维度**占优。预算优先/清洁优先/沟通优先用显式权重做情景分析，并报告权重敏感性；无消费者偏好调查，不能称为真实效用最优或预订推荐算法的真值。

## 6. NLP 研究：从评论到可验证的具体体验

### 6.1 观测单位和标签

`reviews.csv.gz` 过去 365 日完整非空评论为输入，先连接房源 `host_scale`；输出评论级**多标签**结果并汇总至房源级。每评论可同时赞美清洁和抱怨噪音；单条评论没有公开逐条星级。

**正向主题 A**：`warmth_hospitality`（热情欢迎）、`personal_communication`（主动沟通）、`local_tips`（当地建议）、`flexible_help`（灵活帮助）、`positive_value`（高性价比）。

**负向主题 A/B**：`poor_communication`、`dirty_room`、`checkin_access_problem`、`noise`、`unexpected_fees`、`listing_inaccurate`、`maintenance_issue`、`impersonal_service`。

**标签规则**：`mentions_cleanliness` 与 `negative_cleanliness` 必须分开，出现“very clean”不能被错误标成清洁投诉；“not noisy”“no trouble checking in”中的否定必须正确处理；中文/英文/日文等需明确语言。精细主题模型不得仅靠“keyword 出现”推断抱怨。

### 6.2 分级 NLP pipeline

- **T0 语言与审核**：去 HTML/空白/重复评论，检测语言，核查语言分布、长度、城市与房东类型构成。优先伦敦+悉尼的英语评论；亚洲城市先运行结构化分析。
- **T1 情感基线**：VADER（英语）作为可解释低算力基线；需要时与 `distilbert-base-uncased-finetuned-sst-2-english` 的评论级正负情感分类作对照。情绪分数与主题抱怨是两个不同变量。
- **T2 主题**：先编写高 precision 的规则词典 + 否定上下文，再用 TF-IDF + Logistic Regression/Linear SVM 的多标签分类；必要时尝试 sentence-transformers/多语 Transformer。**先人工标签，再评估泛化**，不用无验证的 LLM 自动标签当作真实标签。
- **T3 人工标注**：从 S/P 两组、正负情绪和评论长度各层抽样，建议每组 150–200 条；至少一部分双人独立标注，仲裁分歧。文档记录标注指南、阳性/阴性范例、Cohen κ 或一致率。训练/验证划分按房东或房源分组，不能同一房东评论跨 train/test。报告各标签 precision/recall/F1 与**实际阳性数量**；稀有标签若阳性不足不推出定量差异。
- **T4 规模化抽取与汇总**：批量预测，保存模型 ID、版本、阈值、语言和人工校准结果；每房源按主题求 `n_negative_topic / n_classified_reviews`，并保存分母。另设 `any_negative_topic` 等结果；分母非常小时报告不稳定性。
- **T5 计量检验**：按房源级负面占比回归/二元 GLM 或基于评论级有聚类的模型；控制城市、片区、房型、评论长度/语言/日期等，报告在不同文本审计样本下的敏感性。

**避免两个严重假阳性**：① 大房东有更多房源/评论，不能直接拿其评论**数量**证明体验差；比较比例并处理组内相关。② `review_scores_rating` 是累计房源聚合值，近一年的评论情感来自另一个时间窗；两者可用于互相验证趋势，不能伪造逐评论标签。

**成本与数据伦理**：默认 CPU 基线；Transformer/GPU 仅在人工验证表明明显改善且预算/资源允许时执行；对外只展示匿名、人工改写的代表性评论，不上传带姓名/ID 的原始评论到共享 Repo 或第三方 API。

## 7. ML 辅助分析（加分但非主识别）

**任务**：预测有评分房源的 `review_scores_value`、`review_scores_rating`，或低分标签；解释哪些可观察属性有辅助预测力。模型**不能**通过 SHAP 直接估计经营规模因果影响。

| 模型 | 特征 | 研究含义 |
|---|---|---|
| M0 | 城市、片区、房型、容量、设施 | 基线住房可观察特征 |
| M1 | M0 + host scale/size | 房东规模是否提高样本外预测性能 |
| M2 | M1 + response/superhost/文本统计 | 在加入可能中介/同源结果后的描述性附加信息 |

Baseline：线性回归/Logistic；非线性：HistGradientBoosting/LightGBM（二选一，模型较复杂时不强求）。按 `city:host_id` 进行 GroupKFold，保证房东簇不跨训练和测试，固定 seed；另做 London→Sydney 等城市外检验。回归 RMSE、MAE；分类 PR-AUC、ROC-AUC、Brier、校准曲线；对比相同 folds、相同有效样本下 M0/M1/M2 的增益和置信区间。

**重要**：如果 M2 的文本信息来自用于生成当前评分的同源评论，则 M2 是同一时点的**描述性模型**，不宣称真实入住前预测。若需严格的未来预测任务，必须有分时点训练/标签，作为可选额外研究设计。即便 M1 几乎没有增益，也要如实报告。

## 8. E0—E11 实验执行矩阵（分阶段，不得跳步）

| ID | Owner | 输入→核心方法 | 必需产出 | 完成门槛 |
|---|---|---|---|---|
| E0 | Shared | 官方文件下载、schema、样本质量、城市选择 | `quality_report.csv`, `city_selection.md`, `source_manifest.json` | SHA / 键/缺失/分母审计通过 |
| E1 | Shared | 经营者分组，房东/房源双分母 | 三组比例、长尾图 | 每城 S/M/P 总数与比例闭合 |
| E2 | Shared | 住房异质性、SMD、共同支持 | `balance_pre.csv`, Balance plot | 按房型/片区报告可比性 |
| E3 | A | log 标价，分层 OLS，聚类 SE | 价格森林图、分位数敏感性 | 价格缺失报告 + 4 层模型 |
| E4 | A+B | 整体/六维评分独立回归 | 评分森林图、结果矩阵 | 分母+选择性+FDR |
| E5 | B | 低评分 GLM、阈值网格、评论尾部 | 概率差、尾部分布 | 阈值全报告；不冒充事故率 |
| E6 | A+B | 评论语言、情绪、人工主题标签、模型验证 | `nlp_eval.json`, 主题图 | 人工验证成功；否则仅探索 |
| E7 | Shared | 同类房源价格—体验权衡、Pareto | 情景卡/支配分析 | 权重和限制公开 |
| E8 | Shared | 分层匹配 / overlap weights | `balance_post.csv`, 稳健性表 | ESS 与 SMD、丢失样本审计 |
| E9 | Shared | ML M0/M1/M2、GroupKFold | 性能对比、解释图 | 组间泄漏检查、相同 folds |
| E10 | Shared | 城市内系数与交互 | 城市森林图、城市选择表 | 至少两城有效；不跨货币裸比较 |
| E11 | Optional | 复数快照/日历补充 | 多期或开放程度敏感性 | 不推断营收/真实入住 |

**最小完整版本 MVP**：E0–E5 + E8 + E10（至少两城）。**优秀课程版本**：在 MVP 基础上 E6（有效 NLP）+ E9（一种非线性可解释模型）。**可放弃**：E7 复杂权重选择、E11 日历/多期。

### 8.1 主模型的验收细节

每个回归/匹配产出至少包括 `experiment_id`, `outcome`, `city`, `snapshot_date`, `sample_rule_id`, `host_group_rule_id`, `covariate_spec`, `N_listings`, `N_hosts`, `N_S`, `N_M`, `N_P`, `coef_P`, `se_P`, `ci_low`, `ci_high`, `p_value`, `fdr_q_value`（有适用族时）、`method`, `software_version`, `run_id`。若模型失败，将 `status=failed` 和完整错误写 JSON/日志，不能产出全零假结果。禁止将 sklearn 普通预测系数包装成有聚类 SE 的因果回归。

### 8.2 推荐的核心图表（10 张）

`F01` 城市×样本与日期；`F02` 缺失矩阵；`F03` host vs listing 份额；`F04` 匹配前后平衡；`F05` 标价溢价城市森林图；`F06` 五项核心评分的系数图；`F07` 低评分概率差；`F08` 负面评论主题对比（标注置信区间）；`F09` 回归 vs 匹配稳健性；`F10` 价格与品质联合象限。图上标注 N、统计口径、来源“Inside Airbnb, city, Sep 2026”，并让同一指标跨图颜色/单位一致。不能用没有数据支持的显著性星号、柱形占位值。

## 9. Repo 工程架构与多 Agent 协作

### 9.1 推荐目录

```text
airbnb-host-comparison/
├── README.md                      # 项目入口、数据许可和一键命令
├── RESEARCH_PLAN.md              # 本文完整研究协议；变更记版本
├── CODEX_TASKS.md                 # 可逐项执行任务 + 验收标准
├── AGENTS.md                      # 全 Repo 永久约束，不塞大段研究报告
├── pyproject.toml                 # Python 依赖、ruff、pytest
├── uv.lock                        # Codex 首次 uv lock 后提交（模板不会伪造）
├── Makefile                       # setup/audit/test/format/analysis 命令
├── .gitignore                     # 数据、模型缓存、隐私评论不提交
├── .github/workflows/ci.yml      # 无真实数据的 synthetic smoke/test
├── .agents/skills/
│   ├── insideairbnb-ingest/SKILL.md
│   ├── data-quality-gate/SKILL.md
│   ├── econometric-review/SKILL.md
│   ├── review-nlp-eval/SKILL.md
│   └── reproduce-report/SKILL.md
├── config/
│   ├── cities.yml                 # 官方链接/快照/货币
│   └── analysis.yml               # 研究样本/阈值/随机种子
├── data/
│   ├── raw/                       # 不可变原始 gzip，gitignored
│   ├── interim/                   # 清洗中间表，gitignored
│   ├── processed/                 # Parquet/模型样本，gitignored
│   └── external/                  # 可选公开边界/登记信息
├── src/airbnbstudy/
│   ├── __init__.py
│   ├── cli.py                      # 下载/审计 CLI，后续拓展
│   ├── ingest.py, audit.py
│   ├── host_labels.py, prices.py
│   ├── transform.py, sample.py
│   ├── descriptive.py, econometrics.py, matching.py
│   ├── nlp.py, ml.py, visualization.py
│   └── pipeline.py
├── tests/                         # 小型合成数据，不能依赖官方大文件
├── notebooks/                     # 探索性分析，生产逻辑移入 src/
├── reports/{shared,member_A,member_B,figures}/
├── docs/{source_register,decisions,codebook,limitations}.md
└── scripts/                       # CLI wrapper、发布前审计
```

**建库方式**参考 [Cookiecutter Data Science](https://github.com/drivendataorg/cookiecutter-data-science) 的 `raw/interim/processed` 分层和代码/报告隔离、[TeenaHW 的伦敦数据工程项目](https://github.com/TeenaHW/airbnb-london-data-engineering) 的校验日志/ETL，适度吸收 [InsideInsight](https://github.com/TzuYuChen1/insideinsight-airbnb-analytics) 的 Bronze/Silver/Gold；不建议为课程作业复制其 Spark/Databricks/LangGraph/Agent 平台全套，重度计算和部署收益不足。[agargya123 的 Airbnb NLP](https://github.com/agargya123/airbnb-reviews-nlp) 借鉴语言筛选和模型对照，但其挑选高评论房源的策略会偏向热门房源，不可直接当作我们的总体研究样本。`samtwl` 的 [Recommendation Dashboard](https://github.com/samtwl/Airbnb-Recommendation-Dashboard) 可借鉴展示，不把协同过滤作为主任务。

### 9.2 为什么 AGENTS.md 要短、Research Plan 要长

`AGENTS.md` 是**永久适用**的工程原则和检查命令；本研究的所有具体分析细则、假设、里程碑放 `RESEARCH_PLAN.md` 与 `CODEX_TASKS.md`。让 Codex 每次加载几十页研究计划会浪费上下文，还可能把临时任务当成永久约束。`AGENTS.md` 中一定要声明：不编造数据、不跳过 E0、不把相关说成因果、不生成虚假图、没有有效价格不得预测真实订单价，严格锁定本研究 sample/host rule。

### 9.3 自定义 Skills（`./.agents/skills/<name>/SKILL.md`）

| Skill | 触发任务 | 操作规范 |
|---|---|---|
| `insideairbnb-ingest` | 下载新城/新快照、变更来源 | 先查 manifest、一次下载、校验 SHA、注册来源、审计 schema |
| `data-quality-gate` | 新字段、清洗、join、切换城市 | 完整性报告、键唯一性、缺失与样本流、join/cardinality 测试 |
| `econometric-review` | 调整 OLS/Logit/权重/分组 | 锁定 estimand、协变量、中介、聚类、ESS、SMD、完整敏感性 |
| `review-nlp-eval` | 文本标注/模型/主题测量 | 语言选择、按 host 划分、人工 gold、否定语义、precision/recall |
| `reproduce-report` | 产出成稿表格与 PPT 图 | 从文件加载真实统计、无人工硬编码、附 Run ID、来源与 N |

仓库下的 Skills 可被 Codex 发现；可使用 `$skill-creator` 辅助迭代自定义 Skill。第三方技能必须先**检查具体脚本和权限**再安装，优先本地技能，不盲目为相同功能安装十多个 plugin。OpenAI 旧 `openai/skills` GitHub 目录已标记 deprecated，当前可参考 [OpenAI Skills 文档](https://learn.chatgpt.com/docs/build-skills) 与 [插件 Skill 规范](https://developers.openai.com/plugins/build/skills)。

### 9.4 依赖与环境

推荐 Python 3.11/3.12，`uv`（锁版本）+ `pyproject.toml`；核心 `pandas`, `numpy`, `duckdb`, `pyarrow`, `pyyaml`, `statsmodels`, `scikit-learn`, `matplotlib`, `seaborn`, `pytest`, `ruff`，可选 `sentence-transformers`, `transformers`, `torch`, `lightgbm`, `shap`, `langdetect`, `nltk`, `spacy`。避免一次安装数 GB NLP 模型；先按所需模块新增可选依赖。记录 `uv.lock` 与 `python --version`，CI 只使用合成数据不联网。

## 10. Codex 执行协议：Tasks、门槛与不可偷步事项

### 10.1 Phase 划分与 Stop Conditions

**Phase 0 工程可运行**（半天～数天的工作量取决于实际环境，不预先承诺时间）：README/AGENTS/Skills/CLI/manifest/测试/CI；确保 `uv run pytest` 通过、`uv run airbnbstudy --help` 能启动、`make test` 成功。模板已经提供最小 Stage-0 骨架，但**正式 pipeline 和真实分析尚需 Codex 实现**。

**Phase 1 E0 数据审计**：下载最少 London/Sydney/Bangkok/Tokyo 的详细 listings；先用 listings 评估价格/评分/分组和三晚共同支持；再决定各城是否下载庞大的详细 reviews。两人确认 `city_selection.md`，锁定主城并存快照 SHA。**停止条件**：有效价格/评分不可用、S/P 无共同支持、来源下载失败；给出具体证据与替代方案，不执行 E3—E6。

**Phase 2 E1/E2 数据主表**：输出分组占比、清洗后的 Parquet、房东标签和样本流；验证 join；SMD 和可比性图。主样本和输出命名确定后冻结分析协议。**停止条件**：键不唯一、分组总和不闭合、跨表行数暴增。

**Phase 3 E3/E4/E5 主研究**：每城至少四层回归、每结果 n、cluster SE、核心评分 FDR、低分阈值网格，产生 A/B 独立表。**停止条件**：无有效 N/簇数不足、模型不收敛、部分结果表被伪造。

**Phase 4 E8 共同支持**：优先完成匹配/重加权和 balance 报告，再回看 E3–E5 是否稳健；必须标记 overlap population 的变化。

**Phase 5 E6 NLP**：英语数据、标签指南、人工核验、基线 NLP 与主题聚合；失败可降级为人审+描述性示例，不直接把未经验证的分类结果作为结论。

**Phase 6 E9/E10/E7**：ML 增量+按 host 的训练/测试防泄露；至少两城同口径比较；可选游客情景。最终生成 2 份独立叙述和对辩报告。

**Phase 7 发布**：CI/重跑/审计脚本/报告图表相符性检查、代码版本与 SHA 清单、隐私扫描、数据授权说明。

### 10.2 每个 Task 的统一完成定义（Definition of Done）

每项 Codex PR/commit 必须包含：目的与研究依据；变更文件清单；可运行 CLI；合成数据测试；如有真实数据则引用 `run_id` 和数据 SHA；输入/输出 schema；样本筛选日志；关键错误分支；依赖更新；`docs/decisions.md` 记录与 proposal 不一致的更改。不接受只给 notebook 截图而没有可再执行的 Python 脚本。

### 10.3 最终报告结构

**A 报告**：背景与假设→相似房源价格比较→沟通/value 评分→个人化正向文本主题→匹配后结论→对 B 的最强反驳→结论与边界。

**B 报告**：背景与假设→清洁/入住/准确度→低评分和可观察负面主题→过程性响应差异→匹配后结论→对 A 的最强反驳→结论与边界。

**共享报告**：研究样本与 E0 质量→城市结构 E1/E2→条件价格与质量权衡→城市异质性→对两方都成立/都不成立情形的解释→不能回答的问题。

### 10.4 建议的 6 周相对时间表（自正式取得数据起算）

| 时间 | 本周关键路径 | 两人分工 | 可核验交付物 |
|---|---|---|---|
| 第 1 周 | 工程/下载/四城 E0；选定样本 | 共同 | 实测质量报告、城市取舍、源 SHA256 |
| 第 2 周 | E1/E2/Silver/Gold；E3 初步标价 | A 主价格，B 主校验 | 合并测试、可比性表、价格初步回归 |
| 第 3 周 | E4/E5；E8 匹配和聚类推断 | A 价值/沟通，B 卫生/尾部 | 五项评分、低分概率、SMD 与 ESS |
| 第 4 周 | E6 英语文本、人审/模型评估 | A 个性化主题，B 清洁/流程主题 | 标注指南、标签 F1、两组评论主题 |
| 第 5 周 | E10 城市异质性、E9 预测检验 | 共同，交叉审查 | 城市森林图、M0/M1/M2 性能差异 |
| 第 6 周 | 两份报告、统一答辩、复现检查 | A/B 各一份，公共附录 | 可重跑 pipeline、成果图、方法局限 |

这是**相对周次的工作组织建议**，并非预计的真实运行耗时或课程截止日期。如果 E0 发生价格全面缺失/不同城市产品结构不可比等问题，应先重新配置研究范围并记录，后续周次顺延、删减 E7/E9/E11；不得为了赶进度跳过质量关。

### 10.5 主因变量的经济学含义补充

`review_scores_value` 是住客对“物有所值”的主观聚合评分，不能被定义为客观的 $quality/price$，也不能从当前展示标价推断评论发生时消费者实际支付的价格。`price_local` 应主要用于衡量目前挂牌产品的标价差异；将其加入 value 评分模型时，应明确这是“同标价条件下的描述性差异”补充模型，因为标价本身可能受到经营规模和房源质量同时影响。报告中不要将这种条件化系数描述为消费者支付意愿。相应地，Q12 的选择只是对**公开可观测指标**的情景对照。

## 11. 风险登记、降级路径与防伪造规则

| 风险 | 识别信号 | 有纪律的降级措施 |
|---|---|---|
| 价格严重缺失 | P/S 缺价率不等或过高 | 显式有价条件样本；质量与文本为主，不伪造价格 |
| 规模分组错误 | 5+ 少/同一账户差异大 | 阈值敏感性、房东简介匿名审计，恢复 S vs 2+ 但记录更改 |
| 单房源与规模者不可比 | 片区/房型不重叠或 SMD 高 | 仅估计有共同支持的子市场；保留全样本描述 |
| 评论英语选择 | 亚洲英语占比太低 | 伦敦/悉尼做文本主研究；亚洲仅结构化评分 |
| NLP 模型效果差 | 人工核验 F1 低或稀有标签太少 | 仅保留手工标注结果与部分明确的高 precision 规则 |
| 评分天花板 | 分数高度集中、无评分比例高 | 低分尾部/分维评分/评论主题，给出分母与区间 |
| 城市法律与制度不同 | 普通三晚整套房样本不可比较 | NYC/Singapore 仅制度背景，不与四城无条件合并 |
| 硬件有限 | 不能跑大 Transformer | 分块、抽样、TF-IDF+Logit，保持统计验证 |
| 缺权限/网络 | 下载 403、NLP 模型访问失败 | 提示人工取得文件；绝不能绕过限制或伪装已执行 |
| Codex 自动修正假设 | 主样本/阈值被静默改写 | 必须更新 `docs/decisions.md`，提交研究负责人审查 |

## 12. 交给 Codex 的首条指令（可直接复制）

```text
你是这个 Airbnb 跨城市研究的 research engineer + empirical economist。
先完整阅读 README.md、AGENTS.md、RESEARCH_PLAN.md、CODEX_TASKS.md、config/cities.yml、config/analysis.yml；随后按 CODEX_TASKS 的 Phase 顺序工作。

本轮只完成 Phase 0 + Phase 1（E0 数据审计），先运行现有测试并检查 repo 是否真的能启动；除非环境实际授权、网络可访问且我允许下载官方原始数据，不要假设数据已存在。缺数据时实现读取本地文件的可执行审计功能，并清楚列出缺少的文件，不制造示例统计冒充实测。

必须保证：原始文件不可修改；只用官方 manifest 里已核实的 URL；严守下载一次与引用政策；价格本地币；按 city/snapshot/listing 唯一键；S=1 M=2-4 P>=5；主样本 Entire home/apt 且 minimum_nights<=3；所有可观测结果先审计缺失；未通过 E0 不得写出 E3-E10 结论。

交付真实代码、pytest 测试、运行命令、质量 CSV/JSON、城市选择建议、README 更新和决策日志。每步运行命令后报告退出状态；如失败给出可复现错误，不要掩盖或推迟。完成 Phase 1 后停止并总结可进入 Phase 2 的城市与字段。
```

## 13. 参考依据与可复用项目（访问核查于 2026-11-21）

### 官方一手来源

1. Inside Airbnb, [Get the Data](https://insideairbnb.com/get-the-data/)：2026-09 四城详细房源、评论文件存在性，官方不同数据类型、时间窗与 CC BY 4.0。
2. Inside Airbnb, [Data Dictionary, v4.3](https://docs.google.com/spreadsheets/d/1iWCNJcSutYqpULSQHlNyGInUvHg2BoUGoNRIGa6Szc4/edit)：价格本地币、房型/评分/房东等字段定义（实际 schema 需再核）。
3. Inside Airbnb, [Data Assumptions](https://insideairbnb.com/data-assumptions/)：模糊地理位置、日历不可售混淆、模型化入住假设。
4. Inside Airbnb, [Data Policies](https://insideairbnb.com/data-policies/)：只下载所需、保留署名、使用许可证、源文件分发限制。
5. OpenAI, [Codex customization / AGENTS.md / Skills](https://learn.chatgpt.com/docs/customization/overview)；[Build skills](https://learn.chatgpt.com/docs/build-skills)；[OpenAI plugin skills](https://developers.openai.com/plugins/build/skills)。

### 研究与方法

6. Kirchner, S. & Pohl, S. C. (2025 online; 2024 volume), [*Selling out the city? Airbnb’s amateur and professional listings across cities, time, and hotspots*](https://doi.org/10.1007/s11609-024-00542-3)：45 城市分布/专业化背景；本项目重点放到游客可比较的价质体验问题。
7. Xie, K., Heo, C. Y., & Mao, Z. E. (2021), [*Do professional hosts matter? Evidence from multi-listing and full-time hosts in Airbnb*](https://doi.org/10.1016/j.jhtm.2021.04.016)：规模经营与表现关联的研究脉络；本项目无真实订单/营收，不照搬需要商业数据的因变量。
8. Xie, K. & Mao, Z. (2019), [*Locational Strategy of Professional Hosts*](https://digitalcommons.du.edu/hospitality_fac/5/)：选择性区位分布与 perceived quality 的经济学背景。
9. scikit-learn, [GroupKFold](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.GroupKFold.html)：避免同一房东同时进入训练和验证。

### 工程参考 repo（借鉴具体做法，勿照搬其未经验证的指标）

10. [TeenaHW/airbnb-london-data-engineering](https://github.com/TeenaHW/airbnb-london-data-engineering)：DuckDB ETL、完整性检查、decision log、数据层建模；原仓库是 2025 伦敦数据，旧缺失率不可视为 2026 事实。
11. [TzuYuChen1/insideinsight-airbnb-analytics](https://github.com/TzuYuChen1/insideinsight-airbnb-analytics)：多城 Silver/Gold 分层、NLP 管线、报表；其中 occupancy rank/score 依赖特定假设，本项目不沿用为真实入住量。
12. [agargya123/airbnb-reviews-nlp](https://github.com/agargya123/airbnb-reviews-nlp)：英语筛选、Transformer 与弱标注、复核；其对高评论量房源的限制不适合直接代表所有 S/P 房源。
13. [drivendataorg/cookiecutter-data-science](https://github.com/drivendataorg/cookiecutter-data-science)：标准数据科学项目目录、raw/interim/processed、Makefile、package 化与报告隔离。
14. [astral-sh/uv](https://github.com/astral-sh/uv)：lockfile 和可复现 Python 环境。
15. [samtwl/Airbnb-Recommendation-Dashboard](https://github.com/samtwl/Airbnb-Recommendation-Dashboard)：旅游选择可视化灵感；不把协同过滤推荐作为本研究硬性目标。

### 与原 proposal 的关系

本文保留 proposal 的 Q1–Q12、E0–E11、S/M/P 分类、四城 E0、双成员对辩和主要可观测边界；新增：① 官方具体静态文件路径和来源登记；② estimand 与不同样本分母管理；③ E0 量化进入门槛；④ 观测结果缺失、年龄窗口与后处理变量控制；⑤ overlap-weight 识别对象与 ESS/SMD 验收；⑥ NLP 人工验证和语言/否定句防误标；⑦ 按 host 划分的 ML 防泄漏；⑧ Codex/Skills/CI/AGENTS 执行协议。

> **最后说明**：完整方案是“可执行的研究协议”，不是已完成的实证研究。进入实证前必须用真实文件验证字段、样本数、实际可行性；后续看到证据后调整假设或模型，需在 `docs/decisions.md` 公开留痕，保证两位成员的对辩公正。

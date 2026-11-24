# 近期英文评论标注指南

分析单位是快照前 365 日内有非空文本、能连接到房源的一条英文评论。所有例句由本项目构造，只用于说明标注规则。标注表及金标留在 `data/interim/<run>/<city>/`。分享结果使用聚合统计。

## 标注原则

每条可同时标注多个主题。文本明确支持主题时记 1，其余记 0。区分叙述的对象、赞扬或抱怨、否定和假设。保留混合情绪。例如“入住很麻烦，但屋里很干净”标记入住问题，清洁抱怨为 0。房源的累计评分只用于抽样分层。逐条评论没有星级。

| 标签 | 记 1 的判据 | 容易误标的构造例句 |
|---|---|---|
| warmth_hospitality | 明确称赞房东欢迎或接待热情 | “The room felt warm.” |
| personal_communication | 称赞房东主动或及时沟通 | “The listing had a messaging button.” |
| local_tips | 住客收到或称赞个性化当地建议 | “There are restaurants nearby.” |
| flexible_help | 房东在入住、行李或出行上提供具体灵活帮助 | “The lock had flexible settings.” |
| positive_value | 提到价格对应的良好价值 | “It was expensive, but convenient.” |
| poor_communication | 房东沟通困难、迟复或缺席 | “We did not need to contact the host.” |
| dirty_room | 明确描述住宿空间、床品或设施不洁 | “The bathroom was not dirty.” |
| checkin_access_problem | 无法进入、钥匙或入住指引存在实际问题 | “We had no trouble checking in.” |
| noise | 噪音造成困扰或影响体验 | “It was not noisy at night.” |
| unexpected_fees | 意外或未披露收费，或明确收费争议 | “The disclosed cleaning fee was listed up front.” |
| listing_inaccurate | 实物与照片、描述或承诺明显不符 | “The photos were accurate.” |
| maintenance_issue | 设施损坏、渗漏、故障影响体验 | “We were worried the heater might break.” |
| impersonal_service | 明确感到机械化或缺乏人情的服务 | “Self check-in was easy and convenient.” |

## 操作与验收

1. 运行 `nlp-prepare`。按房东规模平衡，并在情绪、长度和房源评分层中抽样。标识使用本地密钥的 HMAC。标注者使用盲表，保留原始列名，填写每个标签的 0/1。两人独立完成指定的约 25% 复标子集。
2. 核对分歧及例外后仲裁，生成覆盖全样本的已协调标签表。保留两位编码者独立文件供计算一致率和 Cohen κ。
3. 运行 `nlp-evaluate`。TF-IDF 词表、分类器只在训练房东上拟合，验证房东独立。每标签需要验证正负例至少各 10 条、precision ≥0.70、F1 ≥0.60、双人一致率 ≥0.70，方可进入全语料主题汇总。
4. 可选使用事先取得的本地 VADER 词典生成抽样情绪层。缺该文件时可解释规则提供分层分数。纯否定与转折以固定规则处理，复杂语境以验证结果衡量。
5. 主题占比的分母是该房源进入分类的近期英文公开评论数。未通过验证的标签仅保留评估指标。对外示例由人工改写并检查可识别信息。

## 悉尼盲标交接（2026-11-24）

使用运行 `171e72c3708d8d68fb17` 的本地私有目录 `data/interim/171e72c3708d8d68fb17/sydney/`。全量盲标表有 350 条，复标表有固定 88 条。两位编码者分别保存对这 88 条的原始判断，再完成覆盖全部 350 条的仲裁文件。三份文件须位于本地私有目录，保留原 `review_key` 和 13 个标签列，填入 0 或 1。

```bash
uv run --extra nlp airbnbstudy nlp-evaluate --run-id 171e72c3708d8d68fb17 \
  --city sydney --key-file data/interim/nlp-sydney-secret \
  --labels data/interim/171e72c3708d8d68fb17/sydney/reconciled.csv \
  --coder-a data/interim/171e72c3708d8d68fb17/sydney/coder_a.csv \
  --coder-b data/interim/171e72c3708d8d68fb17/sydney/coder_b.csv
```

文件收齐后，验证先核对语料指纹和标识，再做房东隔离验证、人工一致性统计和各标签阈值检查。通过门槛的标签才能进入主题比较。当前三份人工文件尚未提交。 [抽样统计](../reports/runs/171e72c3708d8d68fb17/nlp/sydney/annotation_design.json)

"""Chinese research reports derived from aggregate model artifacts."""

from pathlib import Path

import pandas as pd

from .artifacts import atomic_file, write_csv
from .visualization import forest


def _text(path: Path, content: str) -> None:
    with atomic_file(path) as temporary:
        temporary.write_text(content.rstrip() + "\n", encoding="utf-8")


def _model_text(rows: pd.DataFrame) -> list[str]:
    lines = [
        "| 城市 / 快照 | 结果 | 模型 | 房源 / 房东 | P 相对 S（区间） | BH q 值 |",
        "|---|---|---|---:|---|---:|",
    ]
    for row in rows.itertuples(index=False):
        endpoint = row.outcome.removeprefix("review_scores_")
        if pd.notna(row.low_score_threshold):
            endpoint = f"总体评分 < {row.low_score_threshold:g}"
        n = f"{row.N_listings:,} / {row.N_hosts:,}"
        if row.status == "ok":
            unit = {"percentage points": "个百分点", "rating points": "分",
                    "percent log-price contrast": "%"}.get(row.display_unit, row.display_unit)
            estimate = (
                f"{row.display_coef_P:+.3g} [{row.display_ci_low:+.3g}, "
                f"{row.display_ci_high:+.3g}] {unit}"
            )
            q = f"{row.fdr_q_value:.3g}" if pd.notna(row.fdr_q_value) else "—"
        else:
            estimate = f"未估计（{row.error}）".replace("|", "/").replace("\n", " ")
            q = "—"
        lines.append(
            f"| {row.city} / {row.snapshot_date} | {endpoint} | {row.covariate_spec} | "
            f"{n} | {estimate} | {q} |"
        )
    return lines


def _interpret(core: pd.DataFrame, preferred: dict, ci_level: float) -> list[str]:
    observations = []
    for city, results in core.loc[core.status.eq("ok")].groupby("city"):
        supporting, contrary, uncertain = [], [], []
        for row in results.itertuples():
            metric = row.outcome.removeprefix("review_scores_")
            sign = preferred.get(row.outcome)
            if pd.notna(row.low_score_threshold):
                metric, sign = f"低于 {row.low_score_threshold:g}", preferred.get("low_score")
            if sign is None:
                continue
            ci_compatible = row.ci_low <= 0 <= row.ci_high
            fdr_compatible = pd.notna(row.fdr_q_value) and row.fdr_q_value >= 1 - ci_level
            if ci_compatible or fdr_compatible:
                uncertain.append(metric)
            elif row.coef_P * sign > 0:
                supporting.append(metric)
            else:
                contrary.append(metric)
        for names, description in (
            (supporting, "方向支持预设假设"),
            (contrary, "方向与预设假设相反"),
            (uncertain, "区间或多重检验结果仍有不确定性"),
        ):
            if names:
                observations.append(f"- {city} 的 {', '.join(names)} {description}。")
    return observations or ["- 当前运行缺少可用于这部分假设判断的主模型结果。"]


def build_reports(output: Path, results: pd.DataFrame, manifest: dict, config: dict):
    report_source = manifest["source_label"]
    level = config["statistics"]["ci_level"]
    baseline = results.price_policy.eq("raw") & results.minimum_reviews.eq(0)
    primary = results.loc[baseline & results.covariate_spec.eq("X")]
    layer = results.loc[baseline & results.covariate_spec.isin(["X", "O"])]
    for member, outcomes, heading, hypothesis, rebuttal in (
        ("member_A", {"price_local", *config["ratings"]["core_a"]},
         "成员 A｜挂牌价、价值、沟通和个性化",
         "预设假设关注 P 的较高展示标价，以及 S 的沟通与价值评分优势。",
         "清洁、入住和描述准确度检验的是另一组服务维度。两个群组可以在不同维度各有优势。"),
        ("member_B", {"review_scores_rating", *config["ratings"]["core_b"]},
         "成员 B｜清洁、入住、准确度和公开低评分",
         "预设假设关注 P 在清洁、入住和描述准确度上的优势，以及较低的公开低评分概率。",
         "体验流程和展示标价、主观价值或沟通可能存在权衡。各城市的报告应保留这些差异。"),
    ):
        selected = layer.loc[layer.outcome.isin(outcomes)]
        write_csv(output / member / "model_table.csv", selected)
        expected = {name: (1 if member == "member_B" or name == "price_local" else -1) for name in outcomes}
        expected.pop("review_scores_rating", None)
        if member == "member_B":
            expected["low_score"] = -1
        core = primary.loc[primary.outcome.isin(outcomes)]
        narrative = [
            f"# {heading}", "", hypothesis, "",
            f"本表使用 {100 * level:g}% 房东聚类置信区间。X 使用空间、产品与物理属性。"
            "O 描述通过诊断的 S/P 重叠总体，区间将已拟合权重视为固定。",
            "", *_model_text(selected), "", "## 对预设假设的判断", "",
            *_interpret(core, expected, level), "", "## 对辩", "", rebuttal, "",
            "## 数据与局限", "",
            "结果来自公开快照的观察性比较。挂牌价与三晚实付费用存在差别。"
            "评分与评论受选择性反馈影响。低分率描述可观察评分的尾部。",
            "参见共享报告、覆盖率、完整 U/L/X/O 表和失败记录。"
            "个性化及主题投诉依据经验证的 E6 产出解读。", "",
            f"来源 {report_source}。运行 {manifest['run_id']}。",
        ]
        _text(output / member / "report.md", "\n".join(narrative))

    comparisons = []
    specs = primary.loc[primary.status.eq("ok")]
    for keys, rows in specs.groupby(["outcome", "low_score_threshold"], dropna=False, sort=False):
        if rows.city.nunique() < 2:
            continue
        outcome, threshold = keys
        tag = outcome if pd.isna(threshold) else f"low_{threshold:g}"
        comparisons.append(rows)
        labels = rows.city + (" (" + rows.currency + ")" if outcome == "price_local" else "")
        forest(rows.assign(plot_label=labels), output / "figures" / f"cross_{tag}.png",
               f"Fixed X · {tag}", report_source, level)
    if comparisons:
        write_csv(output / "cross_city.csv", pd.concat(comparisons))
    for (city, experiment, outcome), rows in results.loc[baseline & results.status.eq("ok")].groupby(
        ["city", "experiment_id", "outcome"], sort=False
    ):
        label = rows.covariate_spec
        if experiment == "E5":
            label += " < " + rows.low_score_threshold.map(lambda value: f"{value:g}")
        forest(rows.assign(plot_label=label), output / "figures" / f"{city}_{experiment}_{outcome}.png",
               f"{city} · {outcome}", report_source, level)
    count = results.status.value_counts()
    shared = [
        "# 共享研究结果", "", f"运行 {manifest['run_id']}。来源 {report_source}。", "",
        "## E0 样本与城市", "",
        "| 城市 | 快照 | 货币 | 批准角色 | Listings SHA-256 |",
        "|---|---|---|---|---|",
    ]
    for city, source in manifest["sources"].items():
        shared.append(f"| {city} | {source['listings']['snapshot_date']} | {source['currency']} | "
                      f"{source['role']} | {source['listings']['sha256']} |")
    shared += [
        "", "字段质量、主样本流、分组覆盖与片区重叠见 [E0](e0/)。"
        "E1/E2 的房源与唯一房东分母、分布和平衡见各城市目录。", "",
        "## E8 共同支持与 E10 跨城", "",
        "保留层、倾向分数、ESS、平衡与失败原因见各城市目录。",
        ("已生成 cross_city.csv 和按结果分开的森林图。" if comparisons
         else "当前运行缺少满足跨城比较门槛的结果。"),
        "跨城比较并列各城的相对对数标价差及评分差。", "",
        "## 分析覆盖与复现", "",
        f"预登记模型尝试 {len(results)} 个，成功 {count.get('ok', 0)} 个，"
        f"失败 {count.get('failed', 0)} 个。逐行原因见 model_failures.json。",
        "M2 使用同快照过程信息。所有预测样本都有评论数据时，M2 也使用近年评论数。",
        "人工标注和验证结果按 E6 子运行登记，样本身份保存在私有表中。",
    ]
    _text(output / "shared_report.md", "\n".join(shared))

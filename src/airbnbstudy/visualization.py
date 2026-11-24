"""Static plots from the same aggregate tables used in the reports."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def _save(fig, path: Path, source: str):
    fig.text(.01, .01, source + "  |  S=1, M=2–4, P≥5", fontsize=7, wrap=True)
    fig.tight_layout(rect=(0, .035, 1, 1))
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def market_share(shares: pd.DataFrame, output: Path, source: str):
    data = shares.loc[shares.host_scale.ne("unknown")]
    table = data.pivot(index="host_scale", columns="unit", values="share_known")
    if table.dropna(how="all").empty:
        return
    axes = table.reindex(["S", "M", "P"]).astype(float).plot.bar(
        rot=0, color=["#21618c", "#ad5c33"], figsize=(6, 3.5))
    axes.set(ylabel="Share of known group", xlabel="Observed host scale")
    axes.legend([f"{unit} (N={int(data.loc[data.unit.eq(unit), 'N_known'].iloc[0]):,})"
                 for unit in table.columns])
    _save(axes.figure, output, source)


def balance_plot(pre: pd.DataFrame, post: pd.DataFrame | None, output: Path, source: str):
    data = pre.set_index("covariate").smd.rename("Before")
    if post is not None:
        data = pd.concat([data, post.set_index("covariate").smd.rename("After")], axis=1)
    else:
        data = data.to_frame()
    data = data.replace([np.inf, -np.inf], np.nan).dropna(how="all")
    data = data.loc[data.abs().max(axis=1).nlargest(22).index].iloc[::-1]
    if data.empty:
        return
    fig, ax = plt.subplots(figsize=(7, max(3, len(data) * .25)))
    for name, values in data.items():
        ax.scatter(values, range(len(data)), label=name, s=18)
    ax.axvline(0, color="gray", linewidth=.7)
    ax.axvspan(-.1, .1, color="#e6efe9", alpha=.7, zorder=-1)
    ax.set(yticks=range(len(data)), yticklabels=data.index, xlabel="Standardized mean difference, P − S")
    ax.legend()
    _save(fig, output, source)


def propensity_plot(scores: pd.DataFrame, output: Path, source: str):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for group, frame in scores.groupby("host_scale"):
        ax.hist(frame.propensity, bins=np.linspace(0, 1, 21), density=True, histtype="step",
                label=f"{group} (N={len(frame):,})")
    ax.set(xlabel="Estimated probability of group P", ylabel="Density")
    ax.legend()
    _save(fig, output, source)


def forest(data: pd.DataFrame, path: Path, heading: str, source: str, ci_level: float):
    if data.empty:
        return
    fig, ax = plt.subplots(figsize=(8.6, max(3.5, .35 * len(data))))
    data = data.reset_index(drop=True)
    estimate = data.display_coef_P
    ax.errorbar(estimate, range(len(data)), xerr=[estimate - data.display_ci_low,
                                                  data.display_ci_high - estimate],
                fmt="o", color="#21618c", ecolor="#637e91", capsize=3, markersize=4)
    ax.axvline(0, linewidth=.8, color="#803e27")
    labels = [
        f"{row.plot_label} · {row.snapshot_date} · n={row.N_listings:,} / {row.N_hosts:,} hosts"
        for row in data.itertuples()
    ]
    ax.set(yticks=range(len(data)), yticklabels=labels, title=heading,
           xlabel=f"{data.display_unit.iloc[0]} · {100 * ci_level:g}% cluster CI · P − S")
    ax.invert_yaxis()
    _save(fig, path, source)


def audit_figures(quality: pd.DataFrame, summary: pd.DataFrame, output: Path, source: str):
    counts = summary.set_index("city")[["listings_main_S", "listings_main_M", "listings_main_P"]]
    counts.columns = ["S", "M", "P"]
    counts.index = summary.city + " · " + summary.snapshot_date
    ax = counts.plot.barh(figsize=(7, 3.5), color=["#21618c", "#638b79", "#ad5c33"])
    ax.set(xlabel="Main-sample listings", title="Study sample by market")
    _save(ax.figure, output / "main_cohorts.png", source)

    audited = quality.loc[
        quality.kind.eq("listings") & (
            quality.field.str.startswith("review_scores_")
            | quality.field.isin(["price", "minimum_nights", "host_id", "accommodates", "amenities"])
        )
    ]
    matrix = audited.pivot(index="field", columns="city", values="missing_share")
    color_map = plt.get_cmap("YlOrBr").with_extremes(bad="#d0d0d0")
    fig, ax = plt.subplots(figsize=(7, 5))
    bars = ax.imshow(matrix.to_numpy(dtype=float), vmin=0, vmax=1, aspect="auto", cmap=color_map)
    ax.set(xticks=range(len(matrix.columns)), xticklabels=matrix.columns,
           yticks=range(len(matrix.index)), yticklabels=matrix.index,
           title="Missing field share · grey indicates absent field")
    fig.colorbar(bars, ax=ax)
    _save(fig, output / "field_missingness.png", source)
